"""胜利循环 · 四品种持仓 V4.3 | Python 3.10+
默认使用 Hyperliquid 公开榜单滚动样本，不需要付费密钥。
免费模式每轮黄金、纳指和原油共查最多 4,500 户，比特币另查最多 2,000 户。
每次执行只扫描一轮，由持仓工作流每 30 分钟触发。工作流超时为 15 分钟。
完整快照需显式选择 --source goldrush 和 GOLDRUSH_API_KEY，每次下载消耗额度。
--snapshot FILE 只回放同格式的本地 JSON，不发送消息。--no-send 仅关闭推送。
账户价值严格大于 100 美元。仅统计当期未平仓的合约。数量按合约原生单位。
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from email.utils import parsedate_to_datetime
from bisect import bisect_right
import threading
import argparse
import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from zoneinfo import ZoneInfo

import requests


BOARD = 'https://stats-data.hyperliquid.xyz/Mainnet/leaderboard'
INFO = 'https://api.hyperliquid.xyz/info'
URL = 'https://hypercore.goldrushdata.com/info'
EQUITY_FLOOR = Decimal('100')
NZ = ZoneInfo('Pacific/Auckland')
ASSETS = {'xyz:GOLD':'🟡 黄金','BTC':'🟠 比特币','xyz:XYZ100':'🔵 纳指代理','xyz:CL':'🟤 WTI 原油'}
VENUES = {'xyz':('xyz:GOLD','xyz:XYZ100','xyz:CL'), 'main':('BTC',)}
UNITS = {'xyz:GOLD':'GOLD','BTC':'BTC','xyz:XYZ100':'XYZ100','xyz:CL':'CL'}
ZERO = Decimal(0)
MAX_AGE = 900
MIN_GAP = 480
REQUEST_INTERVAL = 0.118
# One xyz query returns all three contracts. At 0.118 s per call the
# 6,500 lookups take ~767 s. Reserve 90 s for setup, final I/O and delivery.
RUN_BUDGET = 810
BATCH = {'xyz':4500, 'main':2000}
# A response must be fresh on receipt. Allow time to collect the rest of
# this same scan before aggregating it. No old scan's PnL is reused.
RESPONSE_MAX_AGE = 90
FREE_REPORT_MAX_AGE = 900
ADDRESS = re.compile('0x[0-9a-f]{40}')
FORMAT_ERRORS = (TypeError, AttributeError, KeyError, ValueError, ArithmeticError)


class Invalid(Exception):
    """An error that can be shown to the operator without leaking credentials."""


class Unchanged(Exception):
    pass


def number(value):
    try:
        x = Decimal(str(value))
        if not x.is_finite() or not -40 <= x.adjusted() <= 40:
            raise Invalid('无效的金额或数量')
        return x
    except (ValueError, InvalidOperation):
        raise Invalid('金额或数量缺失') from None


def nz(stamp, fmt='%m-%d %H:%M'):
    return datetime.fromtimestamp(stamp, NZ).strftime(fmt)


def read_id(data, now):
    sid = data.get('snapshot_id')
    t = data.get('timestamp')
    if not isinstance(sid, str) or not sid or len(sid) > 160 or type(t) is not int:
        raise Invalid('未取得有效的快照编号或时间')
    if not -30 <= now - t <= MAX_AGE:
        raise Invalid('快照已过期或时间异常')
    return sid, t


def check_time(data, previous, now):
    sid, t = read_id(data, now)
    if previous:
        if sid == previous['snapshot_id'] or t == previous['timestamp']:
            raise Unchanged('快照未更新，本轮不重复推送')
        if t < previous['timestamp']:
            raise Invalid('收到倒序快照，已保留最新基准')
        if t - previous['timestamp'] < MIN_GAP:
            raise Unchanged('快照间隔不足 8 分钟，保留上次基准')
    return sid, t


def call_api(key, body):
    """Do not retry a potentially billable download."""
    try:
        with requests.post(URL, headers={'Authorization': 'Bearer ' + key},
                           json=body, timeout=(6, 65), allow_redirects=False) as resp:
            if resp.status_code != 200:
                detail = {401: '密钥无效', 402: '可用额度不足', 403: '账户无权限',
                          429: '请求受到限流', 503: '暂无新鲜快照'}
                raise Invalid(detail.get(resp.status_code, f'快照接口 HTTP {resp.status_code}'))
            return json.loads(resp.content, parse_float=Decimal)
    except (requests.RequestException, ValueError):
        raise Invalid('快照接口连接失败或未返回完整 JSON') from None


def fetch(previous):
    key = os.environ.get('GOLDRUSH_API_KEY', '').strip()
    if not key:
        raise Invalid('缺少 GOLDRUSH_API_KEY。未下载快照，也未使用旧样本。')
    meta = call_api(key, {'type': 'perpSnapshotTimestamp'})
    _, at = check_time(meta, previous, time.time())
    raw = call_api(key, {'type': 'perpSnapshots', 'market_names': list(ASSETS),
                         'format': 'json'})
    # It is valid for the endpoint to roll over to a newer snapshot in between.
    if read_id(raw, time.time())[1] < at:
        raise Invalid('数据快照早于预检时间')
    return raw


def public_id(address):
    return hashlib.sha256(address.encode('ascii')).hexdigest()[:32]


def address_pool(data):
    # Only use the board for discovery. An old accountValue never admits or
    # excludes a position. Read current per-DEX equity with the position.
    eligible = {}
    for r in data['leaderboardRows']:
        try:
            a = r['ethAddress'].lower()
            if not ADDRESS.fullmatch(a):
                continue
            eligible[public_id(a)] = a
        except (Invalid, *FORMAT_ERRORS):
            continue
    return eligible


def leaderboard():
    for attempt in range(2):
        try:
            with requests.get(BOARD, timeout=(5, 24)) as r:
                r.raise_for_status()
                modified = r.headers.get('Last-Modified') or r.headers.get('Date')
                timestamp = int(parsedate_to_datetime(modified).timestamp())
                if not -60 <= time.time() - timestamp <= 7200:
                    raise ValueError('stale board')
                eligible = address_pool(r.json())
                if eligible:
                    return eligible, timestamp
        except (requests.RequestException, *FORMAT_ERRORS):
            if not attempt:
                time.sleep(1)
    raise RuntimeError('未取得有效的近期榜单。保留旧记录，跳过本次统计。')


class Reader:
    """Read only. Pace the whole process, including retries, below 8.5 requests/s."""
    def __init__(self, deadline):
        self.lock = threading.Lock()
        self.local = threading.local()
        self.next_request = 0.0
        self.deadline = deadline

    def fetch(self, addr, venue):
        if not hasattr(self.local, 'session'):
            self.local.session = requests.Session()
        payload = {'type': 'clearinghouseState', 'user': addr}
        if venue=='xyz':
            payload['dex'] = 'xyz'
        reason = '网络异常'
        for attempt in range(3):
            if time.monotonic() >= self.deadline:
                return '超时'
            if attempt:
                time.sleep(1.5 * attempt)
            with self.lock:
                delay = max(0., self.next_request - time.monotonic())
                if time.monotonic() + delay >= self.deadline:
                    return '超时'
                time.sleep(delay)
                started = time.monotonic()
                if started >= self.deadline:
                    return '超时'
                self.next_request = started + REQUEST_INTERVAL
            try:
                with self.local.session.post(INFO, json=payload, timeout=(4, 9)) as resp:
                    if resp.status_code == 429:
                        with self.lock:
                            self.next_request = max(self.next_request, time.monotonic() + 3)
                        reason = '接口限流'
                        continue
                    resp.raise_for_status()
                    ts, pos = current_positions(resp.json(),venue)
                    if -30 <= time.time() - ts <= RESPONSE_MAX_AGE:
                        return ts, pos
                    reason = '时间异常'
            except requests.RequestException:
                reason = '请求失败'
            except (Invalid, *FORMAT_ERRORS):
                reason = '字段异常'
        return reason


def current_positions(data,venue):
    hits={}
    if type(data['time']) is not int or not isinstance(data['assetPositions'],list):
        raise Invalid('快照缺失')
    # The free source is per-DEX. It does not report unified wallet equity.
    if number(data['marginSummary']['accountValue']) <= EQUITY_FLOOR:
        return data['time']/1000,None
    for item in data['assetPositions']:
        pos=item['position']
        coin=pos['coin']
        if coin not in VENUES[venue]:
            continue
        if coin in hits:
            raise Invalid('同一地址同一合约重复')
        size=number(pos['szi'])
        if size:
            hits[coin]=(size,number(pos['unrealizedPnl']))
    return data['time']/1000,hits


def summary(pairs):
    """Only size determines the side. Sum both sides' signed unrealized PnL."""
    longs=shorts=0
    buy=sell=long_pnl=short_pnl=ZERO
    for qty,pnl in pairs:
        if qty>0:
            longs+=1
            buy+=qty
            long_pnl+=pnl
        elif qty<0:
            shorts+=1
            sell-=qty
            short_pnl+=pnl
    return dict(holders=longs+shorts,long_count=longs,short_count=shorts,
                long_qty=buy,short_qty=sell,net_qty=buy-sell,
                long_pnl_usd=long_pnl,short_pnl_usd=short_pnl,
                total_pnl_usd=long_pnl+short_pnl)


def whole_market(rows):
    """Do not use a position's notional as its owner's equity."""
    if not isinstance(rows,list) or not rows:
        raise Invalid('缺少市场数据')
    seen=set()
    balance=ZERO
    missing=0
    selected=[]
    for r in rows:
        addr=r['address'].lower()
        if not ADDRESS.fullmatch(addr) or addr in seen:
            raise Invalid('账户地址无效或重复')
        seen.add(addr)
        qty=number(r['size'])
        if not qty:
            continue
        balance+=qty
        if r['account_value'] is None:
            missing+=1
            continue
        if number(r['account_value'])<=EQUITY_FLOOR:
            continue
        value,entry=number(r['notional_size']),number(r['entry_price'])
        if value<=0 or entry<=0:
            raise Invalid('开仓价或市值缺失')
        # This snapshot supplies unsigned notional, not a signed PnL field.
        entry_value=abs(qty)*entry
        pnl=value-entry_value if qty>0 else entry_value-value
        selected.append((qty,pnl))
    if abs(balance)>Decimal('0.00000001'):
        raise Invalid('过滤前多空总量不平衡，疑似缺页')
    if missing==len(rows):
        raise Invalid('账户价值全部未知')
    return dict(summary(selected),unknown=missing,raw_rows=len(rows))


def full_report(raw,previous,now,mode):
    sid,t=check_time(raw,previous,now)
    markets={}
    for page in raw['markets']:
        coin=page['market']
        if coin not in ASSETS:
            continue
        if coin in markets:
            raise Invalid('快照市场重复')
        markets[coin]=page['positions']
    assets={}
    for coin in ASSETS:
        try:
            assets[coin]=whole_market(markets.get(coin))
        except Invalid as error:
            assets[coin]={'error':str(error)}
        except FORMAT_ERRORS:
            assets[coin]={'error':'持仓字段不完整'}
    return dict(mode=mode,snapshot_id=sid,timestamp=t,assets=assets)


def priority_keys(accounts,previous,venue):
    rec=previous.get('next',{}).get(venue,{})
    held=dict.fromkeys(k for k in rec.get('held',[]) if k in accounts)
    return list(held)[:int(BATCH[venue]*.80)]


def rotate(accounts,previous,venue):
    """Keep rechecking open accounts and rotate the rest. Never reuse old PnL."""
    keys=sorted(accounts)
    limit=BATCH[venue]
    rec=previous.get('next',{}).get(venue,{})
    retained=priority_keys(accounts,previous,venue)
    first=bisect_right(keys,rec.get('cursor',''))
    keep=set(retained)
    extra=[k for k in keys[first:]+keys[:first] if k not in keep][:limit-len(keep)]
    return retained+extra,extra[-1] if extra else ''


def lookup_order(queues):
    """Spread each venue's requests over the same window, keeping its priority order."""
    slots=max((len(keys) for keys,_ in queues.values()),default=0)
    for slot in range(slots):
        for venue,(keys,_) in queues.items():
            i=slot*len(keys)//slots
            if i<(slot+1)*len(keys)//slots:
                yield venue,keys[i]


def free_report(previous,accounts,board_at,deadline):
    reader=Reader(deadline)
    queues={v:rotate(accounts,previous,v) for v in VENUES}
    kept={v:{} for v in VENUES}
    times=[]
    with ThreadPoolExecutor(max_workers=22) as pool:
        tasks={}
        for v,tag in lookup_order(queues):
            tasks[pool.submit(reader.fetch,accounts[tag],v)]=(v,tag)
        for future in as_completed(tasks):
            v,k=tasks[future]
            ret=future.result()
            if isinstance(ret,tuple):
                kept[v][k]=ret
    now=time.time()
    assets={}
    next_round={}
    for v,(keys,cursor) in queues.items():
        valid={k:kept[v][k] for k in keys if k in kept[v] and -30<=now-kept[v][k][0]<=FREE_REPORT_MAX_AGE}
        times.extend(ts for ts,hits in valid.values())
        held=[k for k,(ts,hits) in valid.items() if hits]
        # If the deadline cut off the tail, resume at the last completed
        # rotating address. A retained holder is not a rotation cursor.
        if cursor and cursor not in kept[v]:
            prior=previous.get('next',{}).get(v,{})
            retained=set(priority_keys(accounts,previous,v))
            cursor=next((k for k in reversed(keys) if k in kept[v] and k not in retained),
                        prior.get('cursor',''))
        next_round[v]={'held':held,'cursor':cursor}
        for coin in VENUES[v]:
            if not valid:
                assets[coin]={'error':'本轮未取得有效持仓'}
                continue
            qualified=[hits for ts,hits in valid.values() if hits is not None]
            positions=[hits[coin] for hits in qualified if coin in hits]
            assets[coin]=dict(summary(positions),checked=len(valid),qualified=len(qualified),
                              failed=len(keys)-len(valid))
    if not times:
        raise Invalid('接口不可用，未使用旧记录')
    return dict(mode='free',timestamp=int(max(times)),first=int(min(times)),board_at=board_at,
                pool_size=len(accounts),assets=assets,next=next_round)


def quantity(x,sign=False):
    s=format(abs(number(x)),'f')
    if '.' in s:
        s=s.rstrip('0').rstrip('.')
    return ('-' if x<0 else '+' if sign and x>0 else '')+s


def usd(x):
    if x!=0 and abs(x)<Decimal('0.005'):
        return ('+' if x>0 else '-')+'不足0.005'
    return f'{x:+,.2f}' if x else '0.00'


def add_lot_sizes(result):
    # Never assume a particular broker's contract specifications.
    for coin,m in result['assets'].items():
        value=os.getenv('VC_'+UNITS[coin]+'_UNITS_PER_LOT','').strip()
        if not value or 'error' in m:
            continue
        try:
            factor=number(value)
            if factor<=0:
                raise Invalid('每手数量必须大于 0')
        except Invalid:
            m['lot_error']=True
            continue
        m.update(units_per_lot=factor,long_lots=m['long_qty']/factor,
                 short_lots=m['short_qty']/factor,net_lots=m['net_qty']/factor)


def render(result):
    mode=result['mode']
    lines=['📊 胜利循环｜四品种持仓 V4.3']
    if mode=='free':
        lines += [f"{nz(result['first'])}–{nz(result['timestamp'],'%H:%M')} 新西兰时间",
                  f"免费滚动样本 · 名单 {result['pool_size']:,} 户 · 非全平台"]
    else:
        label='本地回放' if mode=='file' else 'GoldRush 市场快照'
        lines += [f"{label} · {nz(result['timestamp'])} NZ",'浮盈亏按快照市值和开仓均价计算']
    scope='查询时合约账户权益' if mode=='free' else '快照账户价值'
    lines+=[scope+' > 100 美元 · 只计未平仓',
            '数量差 = 多头 − 空头 · 总浮盈亏 = 多头 + 空头']
    for coin,title in ASSETS.items():
        m=result['assets'][coin]
        lines.extend(['',title+' '+coin])
        if 'error' in m:
            lines.append('⚠️ '+m['error']+'，本轮跳过')
            continue
        scope=f"持仓 {m['holders']:,} 户（多 {m['long_count']:,} / 空 {m['short_count']:,}）"
        if mode=='free':
            scope+=f" · 查 {m['checked']:,} 户，达标 {m['qualified']:,} 户"
        lines.append(scope)
        if m.get('unknown'):
            lines.append(f"⚠️ 另有 {m['unknown']} 户价值未知，未计入")
        if m.get('failed'):
            lines.append(f"⚠️ {m['failed']} 户未核实，已排除")
        if m.get('lot_error'):
            lines.append('⚠️ 每手数量配置无效，未折算手数')
        if not m['holders']:
            lines.append('已核实范围内数量差 0，总浮盈亏 0.00 美元')
            continue
        lines.append(f"数量 · 多 {quantity(m['long_qty'])} / 空 {quantity(m['short_qty'])}")
        lines.append(f"多空数量差 {quantity(m['net_qty'],True)} {UNITS[coin]}")
        if 'net_lots' in m:
            gap=m['net_lots']
            shown=quantity(round(gap,8),True) if not gap or abs(gap)>=Decimal('0.00000001') else ('+' if gap>0 else '-')+'不足0.00000001'
            lines.append(f"多空手数差 {shown} 手（每手 {quantity(m['units_per_lot'])} {UNITS[coin]}）")
        lines.append(f"浮盈亏 · 多 {usd(m['long_pnl_usd'])} / 空 {usd(m['short_pnl_usd'])}")
        lines.append(f"多空总浮盈亏 {usd(m['total_pnl_usd'])} 美元")
    lines+=['','数量按原生单位，仅配置合约规格后折算手数。']
    if mode=='free':
        lines.append('按所在合约市场的账户权益筛选，未合并其他市场和现货。')
    return '\n'.join(lines)


def load_previous(path,mode):
    try:
        d=json.loads((path/'latest.json').read_bytes())
        if d.get('version')!='PM4' or d.get('mode')!=mode:
            return {}
        if type(d.get('timestamp')) is not int:
            return {}
        if mode!='free' and not d.get('snapshot_id'):
            return {}
        for item in d.get('next',{}).values():
            if not isinstance(item.get('cursor'),str) or not all(isinstance(k,str) for k in item['held']):
                return {}
        return d
    except (OSError,*FORMAT_ERRORS):
        return {}


def save(path,result,report):
    def encode(obj):
        return json.dumps(obj,ensure_ascii=False,default=str,allow_nan=False,separators=(',',':'))
    path.mkdir(parents=True,exist_ok=True)
    for name,content in [('latest.md',report),('latest.json',encode(result))]:
        tmp=path/f'.{os.getpid()}.{name}.tmp'
        tmp.write_text(content+'\n',encoding='utf-8')
        tmp.replace(path/name)
    with (path/'history.jsonl').open('a',encoding='utf-8') as fp:
        fp.write(encode({k:v for k,v in result.items() if k!='next'})+'\n')


def notify(report):
    try:
        from telegram_send import send
    except ModuleNotFoundError as exc:
        if exc.name != 'telegram_send':
            raise
        token = os.getenv('TELEGRAM_BOT_TOKEN', '').strip()
        chat = os.getenv('TELEGRAM_CHAT_ID', '').strip()
        if not token or not chat:
            raise SystemExit('未配置 Telegram，报告已保存。仅本地预览请加 --no-send。') from None
        try:
            reply = requests.post('https://api.telegram.org/bot' + token + '/sendMessage',
                                  data={'chat_id': chat, 'text': report}, timeout=(5, 20))
            if reply.ok and reply.json().get('ok') is True:
                return
        except (requests.RequestException, ValueError, AttributeError):
            pass
        raise SystemExit('Telegram 发送失败，请检查原有配置。') from None
    try:
        send(report)
    except Exception:
        raise SystemExit('telegram_send 发送失败，请检查原有配置。') from None


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',choices=['free','goldrush'],default=os.getenv('VC_POSITION_SOURCE','free'))
    parser.add_argument('--snapshot',type=Path,help='本地完整 JSON 快照，离线回放')
    parser.add_argument('--no-send',action='store_true',help='不发送。选择在线付费源时仍消耗额度')
    parser.add_argument('--output',type=Path)
    args=parser.parse_args(argv)
    mode='file' if args.snapshot else args.source
    if mode not in ('free','goldrush','file'):
        parser.error('请检查 VC_POSITION_SOURCE')
    preview=args.no_send or mode=='file'
    path=args.output or Path('position_replay' if mode=='file' else
                             'position_preview' if preview else 'position_reports')
    if preview and path.resolve()==Path('position_reports').resolve():
        parser.error('预览请使用独立目录')
    previous=load_previous(path,mode)
    try:
        if mode=='file':
            raw=json.loads(args.snapshot.read_bytes(),parse_float=Decimal)
            result=full_report(raw,previous,raw['timestamp'],mode)
        elif mode=='goldrush':
            raw=fetch(previous)
            result=full_report(raw,previous,time.time(),mode)
        else:
            deadline=time.monotonic()+RUN_BUDGET
            accounts,board_at=leaderboard()
            result=free_report(previous,accounts,board_at,deadline)
        add_lot_sizes(result)
        result['version']='PM4'
        result['retrieved_at']=datetime.now(timezone.utc).isoformat()
        report=render(result)
    except Unchanged as e:
        print(e)
        return 0
    except (Invalid,RuntimeError) as e:
        print(str(e),file=sys.stderr)
        return 1
    except (OSError,*FORMAT_ERRORS):
        print('数据读取失败，本轮未计算。',file=sys.stderr)
        return 1
    save(path,result,report)
    print(report)
    if not preview:
        notify(report)
    return 0


if __name__=='__main__':
    raise SystemExit(main())
