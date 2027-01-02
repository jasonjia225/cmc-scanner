"""胜利循环 · 四品种固定账户 V5.0.5 | Python 3.10+
首次用 Vike 黄金、纳指、原油和 BTC 的候选名单建池。过期行只取地址，
用 Hyperliquid 复查实际持仓后再排名。逐户核实各市场权益。
固定名单只使用 Hyperliquid 公开只读接口重新核实。绝不随持仓变化替换地址。
手机竖排，每项单独一行。分列多头和空头的手数、浮盈亏。总手数差为多头减空头，总浮盈亏按原正负号相加。
每手默认按一个原生数量单位展示。
配置 VC_GOLD_UNITS_PER_LOT、VC_XYZ100_UNITS_PER_LOT、VC_CL_UNITS_PER_LOT、
VC_BTC_UNITS_PER_LOT 后按对应的每手数量折算。这不代表任何经纪商的每手规格。
--no-send 使用独立预览目录。--force 只影响半小时推送去重。
--source goldrush 是原有可选付费快照，只有显式指定才会使用。
"""


from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from itertools import islice
import threading
import argparse
import base64
import hashlib
import json
import os
import re
import time
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from zoneinfo import ZoneInfo

import requests


VERSION = 'V5.0.5'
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
# Shared across all threads, retries, venues and initialization batches.
REQUEST_INTERVAL = 0.112
RUN_BUDGET = 810
BATCH = {'xyz':4500, 'main':2000}
RESPONSE_MAX_AGE = 90
SCAN_MAX_AGE = 900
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
                with self.local.session.post(INFO, json=payload, timeout=(4, 9), allow_redirects=False) as resp:
                    if resp.status_code == 429:
                        with self.lock:
                            self.next_request = max(self.next_request, time.monotonic() + 3)
                        reason = '接口限流'
                        continue
                    if resp.status_code != 200:
                        reason = '接口请求失败'
                        continue
                    ts, pos = current_positions(resp.json(parse_float=Decimal),venue)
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
    seen=set()
    if type(data['time']) is not int or not isinstance(data['assetPositions'],list):
        raise Invalid('快照缺失')
    # Account value is evaluated on the specific DEX, separately for xyz and main.
    if number(data['marginSummary']['accountValue']) <= EQUITY_FLOOR:
        return data['time']/1000,None
    for item in data['assetPositions']:
        pos=item['position']
        coin=pos['coin']
        if coin not in VENUES[venue]:
            continue
        if coin in seen:
            raise Invalid('同一地址同一合约重复')
        seen.add(coin)
        size=number(pos['szi'])
        if size:
            hits[coin]=(size,number(pos['unrealizedPnl']))
    return data['time']/1000,hits


def lookup_order(queues):
    """Spread each venue's requests over the same window, keeping its priority order."""
    slots=max((len(keys) for keys,_ in queues.values()),default=0)
    for slot in range(slots):
        for venue,(keys,_) in queues.items():
            i=slot*len(keys)//slots
            if i<(slot+1)*len(keys)//slots:
                yield venue,keys[i]


VIKE_URL = 'https://data.vike.io/v1/hyperliquid/positions'
PAGE_SIZE = 5000
# Bootstrap only. The request ceiling includes retries, across all symbols.
MAX_PAGES = 16
NEW_PAGE_AGE = 30 * 60
DISCOVERY_BUDGET = 180  # Within the same 810-second run budget.
RETRY_DELAYS = (1, 3)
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


# Never put a plaintext address list in a GitHub cache, report or artifact.
SCHEMA = 'fixed-pm5'
BUILD = 'building.bin'
POOL = 'pool.bin'
BLOCK_SIZE = 900


def vault(key):
    if not key:
        raise Invalid('请保留原有 VIKE_API_KEY，用于创建和读取加密名单。')
    try:
        from cryptography.fernet import Fernet
    except ImportError:
        raise Invalid('缺少 cryptography，请使用配套工作流。') from None
    return Fernet(base64.urlsafe_b64encode(
        hashlib.sha256(b'victory-cycle/pm5/fixed-roster\0' + key.encode()).digest()))


def seal(path, state, cipher):
    payload = json.dumps(state, ensure_ascii=True, separators=(',', ':')).encode()
    atomic(path, cipher.encrypt(payload))


def unseal(path, cipher):
    from cryptography.fernet import InvalidToken
    try:
        obj = json.loads(cipher.decrypt(path.read_bytes()))
        if obj['schema'] != SCHEMA or type(obj['start']) is not int:
            raise Invalid('名单格式异常，已停止。')
        return obj
    except (OSError, InvalidToken, *FORMAT_ERRORS):
        raise Invalid('无法读取加密名单，请核对原 VIKE_API_KEY 或恢复备份。不会自动更换账户。') from None


def valid_list(seq):
    return (isinstance(seq, list) and len(set(seq)) == len(seq) and
            all(isinstance(a, str) and ADDRESS.fullmatch(a) for a in seq))


def load_pool(path, cipher):
    obj = unseal(path / POOL, cipher)
    try:
        pools = obj['pools']
        if (obj['phase'] != 'fixed' or set(pools) != set(VENUES) or
                any(not valid_list(pools[v]) or not 0 < len(pools[v]) <= BATCH[v]
                    for v in VENUES)):
            raise Invalid('固定账户池校验失败，未替换名单。')
    except FORMAT_ERRORS:
        raise Invalid('无效的固定账户池。') from None
    return obj


def candidate_time(row, now):
    """Only a recent position state may supply size. Collection time can lag it."""
    stamp = row.get('state_ts')
    if stamp is None:
        stamp = row.get('snapshot_ts')
    if not isinstance(stamp, str):
        return None
    try:
        parsed = datetime.fromisoformat(stamp.replace('Z', '+00:00'))
        if parsed.tzinfo is None:
            return None
        at = parsed.timestamp()
    except (ValueError, OSError, OverflowError):
        return None
    return at if -90 <= now - at <= NEW_PAGE_AGE else None


def decode_page(data, coin, now):
    rows = data['positions']
    cursor = data.get('nextCursor')
    if not isinstance(rows, list) or len(rows) > PAGE_SIZE:
        raise Invalid('Vike 名单格式异常')
    if cursor is not None and (not isinstance(cursor, str) or len(cursor) > 8192):
        raise Invalid('Vike 翻页标记异常')
    if not rows and cursor:
        raise Invalid('Vike 返回空的中间页')
    records = []
    for row in rows:
        addr = row['wallet'].lower()
        if row['symbol'] != coin or not ADDRESS.fullmatch(addr):
            raise Invalid('Vike 合约或地址不匹配')
        at = candidate_time(row, now)
        # Discard the untrusted size, not the candidate. Never use a delayed
        # wallet's old position, even as a tie-breaker or at a page boundary.
        size = None if at is None else abs(number(row['size_token']))
        records.append((addr, at, size))
    return records, cursor


class VikeDenied(Invalid):
    pass


class VikeTransient(Invalid):
    """Temporary transport or upstream failure. Messages never include URLs or tokens."""


def download_page(client, key, coin, cursor, deadline):
    params = {'symbol': coin, 'open_only': 'true', 'limit': PAGE_SIZE}
    if cursor:
        params['cursor'] = cursor
    left = deadline - time.monotonic()
    if left <= 1:
        raise Invalid('Vike 名单查询超时')
    try:
        with client.get(VIKE_URL, params=params, headers={'X-API-KEY': key},
                        allow_redirects=False, timeout=(min(7, left), min(30, left))) as r:
            if r.status_code in (408, 500, 502, 503, 504):
                raise VikeTransient(f'Vike HTTP {r.status_code}')
            if r.status_code != 200:
                error = VikeDenied if r.status_code in (401, 403, 429) else Invalid
                raise error({401: 'Vike 密钥无效', 403: 'Vike 访问被拒绝',
                               429: 'Vike 限流或额度不足'}.get(
                                   r.status_code, f'Vike HTTP {r.status_code}'))
            try:
                payload = r.json(parse_float=Decimal)
            except ValueError:
                raise VikeTransient('Vike 返回的 JSON 无效') from None
            return decode_page(payload, coin, int(time.time()))
    except requests.exceptions.SSLError:
        raise Invalid('Vike 安全连接校验失败') from None
    except requests.Timeout:
        raise VikeTransient('Vike 请求超时') from None
    except (requests.exceptions.ChunkedEncodingError, requests.exceptions.ContentDecodingError):
        raise VikeTransient('Vike 响应传输不完整') from None
    except requests.ConnectionError:
        raise VikeTransient('Vike 连接失败') from None
    except requests.RequestException:
        raise Invalid('Vike 请求异常') from None
    except FORMAT_ERRORS:
        raise Invalid('Vike 数据格式异常') from None


def rankings(key, deadline):
    """Read all pages. Unranked addresses must be resolved before selection."""
    remaining = MAX_PAGES
    mutex = threading.Lock()
    halted = threading.Event()

    def read_page(session, coin, cursor, page_no):
        nonlocal remaining
        for attempt in range(len(RETRY_DELAYS) + 1):
            with mutex:
                if halted.is_set() or remaining <= 0:
                    raise Invalid('Vike 未能完整翻页，不用截断的排名建池。')
                remaining -= 1
            try:
                return download_page(session, key, coin, cursor, deadline)
            except VikeTransient as exc:
                if attempt == len(RETRY_DELAYS) or time.monotonic()+RETRY_DELAYS[attempt]+1 >= deadline:
                    raise Invalid(f'第 {page_no} 页 · {exc}，本轮未使用不完整名单。') from None
                delay = RETRY_DELAYS[attempt]
                note(f'{coin} 第 {page_no} 页 · {exc}，{delay} 秒后重试该页。')
                if halted.wait(delay):
                    raise Invalid('已停止本次名单查询。') from None

    def discover(coin):
        cursor = None
        seen, rows = set(), {}
        with requests.Session() as session:
            while True:
                page, cursor = read_page(session, coin, cursor, len(seen)+1)
                for addr, stamp, size in page:
                    old = rows.get(addr)
                    if stamp is None:
                        rows.setdefault(addr, (None, None))
                        continue
                    if old is not None and old[0] == stamp and old[1] != size:
                        raise Invalid('同一时刻存在矛盾仓位，等待下一次完整排名。')
                    if old is None or old[0] is None or stamp > old[0]:
                        rows[addr] = (stamp, size)
                if not cursor:
                    break
                if cursor in seen:
                    raise Invalid('Vike 返回重复翻页标记')
                seen.add(cursor)
        sizes = {a: size for a, (_, size) in rows.items() if size is None or size > 0}
        if not sizes:
            raise Invalid('Vike 未取得有效排名，未新建名单。')
        return sizes

    rank, review = {}, {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = {pool.submit(discover, c): c for c in ASSETS}
        for f in as_completed(jobs):
            coin = jobs[f]
            try:
                sizes = f.result()
            except Invalid as exc:
                halted.set()
                for task in jobs:
                    task.cancel()
                raise Invalid(f'{coin} ｜ {exc}') from None
            if None in sizes.values():
                # Keep exact decimal weights only in encrypted progress until
                # the affected symbol can be sorted. No PnL or balances here.
                review[coin] = {a: str(q) if q is not None else None for a, q in sizes.items()}
                note(f'{coin} 时间异常或过期 {sum(q is None for q in sizes.values()):,} 条，仅保留地址，待逐户复查。')
            else:
                rank[coin] = sorted(sizes, key=lambda a: (-sizes[a], a))
    return rank, review


def select(state, venue):
    """Reserve unverified ranks, then refill vacancies until every pick is verified.

    With three liquid lists a 10-slot pass contributes five GOLD, three XYZ100,
    two CL. Duplicate wallets take one slot. Each list walks to its next best
    unused address, and if exhausted, yields its unused slots to the others.
    """
    known = state['verified'][venue]
    queues = {c: iter(state['rank'][c]) for c in VENUES[venue]}
    chosen = {}
    while queues and len(chosen) < BATCH[venue]:
        for coin in WEIGHTS[venue]:
            if coin not in queues:
                continue
            for a in queues[coin]:
                if a in chosen or (a in known and coin not in known[a]):
                    continue
                chosen[a] = coin
                break
            else:
                del queues[coin]
            if len(chosen) == BATCH[venue]:
                break
    return list(chosen)


def query(reader, jobs):
    """At most one task per (DEX, wallet) here. Failures stay unknown."""
    results = {v: {} for v in VENUES}
    with ThreadPoolExecutor(max_workers=22) as pool:
        tasks = {pool.submit(reader.fetch, addr, venue): (venue, addr)
                 for venue, addr in jobs}
        for i, f in enumerate(as_completed(tasks), 1):
            venue, addr = tasks[f]
            result = f.result()
            if isinstance(result, tuple):
                results[venue][addr] = result
            if i % 1000 == 0:
                print(f'已处理 {i:,} 个查询任务。', flush=True)
    return results


def queue(pools):
    return lookup_order({v: (pools[v], None) for v in VENUES})


def review_queue(review):
    """One clearinghouse read verifies all flagged symbols on the same DEX."""
    return {v: list(dict.fromkeys(addr for coin in coins
                                  for addr, size in review.get(coin, {}).items()
                                  if size is None))
            for v, coins in VENUES.items()}


def build_pool(path, key, cipher, reader, allow_new):
    """Repair uncertain candidates first, then freeze the order and verify picks."""
    progress = path / BUILD
    if progress.exists():
        state = unseal(progress, cipher)
        review = state.get('review', {})
        if (state.get('phase') != 'building' or not isinstance(review, dict)
                or set(state['rank']) != set(ASSETS) - set(review) or not set(review) <= set(ASSETS)
                or any(not isinstance(sizes, dict) or not sizes or not valid_list(list(sizes))
                       for sizes in review.values())
                or set(state['verified']) != set(VENUES)
                or any(not valid_list(seq) or not seq for seq in state['rank'].values())):
            raise Invalid('建池进度校验失败，未重置。')
        note('继续核实首批固定名单。')
    else:
        if not allow_new:
            raise Invalid('未找到固定名单或建池进度，请核对工作流的首次建池检查或恢复备份。')
        start = int(time.time())
        rank, review = rankings(key, min(reader.deadline, time.monotonic()+DISCOVERY_BUDGET))
        state = dict(schema=SCHEMA, phase='building', start=start, rank=rank, review=review,
                     verified={v: {} for v in VENUES})
        seal(progress, state, cipher)
        note('已保存四个品种的候选名单，开始核实权益与持仓。')

    attempted = set()
    while True:
        known = state['verified']
        if review:
            pending = review_queue(review)
            if not any(pending.values()):
                for coin, sizes in review.items():
                    # Verified closed and low-equity addresses have weight zero.
                    # select() also excludes them by their verified holdings.
                    state['rank'][coin] = sorted(sizes, key=lambda a: (-number(sizes[a]), a))
                state.pop('review')
                review = {}
                seal(progress, state, cipher)
                note('时间异常账户复查完成，已按核实后的持仓数量更新候选排名。')
                continue
        else:
            pools = {v: select(state, v) for v in VENUES}
            pending = {v: [a for a in seq if a not in known[v]] for v, seq in pools.items()}
        if not any(pending.values()):
            if not all(pools.values()):
                raise Invalid('某个市场没有符合条件的账户，无法建池。')
            # Never freeze an unverified address or bring cached balances into a report.
            final = dict(schema=SCHEMA, phase='fixed', start=state['start'],
                         sealed_at=int(time.time()), pools=pools)
            if (path / POOL).exists():
                raise Invalid('已存在固定名单，不允许覆盖。')
            seal(path / POOL, final, cipher)
            fixed = load_pool(path, cipher)
            progress.unlink(missing_ok=True)
            note(f"已锁定 xyz {len(pools['xyz']):,} 个不同地址及 BTC {len(pools['main']):,} 个地址。")
            return fixed
        room = int((reader.deadline - time.monotonic() - 13) / reader.interval)
        if room <= 0:
            note('建池进度已保存，下轮继续。未用不完整的账户池推送。')
            return None
        jobs = list(islice((j for j in queue(pending) if j not in attempted),
                           min(BLOCK_SIZE, room)))
        if not jobs:
            note('尚有未核实的高排名账户，已保存进度，下轮重试。', True)
            return None
        attempted.update(jobs)
        batch = query(reader, jobs)
        for venue in VENUES:
            for addr, (_, hits) in batch[venue].items():
                # None denotes verified equity <= 100. An empty list also cannot
                # qualify on this venue. No outstanding request gets such a flag.
                known[venue][addr] = sorted(hits or {})
                for coin in VENUES[venue]:
                    if coin in review and addr in review[coin]:
                        qty = hits[coin][0] if hits and coin in hits else ZERO
                        review[coin][addr] = str(abs(qty))
        if not any(batch.values()):
            raise Invalid('这一批地址均未能核实，保留进度，下轮重试。')
        seal(progress, state, cipher)
        print('核实进度  ' + ' / '.join(f'{v} {len(known[v]):,}' for v in VENUES),
              flush=True)


def summary(pairs):
    """Use signed size for direction only. Both sides keep the exchange's PnL sign."""
    long_qty = short_qty = long_pnl = short_pnl = ZERO
    for qty, pnl in pairs:
        qty = number(qty)
        if qty > 0:
            long_qty += qty
            long_pnl += number(pnl)
        elif qty < 0:
            short_qty -= qty
            short_pnl += number(pnl)
    return dict(long_qty=long_qty, short_qty=short_qty,
                long_pnl_usd=long_pnl, short_pnl_usd=short_pnl,
                net_qty=long_qty-short_qty, total_pnl_usd=long_pnl+short_pnl)


def fixed_report(fixed, reader):
    pools = fixed['pools']
    note('本轮逐户核实固定名单。')
    results = query(reader, queue(pools))
    # Allow a second pass only for transient misses. A successful low-equity
    # or empty wallet stays in the cohort and never needs a replacement.
    missing = {v: [a for a in pools[v] if a not in results[v]] for v in VENUES}
    available = int((reader.deadline-time.monotonic()-13)/reader.interval)
    if any(missing.values()) and available > 0:
        retried = query(reader, islice(queue(missing), available))
        for v in VENUES:
            results[v].update(retried[v])
    now = time.time()
    stamps, assets = [], {}
    for v, coins in VENUES.items():
        good = {a: r for a, r in results[v].items() if -30 <= now-r[0] <= SCAN_MAX_AGE}
        if set(good) != set(pools[v]):
            note(f'{v} 固定名单有未核实地址，对应品种缺报。', True)
            for coin in coins:
                assets[coin] = {'error': '本轮未核实完整，数据暂缺'}
            continue
        stamps.extend(ts for ts, _ in good.values())
        for coin in coins:
            # Use every currently held symbol, regardless of the initial selection.
            assets[coin] = summary(hits[coin] for _, hits in good.values()
                                   if hits and coin in hits)
    if not stamps:
        raise Invalid('两个市场的固定名单都未完整核实，不推送缺失或虚假零值。')
    if any(len(pools[v]) < BATCH[v] for v in VENUES):
        note('初次建池时合格账户不足，已保留全部可核实的合格账户。', True)
    return dict(mode='fixed', first=int(min(stamps)), timestamp=int(max(stamps)), assets=assets)


def online_scan(path, key, allow_new, deadline):
    cipher = vault(key)
    path.mkdir(parents=True, exist_ok=True)
    reader = Reader(deadline)
    if (path / POOL).exists():
        fixed = load_pool(path, cipher)
    else:
        if (path/'sent.json').exists():
            raise Invalid('已有推送记录但固定名单丢失，先恢复加密备份。')
        fixed = build_pool(path, key, cipher, reader, allow_new)
        if fixed is None:
            return None
        required = sum(map(len, fixed['pools'].values())) * reader.interval + 20
        if deadline - time.monotonic() < required:
            note('建池完成，下轮将用全新的持仓数据推送首份报告。')
            return None
    return fixed_report(fixed, reader)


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
    if missing:
        raise Invalid('部分权益未知，无法核实合计值')
    return summary(selected)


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


def quantity(x,sign=False):
    s=format(abs(number(x)),'f')
    if '.' in s:
        s=s.rstrip('0').rstrip('.')
    return ('-' if x<0 else '+' if sign and x>0 else '')+s


def usd(x):
    if x!=0 and abs(x)<=Decimal('0.005'):
        return quantity(x, True)
    return f'{x:+,.2f}' if x else '0.00'


def lot_config():
    factors = {coin: Decimal(1) for coin in ASSETS}
    for coin, unit in UNITS.items():
        raw = os.getenv('VC_'+unit+'_UNITS_PER_LOT', '').strip()
        if raw:
            value = number(raw)
            if value <= 0:
                raise Invalid('每手合约数量必须大于零。')
            factors[coin] = value
    return factors


def side_overview(long_qty, short_qty, long_pnl, short_pnl):
    """Describe only the two cohorts present in this snapshot."""
    if not long_qty and not short_qty:
        return ['【持仓情况】多空均无持仓']
    if not short_qty or not long_qty:
        return ['【持仓情况】仅多头持仓' if long_qty else '【持仓情况】仅空头持仓']
    if long_qty == short_qty:
        volume = '多空手数相同'
    else:
        volume = '多头手数更多' if long_qty > short_qty else '空头手数更多'
    if long_pnl > 0 and short_pnl > 0:
        profit = '双方浮盈'
    elif long_pnl < 0 and short_pnl < 0:
        profit = '双方浮亏'
    elif long_pnl > 0 or short_pnl > 0:
        profit = '多头浮盈' if long_pnl > 0 else '空头浮盈'
    elif long_pnl < 0 or short_pnl < 0:
        profit = '多头浮亏' if long_pnl < 0 else '空头浮亏'
    else:
        profit = '双方持平'
    return ['【手数对比】'+volume, '【盈亏情况】'+profit]


def side_rows(label, qty, pnl, per_lot):
    # The squares identify the side. The signed dollar amount identifies its result.
    marker = '🟩' if label == '多头' else '🟥'
    size = quantity(qty / per_lot) + ' 手' if qty else '0 手（无持仓）'
    return [f'【{label}手数】{size} {marker}', f'【{label}浮盈亏】{usd(pnl)} 美元']


def render(result, factors=None):
    if factors is None:
        factors = lot_config()
    label = {'fixed': '固定账户', 'file': '本地回放', 'goldrush': '市场快照'}[result['mode']]
    end = result['timestamp']
    lines = [f'📊 胜利循环｜四品种持仓 {VERSION}', '【统计范围】'+label, '【时区】新西兰时间']
    if result.get('first') is not None:
        lines.extend(['【扫描开始】'+nz(result['first']), '【扫描结束】'+nz(end)])
    else:
        lines.append('【快照时间】'+nz(end))
    for i, (coin, title) in enumerate(ASSETS.items(), 1):
        lines.extend(('', f'{i}. {title}'))
        m = result['assets'][coin]
        if 'error' in m:
            lines.append('⚠️ ' + m['error'])
            continue
        per_lot = number(factors.get(coin, 1))
        lines.append(f'【手数换算】{quantity(per_lot)} {UNITS[coin]}/手')
        fields = ('long_qty', 'short_qty', 'long_pnl_usd', 'short_pnl_usd')
        overview = []
        if all(field in m for field in fields):
            lq, sq, lp, sp = (number(m[field]) for field in fields)
            lines.extend(side_rows('多头', lq, lp, per_lot))
            lines.extend(side_rows('空头', sq, sp, per_lot))
            overview = side_overview(lq, sq, lp, sp)
        else:
            # Never infer missing individual sides from a saved signed total.
            lines.append('旧报告未记录多空明细')
        lots = number(m['net_qty']) / per_lot
        lines.append(f'【总手数差】{quantity(lots, True)} 手')
        lines.append(f"【总浮盈亏】{usd(number(m['total_pnl_usd']))} 美元")
        lines.extend(overview)
    return '\n'.join(lines)


def load_previous(path, mode):
    try:
        data = json.loads((path/'latest.json').read_bytes())
        if (data.get('mode')==mode and data.get('snapshot_id') and
                type(data.get('timestamp')) is int):
            return data
    except (OSError, *FORMAT_ERRORS):
        pass
    return {}


def save(path,result,report):
    def encode(obj):
        return json.dumps(obj,ensure_ascii=False,default=str,allow_nan=False,separators=(',',':'))
    path.mkdir(parents=True,exist_ok=True)
    for name,content in [('latest.md',report),('latest.json',encode(result))]:
        tmp=path/f'.{os.getpid()}.{name}.tmp'
        tmp.write_text(content+'\n',encoding='utf-8')
        tmp.replace(path/name)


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


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    choices = ('auto','vike','fixed','goldrush')
    ap.add_argument('--source', choices=choices, default='fixed')
    ap.add_argument('--snapshot', type=Path)
    ap.add_argument('--output', type=Path)
    ap.add_argument('--no-send', action='store_true', help='本地预览，使用独立目录')
    ap.add_argument('--scheduled', action='store_true', help='按半小时去重')
    ap.add_argument('--init-if-missing', action='store_true', help='仅首次无状态时允许建池，已有名单不会重置')
    ap.add_argument('--force', action='store_true', help='立即重查，不更换账户')
    args = ap.parse_args(argv)
    mode = 'file' if args.snapshot else 'goldrush' if args.source=='goldrush' else 'fixed'
    preview = args.no_send or mode=='file'
    path = args.output or Path('position_replay' if mode=='file' else
                               'position_preview' if preview else 'position_reports')
    if preview and path.resolve()==Path('position_reports').resolve():
        ap.error('预览请使用独立目录')
    scheduled = args.scheduled and not preview
    if scheduled and mode == 'fixed':
        note(f'固定账户监测 {VERSION}')
    slot = int(time.time())//1800
    if scheduled and not args.force and already_sent(path, slot, mode):
        note('该半小时已成功推送，本次不重复。')
        return 0
    try:
        factors = lot_config()
        if mode=='fixed':
            result = online_scan(path, os.getenv('VIKE_API_KEY','').strip(),
                                 args.init_if_missing or not scheduled, time.monotonic()+RUN_BUDGET)
            if result is None:
                return 0
        else:
            previous = load_previous(path, mode)
            if mode=='file':
                raw = json.loads(args.snapshot.read_bytes(), parse_float=Decimal)
                now = raw['timestamp']
            else:
                raw, now = fetch(previous), time.time()
            result = full_report(raw, previous, now, mode)
        result['version'] = 'PM5'
        report = render(result, factors)
        save(path, result, report)
    except Unchanged as error:
        note(str(error))
        return 0
    except (Invalid, RuntimeError) as error:
        note(str(error), True)
        return 1
    except (OSError, *FORMAT_ERRORS):
        note('程序无法核实全部字段或读写状态，已停止且未发送。', True)
        return 1
    print(report, flush=True)
    if not preview:
        notify(report)
        if scheduled:
            atomic(path / 'sent.json', json.dumps({'slot':slot,'source':mode}).encode())
            note('Telegram 报告已推送。')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
