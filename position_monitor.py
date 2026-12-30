"""胜利循环 · 独立持仓监控 V2.0 | Hyperliquid mainnet | Python 3.10+.
每次执行采集一次。保留 position_reports/latest.json 以继续比较。
python position_monitor.py --no-send --output preview_reports
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import json
import os
from pathlib import Path
import re
import sys
import threading
import time
from zoneinfo import ZoneInfo

import requests

INFO = 'https://api.hyperliquid.xyz/info'
BOARD = 'https://stats-data.hyperliquid.xyz/Mainnet/leaderboard'
SOURCE = 'hyperliquid-mainnet-v2'
NZ = ZoneInfo('Pacific/Auckland')
ASSETS = {'xyz:GOLD': '🟡 黄金', 'BTC': '🟠 比特币'}
SIDES = {'long': '多头', 'short': '空头'}
FIELDS = ('long_usd', 'short_usd', 'gap_usd')
ZERO = Decimal(0)
ROSTER_SIZE = 120
MIN_EQUITY = 1_000_000
ROSTER_TTL = 86400
MAX_AGE = 240
MIN_INTERVAL, MAX_INTERVAL = 600, 1320
MIN_COVERAGE = 95
ADDRESS = re.compile(r'0x[0-9a-f]{40}')
BAD_DATA = (KeyError, ValueError, TypeError, AttributeError, InvalidOperation, OverflowError)


def number(value):
    x = Decimal(str(value))
    if not x.is_finite():
        raise ValueError('nonfinite')
    return x


def nz(stamp, fmt='%m-%d %H:%M'):
    return datetime.fromtimestamp(stamp, NZ).strftime(fmt)


def roster_from_board(data):
    """Select once per day. Weekly activity excludes large dormant wallets."""
    ranked = {}
    for row in data['leaderboardRows']:
        try:
            addr = row['ethAddress'].lower()
            value = number(row['accountValue'])
            if value < MIN_EQUITY or not ADDRESS.fullmatch(addr):
                continue
            if number(dict(row['windowPerformances'])['week']['vlm']) > 0:
                ranked[addr] = max(value, ranked.get(addr, ZERO))
        except BAD_DATA:
            continue
    if len(ranked) < ROSTER_SIZE:
        raise ValueError('insufficient leaderboard rows')
    return sorted(sorted(ranked, key=lambda a: (-ranked[a], a))[:ROSTER_SIZE])


def valid_roster(obj, now):
    try:
        members = obj['members']
        return (0 <= now - obj['selected_at'] < 2 * ROSTER_TTL
                and len(members) == len(set(members)) == ROSTER_SIZE
                and all(ADDRESS.fullmatch(a) for a in members))
    except BAD_DATA:
        return False


def choose_roster(old, now):
    cached = valid_roster(old, now)
    if cached and now - old['selected_at'] < ROSTER_TTL:
        return old, ''
    for attempt in range(2):
        try:
            resp = requests.get(BOARD, timeout=(6, 40))
            resp.raise_for_status()
            members = roster_from_board(resp.json())
            return {'selected_at': now, 'members': members}, ''
        except (requests.RequestException, *BAD_DATA):
            if not attempt:
                time.sleep(2)
    if cached:
        return old, '名单刷新失败，沿用上次名单，持仓仍重新读取'
    return {}, '未取得有效的公开账户名单，本轮不计算'


def position(data, coin):
    """Return a validated timestamp and signed size, notional, signed PnL.
    An empty, successful snapshot is distinct from a failed response.
    """
    ts = data['time']
    if type(ts) is not int or not isinstance(data['assetPositions'], list):
        raise ValueError('bad snapshot')
    found = None
    for item in data['assetPositions']:
        p = item['position']
        if not isinstance(p['coin'], str) or not p['coin']:
            raise ValueError('invalid symbol')
        if p['coin'] != coin:
            continue
        if found is not None:
            raise ValueError('duplicate position')
        size, usd, pnl = (number(p[k]) for k in ('szi', 'positionValue', 'unrealizedPnl'))
        if not size or usd <= 0:
            raise ValueError('invalid open position')
        found = [str(size), str(usd), str(pnl)]
    return ts / 1000, found


class Reader:
    """Read only. Pace the whole process, including retries, below 7 requests/s."""
    def __init__(self):
        self.lock = threading.Lock()
        self.local = threading.local()
        self.next_request = 0.0
        self.deadline = time.monotonic() + 205

    def fetch(self, addr, coin):
        if not hasattr(self.local, 'session'):
            self.local.session = requests.Session()
        payload = {'type': 'clearinghouseState', 'user': addr}
        if ':' in coin:
            payload['dex'] = coin.split(':', 1)[0]
        reason = '网络异常'
        for attempt in range(3):
            if attempt:
                time.sleep(1.5 * attempt)
            with self.lock:
                delay = max(0., self.next_request - time.monotonic())
                if time.monotonic() + delay >= self.deadline:
                    return '超时'
                time.sleep(delay)
                self.next_request = time.monotonic() + 0.16
            try:
                with self.local.session.post(INFO, json=payload, timeout=(4, 9)) as resp:
                    if resp.status_code == 429:
                        with self.lock:
                            self.next_request = max(self.next_request, time.monotonic() + 3)
                        reason = '接口限流'
                        continue
                    resp.raise_for_status()
                    ts, pos = position(resp.json(), coin)
                    if -30 <= time.time() - ts <= MAX_AGE:
                        return ts, pos
                    reason = '时间异常'
            except requests.RequestException:
                reason = '请求失败'
            except BAD_DATA:
                reason = '字段异常'
        return reason


def collect(members):
    reader = Reader()
    samples = {coin: {} for coin in ASSETS}
    with ThreadPoolExecutor(max_workers=12) as pool:
        tasks = {pool.submit(reader.fetch, a, c): (c, a) for a in members for c in ASSETS}
        for future in as_completed(tasks):
            coin, addr = tasks[future]
            samples[coin][addr] = future.result()
    return samples


def frame_for(members, sample, now):
    """Only successful, fresh, per-venue responses can establish a flat wallet."""
    stamps, missing, positions, errors = [], [], {}, Counter()
    for i, addr in enumerate(members):
        row = sample.get(addr, '未返回')
        if isinstance(row, str) or not -30 <= now - row[0] <= MAX_AGE:
            missing.append(str(i))
            errors[row if isinstance(row, str) else '采集耗时过长'] += 1
            continue
        ts, pos = row
        stamps.append(ts)
        if pos is not None:
            positions[str(i)] = pos
    if len(stamps) * 100 < MIN_COVERAGE * len(members) or not stamps:
        return None, dict(errors)
    lo, hi = min(stamps), max(stamps)
    return {'at': int((lo + hi) / 2), 'first': lo, 'last': hi,
            'missing': missing, 'positions': positions}, dict(errors)


def valid_frames(frames, size):
    """Do not infer closed positions from malformed state or legacy data."""
    allowed = set(map(str, range(size)))
    try:
        if not isinstance(frames, list) or len(frames) > 2:
            return []
        for f in frames:
            missing = set(f['missing'])
            if (not missing <= allowed or not set(f['positions']) <= allowed - missing
                    or len(missing) * 100 > (100 - MIN_COVERAGE) * size
                    or not 0 < f['first'] <= f['at'] + 1
                    or not f['at'] <= f['last'] <= f['first'] + MAX_AGE + 30):
                return []
            for pos in f['positions'].values():
                s, v, _ = map(number, pos)
                if not s or v <= 0:
                    return []
        if len(frames) == 2 and not MIN_INTERVAL <= frames[1]['at'] - frames[0]['at'] <= MAX_INTERVAL:
            return []
        return frames
    except BAD_DATA:
        return []


def totals(frame, cohort):
    d = {k: ZERO for k in ('long_usd', 'short_usd', 'long_pnl_usd', 'short_pnl_usd')}
    d['holders'] = 0
    for i, pos in frame['positions'].items():
        if i not in cohort:
            continue
        s, value, pnl = map(number, pos)
        side = 'long' if s > 0 else 'short'
        d[side + '_usd'] += value
        d[side + '_pnl_usd'] += pnl
        d['holders'] += 1
    d['gap_usd'] = d['long_pnl_usd'] - d['short_pnl_usd']
    return d


def loss_adds(frames, cohort, values):
    """Count only the same losing wallets adding twice to the same side."""
    losing = [k for k in SIDES if values[k + '_pnl_usd'] < 0]
    if len(frames) < 3:
        return {side: None for side in losing}
    counts = {side: 0 for side in losing}
    for i in cohort:
        positions = [f['positions'].get(i) for f in frames]
        if not all(positions) or any(number(p[2]) >= 0 for p in positions):
            continue
        a, b, c = (number(p[0]) for p in positions)
        if 0 < a < b < c and 'long' in counts:
            counts['long'] += 1
        if 0 > a > b > c and 'short' in counts:
            counts['short'] += 1
    return counts


def evaluate(frame, prior, size, reset=''):
    """All displayed levels and changes use a single common cohort for this run."""
    current = set(map(str, range(size))) - set(frame['missing'])
    frames = [frame]
    advance = True
    note = reset or '首次采集'
    if prior:
        gap = frame['at'] - prior[-1]['at']
        if gap < -30:
            note = '采集时间异常，重建基准'
        elif gap < MIN_INTERVAL:
            advance = False
            note = '间隔不足，保留原基准'
        elif gap > MAX_INTERVAL:
            note = '间隔过长，重建基准'
        else:
            for other in reversed(prior):
                matched = current - set(other['missing'])
                if len(matched) * 100 < size * MIN_COVERAGE:
                    note = '共同样本不足，重建基准'
                    break
                current = matched
                frames.insert(0, other)
    last = totals(frame, current)
    result = dict(last, sample_count=len(current), at=frame['at'],
                  loss_adds=loss_adds(frames, current, last),
                  comparison=None, observations=len(frames))
    if len(frames) >= 2:
        prev = totals(frames[-2], current)
        result['comparison'] = dict({k: last[k] - prev[k] for k in FIELDS},
                                    at=frames[-2]['at'])
    else:
        result['baseline_note'] = note
    # A manual repeat within 10 minutes must not create a second add.
    return result, frames[-2:] if advance else prior


def analyse(roster, samples, now, previous, notice=''):
    members = roster.get('members', [])
    same_source = previous.get('source') == SOURCE
    same = same_source and previous.get('roster', {}).get('members') == members
    result = {'source': SOURCE, 'retrieved_at': datetime.fromtimestamp(now, timezone.utc).isoformat(),
              'roster': roster, 'assets': {}, 'frames': {}, 'notice': notice}
    if not members:
        return result
    for coin in ASSETS:
        old = previous.get('frames', {}).get(coin) if same else None
        prior = valid_frames(old, len(members))
        frame, errors = frame_for(members, samples.get(coin, {}), now)
        if frame is None:
            result['assets'][coin] = {'error': '有效样本不足，本轮不计算',
                                      'sample_count': len(members) - sum(errors.values()),
                                      'errors': errors}
            result['frames'][coin] = []
            continue
        reset = '名单已更新，重建基准' if same_source and not same else ''
        metrics, keep = evaluate(frame, prior, len(members), reset)
        metrics.update(first=frame['first'], last=frame['last'], errors=errors)
        result['assets'][coin] = metrics
        result['frames'][coin] = keep
    return result


def money(x, sign=False):
    amount = number(x)
    if not amount:
        return '0'
    prefix = '+' if sign and amount > 0 else ('-' if amount < 0 else '')
    if abs(amount) < 100:
        if abs(amount) < Decimal('0.01'):
            return f'{prefix}{abs(amount):f} 美元'
        return f'{prefix}{abs(amount):,.2f} 美元'
    return f'{prefix}{abs(amount) / 10000:,.2f}'


def describe_loss(metric):
    values = metric['loss_adds']
    if not values:
        return '两侧均无整体浮亏' if metric['holders'] else '样本无持仓'
    parts = []
    for k, count in values.items():
        if count is None:
            status = f"待观察 {metric['observations']}/3"
        elif count:
            status = f'{count} 户连续加仓'
        else:
            status = '未见连续加仓'
        parts.append(f"{SIDES[k]}整体浮亏，{status}")
    return ' ｜ '.join(parts)


def render(result):
    now = datetime.fromisoformat(result['retrieved_at']).timestamp()
    lines = ['📊 胜利循环｜多空持仓监控', nz(now) + ' 新西兰时间',
             'Hyperliquid 大额账户样本 · 单位 万美元']
    if result['notice']:
        lines.append('⚠️ ' + result['notice'])
    for coin, m in result['assets'].items():
        n = len(result['roster']['members'])
        title = ASSETS[coin] + ' ' + coin
        lines.extend(['', title])
        if 'error' in m:
            lines.append(f"⚠️ {m['error']}（{m['sample_count']}/{n}）")
            continue
        comp = m['comparison']
        span = ('较 ' + nz(comp['at'], '%H:%M')) if comp else m['baseline_note']
        lines.append(f"{m['sample_count']}/{n} 户 · 持仓 {m['holders']} 户 · {span}")
        for label, key in zip(('多头持仓', '空头持仓', '浮盈亏差（多−空）'), FIELDS):
            diff = f"（变化 {money(comp[key], True)}）" if comp else ''
            lines.append(label + ' ' + money(m[key], key == 'gap_usd') + diff)
        lines.append('亏损方加仓｜' + describe_loss(m))
    return '\n'.join(lines)


def load_previous(path):
    try:
        data = json.loads((path / 'latest.json').read_text(encoding='utf-8'))
        if (isinstance(data, dict) and data.get('source') == SOURCE
                and isinstance(data.get('roster'), dict) and isinstance(data.get('frames'), dict)):
            return data
    except (OSError, ValueError):
        pass
    return {}


def save(path, result, report):
    path.mkdir(parents=True, exist_ok=True)
    def encode(record):
        return json.dumps(record, ensure_ascii=False, default=str, allow_nan=False,
                          separators=(',', ':'))
    for name, body in (('latest.md', report), ('latest.json', encode(result))):
        temp = path / f'.{name}.{os.getpid()}.tmp'
        temp.write_text(body + '\n', encoding='utf-8')
        temp.replace(path / name)
    summary = {k: v for k, v in result.items() if k not in ('roster', 'frames')}
    summary['selected_at'] = result['roster'].get('selected_at')
    with (path / 'history.jsonl').open('a', encoding='utf-8') as f:
        f.write(encode(summary) + '\n')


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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--no-send', action='store_true', help='本地预览，不推送')
    parser.add_argument('--output', type=Path, help='状态目录，默认正式与预览分开')
    args = parser.parse_args(argv)
    path = args.output or Path('position_preview' if args.no_send else 'position_reports')
    previous = load_previous(path)
    roster, note = choose_roster(previous.get('roster'), int(time.time()))
    samples = collect(roster['members']) if roster else {}
    result = analyse(roster, samples, time.time(), previous, note)
    report = render(result)
    save(path, result, report)
    print(report)
    if not args.no_send:
        notify(report)
    if not roster or any('error' in m for m in result['assets'].values()):
        print('数据不足，已跳过受影响的品种。', file=sys.stderr)


if __name__ == '__main__':
    main()
