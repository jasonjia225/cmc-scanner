"""胜利循环 · 四品种持仓 V4.4 | Python 3.10+
auto 模式按小时从 Vike 获取候选名单，在 Hyperliquid 分市场核实最新权益和头寸。
仅保留合约账户权益严格超过 100 美元且持仓不为零的记录。每轮 xyz 最多 4500 户，
BTC 最多 2000 户。缺少密钥或名单失效时明确标记榜单回退。vike 模式禁止回退。
free 为原榜单模式。goldrush 需明确指定，可能产生费用。--snapshot 离线回放。
--no-send 预览不发消息。--scheduled 用于 GitHub 自动去重，--force 手动复查。
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from email.utils import parsedate_to_datetime
from bisect import bisect_right
import threading
import argparse
import base64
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
    """Read only. Pace the whole process, including retries, below 9 requests/s."""
    def __init__(self, deadline):
        self.lock = threading.Lock()
        self.local = threading.local()
        self.next_request = 0.0
        self.interval = REQUEST_INTERVAL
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
                self.next_request = started + self.interval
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


def run_queries(accounts, queues, deadline, vike=False):
    reader=Reader(deadline)
    if vike:
        reader.interval=0.112  # <= 536/min, 1072 of 1200 weight, including retries
    kept={v:{} for v in VENUES}
    note(f"Hyperliquid 开始核实，xyz {len(queues['xyz'][0]):,} 户，BTC {len(queues['main'][0]):,} 户。")
    with ThreadPoolExecutor(max_workers=22) as pool:
        tasks={}
        for v,tag in lookup_order(queues):
            tasks[pool.submit(reader.fetch,accounts[tag],v)]=(v,tag)
        for done, future in enumerate(as_completed(tasks), 1):
            if done % 1000 == 0:
                print(f'已处理 {done:,} / {len(tasks):,} 个查询任务', flush=True)
            v,k=tasks[future]
            ret=future.result()
            if isinstance(ret,tuple):
                kept[v][k]=ret
    return kept


def free_report(previous,accounts,board_at,deadline):
    queues={v:rotate(accounts,previous,v) for v in VENUES}
    kept=run_queries(accounts, queues, deadline)
    times=[]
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


# Vike is an address index only. Never use its PnL, account values or
# balances to admit a position, even if the row happens to include them.
VIKE_URL = 'https://data.vike.io/v1/hyperliquid/positions'
PAGE_SIZE = 5000
# One refresh per UTC hour with a restored cache. 16 * 24 = 384 requests.
MAX_PAGES = 16
INDEX_AGE = 90 * 60
NEW_PAGE_AGE = 30 * 60
DISCOVERY_BUDGET = 100
GOLD, NASDAQ, OIL = VENUES['xyz']
WEIGHTS = {'xyz': (GOLD, NASDAQ, GOLD, OIL, GOLD, NASDAQ, GOLD, OIL, GOLD, NASDAQ),
           'main': ('BTC',)}


def note(message, warning=False):
    """Messages must be fixed text or counters. No external response bodies."""
    print(('::warning::' if warning and os.getenv('GITHUB_ACTIONS') else '') + message,
          flush=True)
    filename = os.getenv('GITHUB_STEP_SUMMARY')
    if filename:
        with open(filename, 'a', encoding='utf-8') as stream:
            stream.write(message + '\n\n')


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name('.' + path.name + '.tmp')
    temp.write_bytes(data)
    temp.replace(path)


def decode_page(data, coin, now):
    """Multiple node-state timestamps can coexist in a discovery page."""
    rows = data['positions']
    cursor = data.get('nextCursor')
    if not isinstance(rows, list) or len(rows) > PAGE_SIZE:
        raise Invalid('Vike 名单格式异常')
    if cursor is not None and (not isinstance(cursor, str) or len(cursor) > 8192):
        raise Invalid('Vike 翻页标记异常')
    if not rows and cursor:
        raise Invalid('Vike 返回空的中间页')
    addresses = set()
    oldest = now
    omitted = 0
    for row in rows:
        addr = row['wallet'].lower()
        if row['symbol'] != coin or not ADDRESS.fullmatch(addr):
            raise Invalid('Vike 合约或地址不匹配')
        if not number(row['size_token']):
            continue
        stamp = row.get('state_ts') or row.get('snapshot_ts')
        stamp = datetime.fromisoformat(stamp.replace('Z', '+00:00'))
        if stamp.tzinfo is None:
            raise Invalid('Vike 时间缺少时区')
        at = int(stamp.timestamp())
        if not -90 <= now - at <= NEW_PAGE_AGE:
            omitted += 1
            continue
        oldest = min(oldest, at)
        addresses.add(addr)
    if rows and not addresses:
        raise Invalid('Vike 名单过期或无有效仓位')
    return addresses, cursor, oldest, omitted


class VikeDenied(Invalid):
    pass


def download_page(client, key, coin, cursor, deadline):
    params = {'symbol': coin, 'open_only': 'true', 'limit': PAGE_SIZE}
    if cursor:
        params['cursor'] = cursor
    left = deadline - time.monotonic()
    if left <= 1:
        raise Invalid('Vike 名单查询超时')
    try:
        with client.get(VIKE_URL, params=params, headers={'X-API-KEY': key},
                        allow_redirects=False, timeout=(min(7, left), min(20, left))) as r:
            if r.status_code != 200:
                error = VikeDenied if r.status_code in (401, 403, 429) else Invalid
                raise error({401: 'Vike 密钥无效', 403: 'Vike 访问被拒绝',
                               429: 'Vike 限流或额度不足'}.get(
                                   r.status_code, f'Vike HTTP {r.status_code}'))
            return decode_page(r.json(), coin, int(time.time()))
    except requests.RequestException:
        raise Invalid('Vike 连接失败或响应无效') from None
    except FORMAT_ERRORS:
        raise Invalid('Vike 数据格式异常') from None


def vike_roster(path, key, deadline):
    """Refresh each index independently. Discard incomplete downloads.

    Only addresses and rotation metadata are cached. GitHub caches can be
    readable by forks, so encrypt the address lists, including timestamps.
    """
    if not key:
        raise Invalid('未设置 VIKE_API_KEY')
    try:
        from cryptography.fernet import Fernet, InvalidToken
    except ImportError:
        raise Invalid('缺少 cryptography 依赖') from None
    cipher = Fernet(base64.urlsafe_b64encode(
        hashlib.sha256(b'victory-cycle/positions/v44\0' + key.encode()).digest()))
    fn = path / 'vike.bin'
    now = int(time.time())
    hour = now // 3600
    cached = {}
    try:
        cached = json.loads(cipher.decrypt(fn.read_bytes()))
        if not isinstance(cached, dict) or cached.get('schema') != 1:
            cached = {}
    except (OSError, InvalidToken, ValueError):
        pass
    old = {coin: x for coin, x in cached.get('markets', {}).items()
           if coin in ASSETS and -90 <= now - x['at'] <= INDEX_AGE and x['addresses']}
    if cached.get('hour') == hour:
        if not old:
            raise Invalid(cached.get('warning') or '本小时无有效 Vike 名单')
        note('Vike 使用本小时缓存，仍逐户重新查询 Hyperliquid。')
        return old, cached.get('warning', '')

    def store(markets, warning):
        obj = {'schema': 1, 'hour': hour, 'markets': markets, 'warning': warning}
        atomic(fn, cipher.encrypt(json.dumps(obj, separators=(',', ':')).encode()))

    calls = 0
    lock = threading.Lock()
    stop = threading.Event()

    def fetch_market(coin):
        nonlocal calls
        cursor = None
        cursors, ids = set(), set()
        oldest, omitted = now, 0
        with requests.Session() as client:
            while True:
                with lock:
                    if stop.is_set() or calls >= MAX_PAGES:
                        raise Invalid('Vike 本小时请求已停止')
                    calls += 1
                try:
                    batch, cursor, stamp, stale = download_page(
                        client, key, coin, cursor, deadline)
                except Invalid as exc:
                    if isinstance(exc, VikeDenied):
                        stop.set()
                    raise
                ids.update(batch)
                oldest = min(oldest, stamp)
                omitted += stale
                if not cursor:
                    break
                if cursor in cursors:
                    raise Invalid('Vike 返回重复翻页标记')
                cursors.add(cursor)
        if not ids:
            raise Invalid('Vike 名单为空')
        return dict(at=oldest, addresses=sorted(ids), omitted=omitted)

    # Independent markets run in parallel, cursors within one market stay serial.
    # An interrupted BTC download cannot discard a complete xyz index.
    markets, issues = {}, {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        work = {pool.submit(fetch_market, c):c for c in ASSETS}
        for fut in as_completed(work):
            coin = work[fut]
            try:
                markets[coin] = fut.result()
            except Invalid as exc:
                issues[coin] = str(exc)
                if coin in old and time.time() - old[coin]['at'] <= INDEX_AGE:
                    markets[coin] = dict(old[coin], reused=True)
    note(f'本次 Vike 请求 {calls} 次，上限 {MAX_PAGES} 次。')
    if issues:
        detail = list(dict.fromkeys(issues.values()))
        warning = '、'.join(UNITS[c] for c in issues) + ' 名单异常（' + '，'.join(detail) + '）'
    else:
        warning = ''
    store(markets, warning)
    if not markets:
        raise Invalid(warning)
    return markets, warning


def choose_candidates(markets, previous):
    """Rotate independently within each coin. Shared xyz wallets cost one call."""
    accounts, members, queues, owners = {}, {}, {}, {}
    cursors = previous.get('cursors', {})
    for venue, coins in VENUES.items():
        rings = {}
        for coin in coins:
            tags = set()
            for addr in markets.get(coin, {}).get('addresses', []):
                tag = public_id(addr)
                accounts[tag] = addr
                tags.add(tag)
            members[coin] = tags
            ring = sorted(tags)
            start = bisect_right(ring, cursors.get(coin, ''))
            rings[coin] = iter(ring[start:] + ring[:start])
        selected = {}
        while rings and len(selected) < BATCH[venue]:
            for coin in WEIGHTS[venue]:
                if coin not in rings:
                    continue
                for tag in rings[coin]:
                    if tag not in selected:
                        selected[tag] = coin
                        break
                else:
                    del rings[coin]
                if len(selected) == BATCH[venue]:
                    break
        owners[venue] = selected
        queues[venue] = (list(selected), None)
    return accounts, members, queues, owners


def vike_report(previous, markets, deadline):
    accounts, members, queues, owners = choose_candidates(markets, previous)
    kept = run_queries(accounts, queues, deadline, vike=True)
    now = time.time()
    times, assets = [], {}
    cursors = dict(previous.get('cursors', {}))
    for venue, (keys, _) in queues.items():
        valid = {k: kept[venue][k] for k in keys if k in kept[venue]
                 and -30 <= now - kept[venue][k][0] <= FREE_REPORT_MAX_AGE}
        times.extend(t for t, _ in valid.values())
        # Advance only through completed lookups, in selection order.
        for k in valid:
            cursors[owners[venue][k]] = k
        for coin in VENUES[venue]:
            pool = members[coin]
            checked = pool.intersection(valid)
            if not pool:
                assets[coin] = {'error': 'Vike 候选名单不完整或过期'}
                continue
            if not checked:
                assets[coin] = {'error': '本品种未核实到候选地址'}
                continue
            # Each xyz lookup also verifies the other two contracts. Include
            # newly opened positions, but do not inflate roster coverage.
            positions = {k: hits[coin] for k, (_, hits) in valid.items()
                         if hits and coin in hits}
            assets[coin] = dict(summary(positions.values()),
                                candidates=len(pool), checked=len(checked),
                                qualified=sum(valid[k][1] is not None for k in checked),
                                failed=len(pool.intersection(keys)) - len(checked),
                                extra=len(positions.keys() - pool),
                                reused=markets[coin].get('reused', False),
                                omitted=markets[coin]['omitted'])
    if not times:
        raise Invalid('Hyperliquid 全部查询失败，本轮不推送虚假零持仓')
    return dict(mode='vike', first=int(min(times)), timestamp=int(max(times)),
                roster_at=min(x['at'] for x in markets.values()), assets=assets,
                cursors=cursors)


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
    lines=['📊 胜利循环｜四品种持仓 V4.4']
    if mode=='vike':
        lines += [f"{nz(result['first'])}–{nz(result['timestamp'],'%H:%M')} 新西兰时间",
                  f"Vike 候选名单（最早 {nz(result['roster_at'])} NZ）· Hyperliquid 逐户核实",
                  "覆盖率按各品种候选名单计算 · 非全平台"]
    elif mode=='free':
        lines += [f"{nz(result['first'])}–{nz(result['timestamp'],'%H:%M')} 新西兰时间",
                  f"免费滚动样本 · 名单 {result['pool_size']:,} 户 · 非全平台"]
    else:
        label='本地回放' if mode=='file' else 'GoldRush 市场快照'
        lines += [f"{label} · {nz(result['timestamp'])} NZ",'浮盈亏按快照市值和开仓均价计算']
    if result.get('warning'):
        lines.append('⚠️ ' + result['warning'])
    scope='查询时合约账户权益' if mode in ('free','vike') else '快照账户价值'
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
        if mode=='vike':
            lines.append(f"候选 {m['candidates']:,} 户 · 已核实 {m['checked']:,} 户"
                         f"（{m['checked']/m['candidates']:.1%}）· 权益达标 {m['qualified']:,} 户")
            if m['extra']:
                scope += f" · 含同市场另查到的 {m['extra']:,} 户"
            if m.get('reused'):
                lines.append('⚠️ 名单沿用上次缓存，仓位和权益已重新核实')
            if m['omitted']:
                lines.append(f"⚠️ 已剔除时间异常的 {m['omitted']} 条候选记录")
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
    if mode in ('free','vike'):
        lines.append('按所在合约市场的账户权益筛选，未合并其他市场和现货。')
    return '\n'.join(lines)


def load_previous(path,mode):
    try:
        d=json.loads((path/'latest.json').read_bytes())
        if d.get('version')!='PM4' or d.get('mode')!=mode:
            return {}
        if type(d.get('timestamp')) is not int:
            return {}
        if mode=='vike' and (not isinstance(d.get('cursors'),dict)
                or not all(isinstance(k,str) for k in d['cursors'].values())):
            return {}
        if mode not in ('free','vike') and not d.get('snapshot_id'):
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


def already_sent(path, slot, source):
    try:
        sent = json.loads((path / 'sent.json').read_bytes())
        return sent['slot'] == slot and sent['source'] == source
    except (OSError, *FORMAT_ERRORS):
        return False


def online_scan(path, mode, key, deadline):
    warning = ''
    if mode in ('vike', 'auto'):
        try:
            markets, warning = vike_roster(
                path, key, min(deadline, time.monotonic() + DISCOVERY_BUDGET))
        except Invalid as error:
            if mode == 'vike':
                raise
            warning = f'{error}，本轮回退至公开榜单抽样'
            note(warning, True)
        else:
            if warning:
                note(warning, True)
            note('Vike 候选地址数  ' + ' · '.join(
                f"{UNITS[c]} {len(markets[c]['addresses']):,}" for c in ASSETS if c in markets))
            result = vike_report(load_previous(path, 'vike'), markets, deadline)
            result['warning'] = warning
            return result
    accounts, board_at = leaderboard()
    result = free_report(load_previous(path, 'free'), accounts, board_at, deadline)
    result['warning'] = warning
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    choices = ('auto', 'vike', 'free', 'goldrush')
    parser.add_argument('--source', choices=choices, default=os.getenv('VC_POSITION_SOURCE', 'auto'))
    parser.add_argument('--snapshot', type=Path, help='本地完整 JSON 快照，离线回放')
    parser.add_argument('--no-send', action='store_true', help='不发消息，在线查询仍使用接口额度')
    parser.add_argument('--scheduled', action='store_true', help='同一半小时内成功发送后自动去重')
    parser.add_argument('--force', action='store_true', help='本次忽略半小时内的重复检查')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args(argv)
    mode = 'file' if args.snapshot else args.source
    if mode not in (*choices, 'file'):
        parser.error('请检查 VC_POSITION_SOURCE')
    preview = args.no_send or mode == 'file'
    path = args.output or Path('position_replay' if mode == 'file' else
                               'position_preview' if preview else 'position_reports')
    if preview and path.resolve() == Path('position_reports').resolve():
        parser.error('预览请使用独立目录')
    key = os.getenv('VIKE_API_KEY', '').strip()
    source = ('vike' if key else 'free') if mode == 'auto' else mode
    slot = int(time.time()) // 1800
    scheduled = args.scheduled and not preview
    if scheduled:
        event = 'GitHub 定时' if os.getenv('GITHUB_EVENT_NAME') == 'schedule' else '手动或外部触发'
        note(f'持仓监控 V4.4 · {event} · {nz(slot * 1800)} NZ 起的半小时')
        if not args.force and already_sent(path, slot, source):
            note('该半小时已经成功推送，重复触发不再查询或发送。需要重查时勾选“立即重查”。')
            return 0
    try:
        if mode in ('file', 'goldrush'):
            previous = load_previous(path, mode)
            raw = json.loads(args.snapshot.read_bytes(), parse_float=Decimal) if mode == 'file' else fetch(previous)
            result = full_report(raw, previous, raw['timestamp'] if mode == 'file' else time.time(), mode)
        else:
            result = online_scan(path, mode, key, time.monotonic() + RUN_BUDGET)
        add_lot_sizes(result)
        result['version'] = 'PM4'
        result['retrieved_at'] = datetime.now(timezone.utc).isoformat()
        report = render(result)
    except Unchanged as error:
        note(str(error))
        return 0
    except (Invalid, RuntimeError) as error:
        note(str(error), True)
        return 1
    except (OSError, *FORMAT_ERRORS):
        note('数据读取失败，本轮未计算。', True)
        return 1
    save(path, result, report)
    print(report, flush=True)
    if not preview:
        notify(report)
        if scheduled:
            # Only record delivery after Telegram has acknowledged it.
            atomic(path / 'sent.json', json.dumps({'slot': slot, 'source': source}).encode())
            note('Telegram 推送成功。本轮数据来源为 ' +
                 {'vike': 'Vike 名单和 Hyperliquid 核实', 'free': 'Hyperliquid 公开榜单抽样',
                  'goldrush': 'GoldRush 快照'}[result['mode']] + '。')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
