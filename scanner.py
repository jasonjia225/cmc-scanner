"""胜利循环 V6.9.1. Research only, with no broker orders or position queries.

自主推荐
每轮在主计划门槛下方独立列出最多一个限价方案，不使用评分、MA10 限制或主计划的持仓状态。
按 4 小时和 1 小时趋势选择方向，等待 15 分钟突破后回踩或均线附近的转向确认。只读已有的同源行情。
用显示价位和往返模拟成本计算净回报与净风险，至少达到 2 倍。信号在下一根 15 分钟线收盘时失效。
此栏目使用本地规则，无需模型密钥。不下单、不推算成交、不计入旧模拟和回测，不影响原有提醒。
reports/latest.json 的 autonomous 记录当轮筛选结果。价格以标注的数据源为准，实际价格及费用需核对。

手机竖排报告
每个周期和每个价格单独一行。30分钟方向仅用于显示，使用相同来源已收盘的15分钟K线两两合成。
至少需要60根完整的30分钟K线，缺少最新一对时不显示该方向。不改变评分、交易限制或推送频率。

比特币和以太坊的日线试用设置
仅针对 Coinbase 现货。默认按固定 UTC+2 的零点合成日线，每根需要连续 24 根已收盘小时线。
这是按截图推算的时差，不代表接入 CMC。可用 VC_COINBASE_D1_UTC 设置整数小时偏移。
例如设为 3 表示 UTC+3，设为 0 则恢复 Coinbase 原生日线。奥克兰当地时间会自动随夏令时变换，
程序不会猜测 MT4 服务器是否或何时换时。请用 MT4 新日线的实际出现时间核对。
现有 15 分钟、1 小时、4 小时的分段不变。已有的 CMC MT4 原生行情不经此转换。
历史回放仅对来源标签以 Coinbase 空格开头的 BTC、ETH 数据应用合成日线的偏移。

手机或 iPad 升级
常规 Telegram 推送请覆盖根目录的 telegram_send.py，兼容 V6.9.0 的旧标题。
同步覆盖 scanner.py 后，本地报告和独立提醒也使用双红点标题，扫描版本显示 V6.9.1。
保留原报告、定时任务和持仓监控。
MA10 只看已收盘日线。收盘确认反向穿越的当天重新计为 Day 1，接下来的 Day 2 限制新计划方向。
没有反向确认时最多延续至 Day 3。单纯盘中刺穿不翻向。待核实和数据异常汇总只保留在后台。

可选的 CMC MT4 云端行情
未配置时继续用原有来源。要和 MT4 图表对齐，先向 CMC NZ 确认自己账户的云端只读访问权限、
行情许可和对应品种。网页版和 MT4 分开，不能假设两边的日线相同。MetaApi 是第三方服务，
可能收费。代码不会开通该服务，也不读取持仓、下单或修改订单。不要将交易密码写入任何配置。
报告、运行日志和历史文件可能包含行情，请先确保只有获授权的人能访问。

仅在已有获准的 MetaApi G2 只读连接时使用。验证接口会返回账户资料，程序只核对平台、券商、
服务器和只读标志，不保存余额或个人资料。使用限制在该账户和所需读取接口的令牌。
在运行 scanner.py 的工作流步骤中，把下列三项并入该步骤现有的 env，保留原有变量。

    env:
      VC_CMC_MT4: ${{ secrets.VC_CMC_MT4 }}
      VC_CMC_ACCOUNT_ID: ${{ secrets.VC_CMC_ACCOUNT_ID }}
      VC_CMC_TOKEN: ${{ secrets.VC_CMC_TOKEN }}

在仓库的 Settings → Secrets and variables → Actions 里创建同名 Secrets。
VC_CMC_ACCOUNT_ID 填 MetaApi 的账户资源 ID，VC_CMC_TOKEN 填受限令牌。
VC_CMC_MT4 填一行 JSON。下面仅示范比特币，务必换成实际区域、MT4 服务器名和品种代码。
{"region":"new-york","server":"替换为完整服务器名","symbols":{"BTC":"BITCOIN.p"}}
symbols 支持 NAS100、GOLD、SILVER、BTC、ETH、DE40、HK50、WTI。只填写已核实的合约。
没有映射或数据不完整的品种沿用备用来源。已有主计划跟踪原来源，防止换价误碰止盈止损。
CMC MT4 以图表 Bid 为参考，Ask 用于估计点差。仅用已收盘 K 线，报价跳动次数不计作成交量。
在报告中核对实际行情来源。后台 reports/latest.json 的 cmc_mt4.status 仅表示连接检查结果，
各品种是否真正选用 MT4 看 assets 内的 proxy_source、timeframe_sources 和 source_attempts。

切换行情来源时，只用新来源的已收盘日线重算 MA10 限制。
日线或报价无法同源核实时，暂停该品种的新计划，继续管理已有计划。
主模拟至少 10 分。9 分只观察，通过风控时独立记录。形态提醒单独处理。
reports/latest.json 的 statistics.v67 包含各组净值、分策略及品种统计。
notification_state.study67.recent 保留最近 64 条结算记录，分组间不可相加。
1R 是计划总数量乘首次入场到初始止损的距离，所有新版模拟均从半仓开始。
可选 VC_COST_BPS 设往返下限，VC_SLIPPAGE_BPS 设单边滑点，单位为基点。
模拟成本取下限和可见买卖差价中的较大值，加两次单边滑点。未计隔夜融资。
回放时 signals.json 为主模拟，comparisons.json 为 9 分组和独立对照。
未提供 --events 时历史回放不执行新闻暂停。线上日历失效仍暂停新模拟。

python scanner.py             -> reports/latest.json and reports/latest.md
python scanner.py --help      -> historical replay options
"""
import argparse
import re
from functools import lru_cache
from zoneinfo import ZoneInfo
import copy
import math
import tempfile
from collections import Counter


import json, os, time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import quote
import numpy as np
import pandas as pd
import requests

S = requests.Session()
S.headers.update({'User-Agent':'Mozilla/5.0 CMC-research-scanner/1.0','Accept':'application/json'})
UTC=timezone.utc


ASSETS = [
 ('US NDAQ 100 - Cash','^NDX','Yahoo Finance NDX cash index proxy'),
 ('Gold - Cash','GC=F','Yahoo Finance COMEX gold futures proxy'),
 ('Silver - Cash','SI=F','Yahoo Finance COMEX silver futures proxy'),
 ('Bitcoin (USD)',None,'Coinbase BTC-USD spot'),
 ('Ethereum (USD)',None,'Coinbase ETH-USD spot'),
 ('Germany 40 - Cash','^GDAXI','Yahoo Finance DAX cash index proxy'),
 ('Hong Kong 50 - Cash','^HSI','Yahoo Finance Hang Seng cash index proxy'),
 ('Crude Oil West Texas - Cash','CL=F','Yahoo Finance NYMEX WTI futures proxy'),
]
INDEX_FUTURES={'Germany 40 - Cash':'FDAX=F','US NDAQ 100 - Cash':'NQ=F','Hong Kong 50 - Cash':'HSI=F'}

INDEX_EXTRA_FUTURES={'US NDAQ 100 - Cash':['MNQ=F'],'Germany 40 - Cash':['FDXM=F'],'Hong Kong 50 - Cash':[]}
OANDA_INDEX={'US NDAQ 100 - Cash':'NAS100_USD','Germany 40 - Cash':'DE30_EUR','Hong Kong 50 - Cash':'HK33_HKD'}

OANDA_COMMODITIES={'Gold - Cash':'XAU_USD','Silver - Cash':'XAG_USD','Crude Oil West Texas - Cash':'WTICO_USD'}

INDEX_ETFS={'Germany 40 - Cash':['EXS1.DE'], 'US NDAQ 100 - Cash':['QQQ'], 'Hong Kong 50 - Cash':['2800.HK']}

def volume_allowed(name,d):
    if d.attrs.get('proxy_source','').startswith(('OANDA ',CMC_PREFIX)):
        return False
    return name != 'NZD/USD' and (name not in INDEX_FUTURES or (d.attrs.get('futures',False) or d.attrs.get('etf',False)))

VERSION = "V6.9.1"
TF = {'15m': 900, '1h': 3600, '1d': 86400}
SECONDS = {'15m': 900, '1h': 3600, '4h': 14400, '1d': 86400}
PUSH_MIN_SCORE = 9  # Inclusive final score for the scheduled report.
MIN_SCORE = 10  # Main simulated plans, separate from observation-only alerts.
CONFLICT_FLOOR = 8  # Keep the original veto even when the other side is not shown.
TRACK_BARS = 8
US_STOCKS = {'NVDA','MU','MSTR','TSLA','SNDK','US NDAQ 100 - Cash'}
DOUBLE_REVERSAL = 'Double Bottom/Top Reversal'
MODES = {'Trend':'趋势回调','Range Breakout':'区间突破',
         DOUBLE_REVERSAL:'双顶双底','BOLL Reversal':'布林反转'}


def utc(value=None):
    if value is None:
        return pd.Timestamp.now(tz='UTC')
    stamp = pd.Timestamp(value)
    return stamp.tz_localize('UTC') if stamp.tzinfo is None else stamp.tz_convert('UTC')


def iso(value):
    return utc(value).isoformat().replace('+00:00','Z')


def nz(value):
    return utc(value).tz_convert('Pacific/Auckland').strftime('%m-%d %H:%M')


def fresh_bar(frame, tf, now):
    if frame is None or frame.empty:
        return False
    age = (utc(now) - frame.index[-1]).total_seconds() - SECONDS[tf]
    return 0 <= age < SECONDS[tf]


def session_status(name, source, df, tf, now=None):
    if df is None or df.empty:
        return '缺少数据'
    if not fresh_bar(df,tf,now):
        return 'K线过期、未收盘或休市'
    return '可用' if len(df)>=60 else '样本不足60根'


def adjacent(name, tf, before, after, frame):
    """Avoid bridging missing data. US cash blocks run from 09:30 New York."""
    delta = (after-before).total_seconds()
    if delta == SECONDS[tf]:
        return True
    if delta <= 0:
        return False
    if tf=='1d' and frame.attrs.get('daily_sessions'):
        zone=frame.attrs['daily_sessions']
        a,b=((x+pd.Timedelta(days=1,minutes=-1)).tz_convert(zone).date() for x in (before,after))
        following=a+timedelta(days=1)
        while following.weekday()>=5:
            following+=timedelta(days=1)
        return following==b
    if name in US_STOCKS and not frame.attrs.get('futures') and not frame.attrs.get('proxy_source','').startswith(('OANDA ',CMC_PREFIX)):
        a, b = (x.tz_convert('America/New_York') for x in (before,after))
        day = a.date()+timedelta(days=1)
        while day.weekday() >= 5:
            day += timedelta(days=1)
        # Unknown exchange holidays are treated as gaps, never fabricated bars.
        if b.date()!=day:
            return False
        if tf=='1d':
            return True
        last = {'15m':945,'1h':930,'4h':570}[tf]
        return a.hour*60+a.minute == last and b.hour*60+b.minute == 570
    if tf=='1d' and not name.startswith(('Bitcoin','Ethereum')):
        return (before.weekday()==4 and after.weekday()==0 and 71*3600<=delta<=73*3600) or 23*3600<=delta<=25*3600
    return False


def request_json(url,params=None):
    try:
        r=S.get(url,params=params,timeout=13)
        if r.status_code!=200: return None,f'HTTP {r.status_code}'
        return r.json(),None
    except (requests.RequestException,ValueError) as e:
        return None,type(e).__name__

def clean(df,seconds,now=None):
    if df is None or df.empty: return None
    df=df.copy()
    df.index=pd.to_datetime(df.index,utc=True)
    df=df[~df.index.duplicated(keep='last')].sort_index()
    for k in ['open','high','low','close']:
        df[k]=pd.to_numeric(df[k],errors='coerce')
    df=df.dropna(subset=['open','high','low','close'])
    # Timestamps are candle OPEN times. Exclude unfinished bars.
    cutoff=utc(now)
    df=df.replace([np.inf,-np.inf],np.nan).dropna(subset=['open','high','low','close'])
    df=df[(df.low>0)&(df.low<=df[['open','close']].min(axis=1))&
          (df.high>=df[['open','close']].max(axis=1))]
    if 'volume' in df:
        df['volume']=pd.to_numeric(df.volume,errors='coerce').astype(float)
    return df[df.index+pd.Timedelta(seconds=seconds)<=cutoff]

def completed_yahoo(df,interval,meta,now=None):
    """Reject trailing quote rows and bars incomplete at the source's last tick."""
    now=utc(now)
    tick=meta.get('regularMarketTime')
    tick=pd.Timestamp(tick,unit='s',tz='UTC') if type(tick) is int and tick>0 else None
    if interval!='1d':
        df=df[(df.index.second==0)&(df.index.minute%15==0)]
        # A wall clock ahead of a delayed feed cannot close its partial bar.
        cutoff=min(now,tick) if tick is not None else now
        return clean(df,TF[interval],cutoff)

    # Daily chart dates sometimes carry the opening time and sometimes the
    # vendor's nominal date. Use its own exchange-local closing boundary.
    if tick is not None and len(df)>=2 and df.index[-1]==tick:
        df=df.iloc[:-1]
    reg=meta.get('currentTradingPeriod',{}).get('regular',{})
    zone=meta.get('exchangeTimezoneName')
    if zone and reg.get('start') and reg.get('end'):
        try:
            start,end=(pd.Timestamp(reg[k],unit='s',tz='UTC').tz_convert(zone)
                       for k in ('start','end'))
            if start.date()==end.date() and end>start:
                # Normalise back to our convention (index + 1d = bar close).
                minutes=end.hour*60+end.minute
                if minutes==1439:
                    minutes=1440
                local=df.index.tz_convert(zone).tz_localize(None).normalize()
                closes=(local+pd.Timedelta(minutes=minutes)).tz_localize(zone).tz_convert('UTC')
                df=df.copy()
                df.index=closes-pd.Timedelta(days=1)
                df.attrs['daily_sessions']=zone
                if tick is not None and start<=tick<end:
                    now=min(now,tick)
        except (KeyError,TypeError,ValueError,OverflowError):
            pass
    return clean(df,86400,now)


def yahoo(symbol,interval,range_):
    errors=[]
    for host in ['query1.finance.yahoo.com','query2.finance.yahoo.com']:
        url=f'https://{host}/v8/finance/chart/{quote(symbol,safe="")}'
        obj,err=request_json(url,{'interval':interval,'range':range_,'includePrePost':'false'})
        if err: errors.append(f'{host}: {err}');continue
        try:
            result=obj['chart']['result'][0]
            ts=result['timestamp']; q=result['indicators']['quote'][0]
            df=pd.DataFrame({**{k:q[k] for k in ['open','high','low','close']},'volume':q.get('volume',[None]*len(ts))},index=pd.to_datetime(ts,unit='s',utc=True))
            return completed_yahoo(df,interval,result.get('meta',{})),None
        except (ValueError,TypeError,KeyError,IndexError) as e: errors.append(f'{host}: malformed response {e}')
    return None,'; '.join(errors)

# Optional CMC MT4 data through an existing, authorised MetaApi G2 connection.
# This client has three GET-only routes. Account metadata is used solely to
# verify server, read-only mode and broker. Never store a raw HTTP response.
CMC_PREFIX='CMC MT4 '
CMC_CODES={
    'NAS100':'US NDAQ 100 - Cash','GOLD':'Gold - Cash','SILVER':'Silver - Cash',
    'BTC':'Bitcoin (USD)','ETH':'Ethereum (USD)','DE40':'Germany 40 - Cash',
    'HK50':'Hong Kong 50 - Cash','WTI':'Crude Oil West Texas - Cash'
}


def cmc_read(route,ticker=None,tf=None):
    region=json.loads(os.environ['VC_CMC_MT4'])['region']
    account=os.environ['VC_CMC_ACCOUNT_ID'].strip()
    token=os.environ['VC_CMC_TOKEN'].strip()
    if (not re.fullmatch('[a-z0-9][a-z0-9-]{0,40}',region)
            or not re.fullmatch('[A-Za-z0-9_-]{1,80}',account) or not token):
        raise ValueError('invalid connection')
    service='mt-client-api-v1'
    params={}
    if route=='verify':
        path='account-information'
    elif route=='quote':
        path='symbols/'+quote(ticker,safe='')+'/current-price'
        params={'keepSubscription':'false'}
    elif route=='candles' and tf in SECONDS:
        service='mt-market-data-client-api-v1'
        path='historical-market-data/symbols/'+quote(ticker,safe='')+'/timeframes/'+tf+'/candles'
        params={'limit':1000 if tf=='15m' else 400}
    else:
        raise ValueError('unknown data route')
    url=f'https://{service}.{region}.agiliumtrade.ai/users/current/accounts/{account}/{path}'
    r=requests.get(url,headers={'auth-token':token,'Accept':'application/json'},
                   params=params,timeout=(3,6),allow_redirects=False)
    if r.status_code!=200:
        raise ValueError('data unavailable')
    return r.json()


CMC_ERRORS=(requests.RequestException,ValueError,KeyError,TypeError,AttributeError,OverflowError)


@lru_cache(maxsize=1)
def cmc_connection():
    """Cache only the public symbol map and a coarse status for one scan."""
    raw=os.getenv('VC_CMC_MT4','').strip()
    if not raw:
        return {},'disabled'
    try:
        cfg=json.loads(raw)
        server=cfg['server'].strip()
        mapping=cfg['symbols']
        if not (server and isinstance(mapping,dict) and mapping and os.getenv('VC_CMC_TOKEN')
                and os.getenv('VC_CMC_ACCOUNT_ID')):
            return {},'configuration'
        symbols={}
        for key,sym in mapping.items():
            if (key not in CMC_CODES or not isinstance(sym,str) or sym in symbols.values()
                    or not re.fullmatch(r'[a-zA-Z0-9#_][a-zA-Z0-9_. #()+&-]{0,62}',sym) or sym!=sym.strip()):
                return {},'configuration'
            symbols[CMC_CODES[key]]=sym
        info=cmc_read('verify')
        if (info.get('platform')!='mt4' or info.get('investorMode') is not True
                or not re.match(r'^CMC\s*Markets\b',info.get('broker',''),flags=re.I)
                or info.get('server')!=server):
            return {},'broker/server/read-only check failed'
        return symbols,'verified'
    except CMC_ERRORS:
        return {},'connection or configuration unavailable'


def cmc_quote(name,source):
    """Use the Bid displayed on MT4 charts. Keep Ask for the spread model."""
    ticker=cmc_connection()[0].get(name)
    if not ticker or source!=CMC_PREFIX+ticker:
        return None
    try:
        row=cmc_read('quote',ticker)
        at=pd.Timestamp(row['time'])
        clock=pd.Timestamp(row['brokerTime'])
        if (row['symbol']!=ticker or pd.isna(at) or pd.isna(clock)
                or at.tzinfo is None or clock.tzinfo is not None):
            return None
        offset=(clock-utc(at).tz_localize(None)).total_seconds()
        if abs(offset)>14*3600 or offset%60:
            return None
        bid,ask=float(row['bid']),float(row['ask'])
        q=dict(source=source,price=bid,bid=bid,ask=ask,utc=iso(at),
               broker_offset_seconds=int(offset),delayed=False)
        if quote_ok(q,utc()) and entry_spread(q) is not None:
            return q
    except CMC_ERRORS:
        pass
    return None


def cmc_candles(name,ticker,tf,q):
    """Use native MT4 periods, including its D1 boundary. Never round to UTC midnight."""
    try:
        rows=cmc_read('candles',ticker,tf)
        if not isinstance(rows,list) or not rows or any(r['symbol']!=ticker or r['timeframe']!=tf for r in rows):
            return None,'instrument or period mismatch'
        raw=pd.DataFrame(rows)
        opened=pd.to_datetime(raw['time'],errors='raise')
        broker=pd.to_datetime(raw['brokerTime'],errors='raise')
        if (opened.dt.tz is None or broker.dt.tz is not None or opened.isna().any()
                or broker.isna().any() or opened.duplicated().any()):
            return None,'invalid candle timestamps'
        step=pd.Timedelta(seconds=SECONDS[tf])
        offset=pd.Timedelta(seconds=q['broker_offset_seconds'])
        asof=min(utc(),utc(q['utc']))
        # Require the close to be in the past on both the UTC and the broker
        # clocks. Never count the chart's current D1 bar, even at a DST change.
        mask=(opened+step<=asof)&(broker+step<=asof.tz_localize(None)+offset)
        if not mask.any():
            return None,'no completed candles'
        df=raw.loc[mask,['open','high','low','close']].copy()
        df.index=pd.DatetimeIndex(opened[mask])
        df['volume']=np.nan  # Tick counts are not exchange-traded volume.
        frame=clean(df,SECONDS[tf],asof)
        if frame is None or len(frame)!=len(df):
            return None,'invalid candles'
        if tf=='1d' and not name.startswith(('Bitcoin','Ethereum')):
            frame.attrs['daily_sessions']=timezone(offset.to_pytimedelta())
        return frame,None
    except CMC_ERRORS:
        return None,'MT4 candles unavailable'


def oanda_index(name,tf):
    # Optional authorized read-only CFD feed. Tick counts are NOT futures volume.
    token=os.getenv('OANDA_API_TOKEN')
    if not token:return None,'OANDA_API_TOKEN not configured'
    host='api-fxtrade.oanda.com' if os.getenv('OANDA_ENV')=='live' else 'api-fxpractice.oanda.com'
    try:
        r=S.get(f'https://{host}/v3/instruments/{(OANDA_INDEX|OANDA_COMMODITIES)[name]}/candles',
          headers={'Authorization':'Bearer '+token},params={'granularity':{'15m':'M15','1h':'H1','4h':'H4','1d':'D'}[tf], 'count':1300 if tf=='15m' else 500,'price':'M','dailyAlignment':0,'alignmentTimezone':'UTC'},timeout=13)
        if r.status_code!=200:return None,f'OANDA HTTP {r.status_code}'
        rows=[{'time':c['time'],**{k:float(c['mid'][v]) for k,v in zip(('open','high','low','close'),'ohlc')},'volume':np.nan} for c in r.json()['candles'] if c['complete']]
        if not rows:return None,'OANDA no complete candles'
        frame=clean(pd.DataFrame(rows).set_index('time'),SECONDS[tf])
        return frame.loc[(frame.index.asi8//10**9)%SECONDS[tf]==0],None
    except (requests.RequestException,ValueError,KeyError,TypeError):return None,'OANDA request or parse failure'

def twelve_index(name,tf):
    key=os.getenv('TWELVE_DATA_API_KEY')
    suffix={'US NDAQ 100 - Cash':'NDX','Germany 40 - Cash':'DAX','Hong Kong 50 - Cash':'HSI'}[name]
    symbol=os.getenv('TWELVE_DATA_'+suffix+'_SYMBOL')
    if not key or not symbol:return None,'Twelve Data key or instrument not configured'
    obj,err=request_json('https://api.twelvedata.com/time_series',{'symbol':symbol,'interval':{'15m':'15min','1h':'1h','1d':'1day'}[tf],'outputsize':1300 if tf=='15m' else 1000,'timezone':'UTC','apikey':key})
    if err:return None,'Twelve Data request failed'
    try:
        rows=[{'time':r['datetime'],**{k:float(r[k]) for k in ('open','high','low','close')},'volume':np.nan} for r in obj['values']]
        return clean(pd.DataFrame(rows).set_index('time'),TF[tf]),None
    except (KeyError,TypeError,ValueError):return None,'Twelve Data unavailable or invalid candles'

def coinbase_day_offset():
    # Integer hours east of UTC for the target session. Never infer a DST rule
    # from a single observed broker clock, or from the scanner host timezone.
    val=os.getenv('VC_COINBASE_D1_UTC','2').strip()
    if not re.fullmatch(r'[+-]?[0-9]{1,2}',val) or not -12<=int(val)<=14:
        raise ValueError('VC_COINBASE_D1_UTC requires a whole UTC hour from -12 to 14')
    return int(val)


def coinbase_days(hourly,offset,now):
    """Only UTC hour buckets ending by the requested cutoff. No gap filling."""
    if hourly is None or hourly.empty:
        return None,'missing hourly data'
    delta=pd.Timedelta(hours=offset)
    day=pd.Timedelta(days=1)
    close=(utc(now)+delta).floor('D')-delta
    h=hourly.loc[hourly.index<close].sort_index()
    if h.empty or h.index.has_duplicates or not h.index.equals(h.index.floor('h')):
        return None,'invalid hourly timestamps'
    if not {'open','high','low','close','volume'}.issubset(h.columns):
        return None,'missing hourly fields'
    # clean() already validates all live OHLC values. Recheck here so a
    # malformed historical hour cannot disappear into a groupby reduction.
    prices=h[['open','high','low','close']]
    valid=np.isfinite(prices).all(axis=1)&prices.gt(0).all(axis=1)
    valid &= (h.low<=prices[['open','close']].min(axis=1)) & (h.high>=prices[['open','close']].max(axis=1))
    d=aggregate_replay(h.loc[valid],3600,'1d',offset)
    # Require intact recent sessions covering MA10 and the D1/D2/D3 transitions.
    # Older incomplete dates are dropped in full, never replaced by UTC candles.
    if len(d)<13 or not (d.index[-13:]==pd.date_range(end=close-day,periods=13,freq='D')).all():
        return None,'incomplete recent daily sessions'
    d.attrs.update(hourly.attrs)
    d.attrs['d1_offset_hours']=offset
    return d,None


def coinbase(symbol,seconds):
    # Coinbase Exchange candles: [time,low,high,open,close,volume], max 300 buckets.
    # Six H1 pages replace three H1 plus three native D1 pages. Leave room
    # for inclusive endpoint timestamps under the 300-candle API ceiling.
    long_window=seconds==3600 and bool(coinbase_day_offset())
    batch_size=288 if long_window else 200
    rows=[]; errors=[]
    end=int(utc().timestamp()//seconds*seconds)
    for batch in range(6 if seconds==900 or long_window else 3):
        start=end-batch_size*seconds
        obj,err=request_json(f'https://api.exchange.coinbase.com/products/{symbol}/candles',
            {'granularity':seconds,'start':datetime.fromtimestamp(start,UTC).isoformat(),
             'end':datetime.fromtimestamp(end,UTC).isoformat()})
        if err: errors.append(err);break
        if not isinstance(obj,list): errors.append('unexpected JSON response');break
        rows.extend(obj);end=start
        time.sleep(0.18)
    if not rows:return None,'Coinbase: '+('; '.join(errors) or 'empty candles')
    try:
        df=pd.DataFrame(rows,columns=['time','low','high','open','close','volume'])
        df.index=pd.to_datetime(df.pop('time'),unit='s',utc=True)
        return clean(df,seconds),('; '.join(errors) if errors else None)
    except (ValueError,KeyError) as e:return None,f'Coinbase parse: {e}'

def aggregate_4h(hourly, name=None):
    if hourly is None or hourly.empty:return None
    # UTC 4h buckets; accept only four strictly consecutive hourly candles.
    groups=[]
    if not hourly.attrs.get('futures') and name in US_STOCKS and not hourly.attrs.get('proxy_source','').startswith(('OANDA ',CMC_PREFIX)):
        local=hourly.index.tz_convert('America/New_York')
        # Only full 09:30–13:30 regular-session blocks; discard partial session tail.
        mask=(local.hour*60+local.minute>=570)&(local.hour*60+local.minute<810)
        hourly=hourly.loc[mask]
        buckets=hourly.index.tz_convert('America/New_York').normalize()+pd.Timedelta(hours=9,minutes=30)
        buckets=buckets.tz_convert('UTC')
    else:
        buckets=hourly.index.floor('4h')
    for t,g in hourly.groupby(buckets):
        expected=pd.date_range(t,periods=4,freq='h',tz='UTC')
        if len(g)==4 and (g.index==expected).all():
            groups.append((t,g.open.iloc[0],g.high.max(),g.low.min(),g.close.iloc[-1],g.volume.sum(min_count=4) if 'volume' in g else np.nan))
    if not groups:return None
    result=pd.DataFrame(groups,columns=['time','open','high','low','close','volume']).set_index('time');result.attrs.update(hourly.attrs);return result

def oanda_quote(source):
    token=os.getenv('OANDA_API_TOKEN'); account=os.getenv('OANDA_ACCOUNT_ID')
    if not token or not account:return None,'OANDA credentials not configured'
    host='api-fxtrade.oanda.com' if os.getenv('OANDA_ENV')=='live' else 'api-fxpractice.oanda.com'
    try:
        r=S.get(f'https://{host}/v3/accounts/{account}/pricing',headers={'Authorization':'Bearer '+token},params={'instruments':source.split()[1]},timeout=13)
        if r.status_code!=200:return None,f'OANDA HTTP {r.status_code}'
        x=r.json()['prices'][0]
        if x.get('instrument')!=source.split()[1] or x.get('tradeable') is not True:
            return None,'OANDA instrument mismatch or not tradeable'
        bid=float(x['bids'][0]['price']); ask=float(x['asks'][0]['price'])
        stamp=pd.Timestamp(x['time']); age=(pd.Timestamp.now(tz='UTC')-stamp).total_seconds()
        if not (0<bid<=ask and math.isfinite(ask) and -5<=age<=300):return None,'OANDA invalid or stale price'
        return dict(price=(bid+ask)/2,bid=bid,ask=ask,tradeable=True,utc=stamp.isoformat(),source=source,delay_unknown=True,delayed=False,age_seconds=max(0.,age)),None
    except (requests.RequestException,ValueError,KeyError,IndexError,TypeError):return None,'OANDA pricing request or parse failure'

def latest_quote(name, symbol, source):
    if source.startswith(CMC_PREFIX):return cmc_quote(name,source)
    if source.startswith('OANDA '):return oanda_quote(source)[0]
    # Same instrument and provider as signal. Never mix cash, futures or ETF prices.
    try:
        if symbol is None:
            product='BTC-USD' if 'Bitcoin' in name else 'ETH-USD'
            obj,err=request_json(f'https://api.exchange.coinbase.com/products/{product}/ticker')
            if err:return None
            price=float(obj['price']); stamp=pd.Timestamp(obj['time'])
        else:
            if source.startswith('Yahoo Finance '):
                if name in INDEX_FUTURES:
                    symbol=source.split()[2]
                for host in ('query1.finance.yahoo.com','query2.finance.yahoo.com'):
                    obj,err=request_json(f'https://{host}/v8/finance/chart/{quote(symbol,safe="")}',{'interval':'1m','range':'1d','includePrePost':'false'})
                    if err:continue
                    try:
                        meta=obj['chart']['result'][0]['meta']
                        price=float(meta['regularMarketPrice']); stamp=pd.Timestamp(meta['regularMarketTime'],unit='s',tz='UTC')
                        if not -5 <= (pd.Timestamp.now(tz='UTC')-stamp).total_seconds() <=2100:
                            result=obj['chart']['result'][0]
                            pairs=list(zip(result['timestamp'],result['indicators']['quote'][0]['close']))
                            valid=[(ts,v) for ts,v in pairs if v is not None and 60<= (pd.Timestamp.now(tz='UTC')-pd.Timestamp(ts,unit='s',tz='UTC')).total_seconds()<=2160]
                            if not valid:continue
                            ts,price=valid[-1];price=float(price);stamp=pd.Timestamp(ts+60,unit='s',tz='UTC')
                        if not np.isfinite(price) or price<=0:continue
                        break
                    except (KeyError,TypeError,ValueError,IndexError):continue
                else:return None
            else:return None
        age=(pd.Timestamp.now(tz='UTC')-stamp).total_seconds()
        if not np.isfinite(price) or price<=0 or not -5<=age<=2100:return None
        quote_data=dict(price=price,utc=stamp.isoformat(),source=source,delay_unknown=True,age_seconds=max(0,age),delayed=age>300)
        if symbol is None and obj.get('bid') and obj.get('ask'):
            quote_data.update(bid=float(obj['bid']),ask=float(obj['ask']))
        return quote_data
    except (KeyError,TypeError,ValueError,IndexError):return None

def prepare(df):
    """Only backward-looking features. They may be computed once before slicing a replay."""
    if '_adx' in df or df.empty:
        return df
    d=df.copy()
    c,h,l=d.close,d.high,d.low
    tr=pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1)
    def smooth(x):
        return x.ewm(alpha=1/14,min_periods=14,adjust=False).mean()
    atr=smooth(tr)
    pos,neg=h.diff(),-l.diff()
    a=smooth(pos.where((pos>neg)&(pos>0),0.))
    b=smooth(neg.where((neg>pos)&(neg>0),0.))
    d['_adx']=smooth(100*(a-b).abs()/(a+b).replace(0,np.nan))
    up=smooth(c.diff().clip(lower=0))
    down=smooth(-c.diff().clip(upper=0))
    d['_rsi']=(100*up/(up+down).replace(0,np.nan)).fillna(50)
    d['_atr']=atr
    d['_ema20']=c.ewm(span=20,adjust=False).mean()
    d['_ema50']=c.ewm(span=50,adjust=False).mean()
    d['_low20']=l.shift().rolling(20).min()
    d['_high20']=h.shift().rolling(20).max()
    v=d.get('volume',pd.Series(np.nan,index=d.index))
    d['_volume_ratio']=v/v.shift().rolling(20).mean().replace(0,np.nan)
    return d


def metrics(df):
    if df is None or len(df)<60:
        return None
    d=prepare(df)
    v=d.iloc[-1]
    return dict(close=float(v['close']),ema20=float(v['_ema20']),ema50=float(v['_ema50']),
                rsi14=float(v['_rsi']),atr14=float(v['_atr']),support20=float(v['_low20']),
                resistance20=float(v['_high20']),bars=len(d),
                adx14=float(v['_adx']) if pd.notna(v['_adx']) else None)


# Settings are research defaults. Costs are round-trip scenarios, not broker quotes.
PROFILES={
    'gold': dict(chase=.55,stretch=1.35,volume=1.25,adx=25),
    'btc': dict(chase=.65,stretch=1.5,volume=1.4,adx=27),
    'nasdaq': dict(chase=.50,stretch=1.25,volume=1.3,adx=26),
    'default':dict(chase=.60,stretch=1.4,volume=1.3,adx=25)
}


def profile(name):
    if name in ('Gold - Cash','XAUUSD','XAUUSDT','GC=F'):
        return 'gold'
    if name.startswith(('Bitcoin','BTC')):
        return 'btc'
    if name in ('US NDAQ 100 - Cash','NAS100','NDX','NQ=F','QQQ','QQQUSDT'):
        return 'nasdaq'
    return 'default'


# News rules are conservative policy defaults in minutes, not trading guarantees.
# A normal Fed press conference starts 30 minutes after the decision. Align its
# block with the main decision and merge same-time duplicate releases.
NEWS_KINDS={
    'nfp':('美国非农就业 NFP',60,60),
    'fomc':('FOMC 利率决议',120,120),
    'presser':('FOMC 发布会',150,90),
    'minutes':('FOMC 会议纪要',60,60),
    'cpi':('美国 CPI',60,60),
    'pce':('美国 PCE',60,60),
    'other':('',30,30),
}
NEWS_AHEAD_HOURS=30
NEWS_ZONE='Pacific/Auckland'
# Official 2027 planning dates in New York. Only a supplement to the weekly feed.
# https://www.bls.gov/schedule/news_release/empsit.htm
# https://www.federalreserve.gov/newsevents/pressreleases/monetary20250905a.htm
PLANNING_DATES={
    'nfp':('08:30','01-08 02-05 03-05 04-02 05-07 06-04 07-02 08-06 09-03 10-08 11-05 12-03'),
    'fomc':('14:00','01-27 03-17 04-28 06-09 07-28 09-15 10-27 12-08')
}


def news_kind(country,title):
    if country!='USD':
        return 'other'
    t=''.join(ch for ch in str(title).lower() if ch.isalnum())
    if ('fomc' in t or '美联储' in t) and ('minutes' in t or '纪要' in t):
        return 'minutes'
    if 'adp' not in t and any(x in t for x in ('nonfarm','nfp','employmentsituation','非农')):
        return 'nfp'
    if ('fomc' in t or '美联储' in t or 'fed' in t) and any(x in t for x in ('pressconference','发布会','记者会')):
        return 'presser'
    if (t=='fomc' or any(x in t for x in ('federalfundsrate','fedinterestratedecision',
            'fedratedecision','fomcstatement','fomcrate','fomcdecision','fomcmonetarypolicy',
            'fomceconomicprojections','美联储利率决议','fomc利率决议'))):
        return 'fomc'
    if 'cpi' in t or 'consumerpriceindex' in t:
        return 'cpi'
    if 'pce' in t or 'personalconsumptionexpenditures' in t:
        return 'pce'
    return 'other'


def event_book(rows,start,end,source):
    events=set()
    begin,finish=pd.Timestamp(start),pd.Timestamp(end)
    if any(pd.isna(x) or x.tzinfo is None for x in (begin,finish)) or begin>=finish:
        raise ValueError('经济日历范围或时区异常')
    for row in rows:
        title=' '.join(str(row['title']).split())[:100]
        country=str(row['country']).strip().upper()
        if not title or len(country)!=3:
            raise ValueError('经济事件格式异常')
        if (str(row.get('impact','High')).strip().lower() not in ('high','重大','高')
                and news_kind(country,title) not in ('fomc','presser','minutes','nfp')):
            continue
        stamp=pd.Timestamp(row['date'])
        if pd.isna(stamp) or stamp.tzinfo is None:
            raise ValueError('事件须有明确时区')
        if begin<=stamp<finish:
            events.add((iso(stamp),country,title))
    return dict(ok=True,events=[list(x) for x in sorted(events)],start=iso(begin),end=iso(finish),source=source)


def local_book(path):
    try:
        obj=json.loads(Path(path).read_text(encoding='utf-8-sig'))
        if not isinstance(obj['events'],list):
            raise ValueError()
        return event_book(obj['events'],obj['start'],obj['end'],'local')
    except (ValueError,TypeError,KeyError,OSError,AttributeError,OverflowError):
        return dict(ok=False,events=[],source='local')


def get_calendar(state,now):
    if os.getenv('VC_EVENTS_FILE'):
        book=local_book(os.environ['VC_EVENTS_FILE'])
        if book['ok'] and not utc(book['start'])<=now<utc(book['end']):
            book['ok']=False
        return book
    cache=state.get('event_cache',{})
    if cache.get('ok') and 0<=(now-utc(cache['fetched'])).total_seconds()<3600 and now<utc(cache['end']):
        return copy.deepcopy(cache)
    east=now.tz_convert('America/New_York')
    sun=east.date()-timedelta(days=(east.weekday()+1)%7)
    start=pd.Timestamp(sun,tz='America/New_York')
    end=pd.Timestamp(sun+timedelta(days=7),tz='America/New_York')
    try:
        r=S.get('https://nfs.faireconomy.media/ff_calendar_thisweek.json',timeout=6)
        r.raise_for_status()
        rows=r.json()
        if not isinstance(rows,list) or not rows or not any(start<=utc(x['date'])<end for x in rows):
            raise ValueError('missing current calendar')
        book=event_book(rows,start,end,'Forex Factory')
        book['fetched']=iso(now)
        state['event_cache']=copy.deepcopy(book)
        return book
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,requests.RequestException):
        return dict(ok=False,events=copy.deepcopy(cache.get('events',[])),source='unavailable')


def planned_calendar(book,now):
    """Use the current feed in preference to tentative dates. Never clear an outage."""
    book=copy.deepcopy(book)
    if book.get('source') not in ('Forex Factory','unavailable'):
        return book
    rows=book.setdefault('events',[])
    for kind,(hour,days) in PLANNING_DATES.items():
        for day in days.split():
            dt=pd.Timestamp('2027-'+day+' '+hour,tz='America/New_York')
            if abs(now-dt)>pd.Timedelta(days=3):
                continue
            if any(news_kind(cc,title)==kind and abs(utc(t)-dt)<pd.Timedelta(days=5) for t,cc,title in rows):
                continue
            rows.append([iso(dt),'USD',NEWS_KINDS[kind][0]+'（预定，待核实）'])
    book['events']=sorted(rows)
    return book


def market_codes(name):
    codes={'USD'}
    if name.startswith('Germany'): codes.add('EUR')
    if name.startswith('Hong Kong'): codes.update(['CNY','HKD'])
    if name=='NZD/USD': codes.add('NZD')
    return codes


def windows(book):
    # Collapse publications sharing a time/currency. Never shorten an overlapping pause.
    groups={}
    for stamp,cc,title in book.get('events',[]):
        kind=news_kind(cc,title)
        caption,pre,post=NEWS_KINDS[kind]
        key=(stamp,cc)
        dt=utc(stamp)
        label=caption or title
        if caption and '待核实' in title:
            label+='（预定）'
        start,stop=dt-pd.Timedelta(minutes=pre),dt+pd.Timedelta(minutes=post)
        info=groups.setdefault(key,dict(time=dt,cc=cc,start=start,stop=stop,names=[]))
        info['start']=min(info['start'],start)
        info['stop']=max(info['stop'],stop)
        if label not in info['names']:
            info['names'].append(label)
    result=sorted(groups.values(),key=lambda r:r['time'])
    # A decision and its press conference are one risk window and one advance notice.
    collapsed=[]
    for item in result:
        if item['cc']=='USD' and item['names']==[NEWS_KINDS['presser'][0]]:
            prior=next((r for r in reversed(collapsed) if r['cc']=='USD' and
                        any(n.startswith(NEWS_KINDS['fomc'][0]) for n in r['names'])
                        and item['time']-r['time']<=pd.Timedelta(minutes=90)),None)
            if prior is not None:
                prior['names'].append('发布会 '+nz(item['time'])+' NZ')
                prior['start']=min(prior['start'],item['start'])
                prior['stop']=max(prior['stop'],item['stop'])
                continue
        collapsed.append(item)
    for item in collapsed:
        item['title']=' / '.join(item['names'])
    return collapsed


def block_event(name,now,book):
    if book.get('skip_history'):
        return ''
    if not book.get('ok'):
        return '重大事件日历未核实，暂停新计划'
    # Near weekly boundaries the available feed may omit a pre/post window.
    margin=pd.Timedelta(minutes=150)
    if now-margin<utc(book['start']) or now+margin>=utc(book['end']):
        return '事件日历未覆盖完整保护窗口，暂停新计划'
    codes=market_codes(name)
    active=[x for x in windows(book) if x['cc'] in codes and x['start']<=now<=x['stop']]
    if not active:
        return ''
    until=max(x['stop'] for x in active)
    return ' / '.join(dict.fromkeys(x['cc']+' '+x['title'] for x in active))+' ｜ 暂停新增至 '+nz(until)+' NZ（含）'


def news_alerts(book,state,now):
    """One early notice per currency/release instant, then each event-day report through the inclusive window."""
    now=utc(now)
    day=now.tz_convert(NEWS_ZONE).date()
    seen=state.get('news_seen',{})
    seen={k:t for k,t in seen.items() if utc(t)>now-pd.Timedelta(days=8)}
    rows=[]
    for x in windows(book):
        if now>x['stop']:
            continue
        when,cc=x['time'],x['cc']
        if cc not in ('USD','EUR','HKD','CNY'):
            continue
        key=cc+'|'+iso(when)
        same_day=when.tz_convert(NEWS_ZONE).date()==day
        active=x['start']<=now<=x['stop']
        prior=now<when<=now+pd.Timedelta(hours=NEWS_AHEAD_HOURS)
        if active:
            stage='暂停新入场'
        elif same_day:
            stage='今日预警'
        elif prior and key not in seen:
            stage='提前预警' if when-now>=pd.Timedelta(hours=24) else '补发预警'
        else:
            continue
        seen[key]=iso(when)
        scope={'USD':'全部8个品种','EUR':'德指','HKD':'恒生','CNY':'恒生'}[cc]
        prefix='⚠️' if not active else '⛔'
        text='\n'.join([f'{prefix} {stage}',f"【事件】{cc} {x['title']}",
                        f'【公布时间】{nz(when)} NZ',f'【影响范围】{scope}',
                        f"【暂停新增】{nz(x['start'])} NZ",f"【暂停至】{nz(x['stop'])} NZ（含）"])
        if not book.get('ok'):
            text+='\n⚠️ 日历未核实'
        rows.append(dict(id=key,title=x['title'],stage=stage,scope=scope,text=text,
                         event_utc=iso(when),pause_utc=iso(x['start']),until_utc=iso(x['stop'])))
    state['news_seen']=seen
    return rows


def boll_events(name,bars,now=None):
    now=utc(now)
    candidates=[]; alerts=[]
    seconds={**TF,'4h':14400}
    for t,d in bars.items():
        d=d.iloc[-160:]
        if len(d)<28:continue
        end=d.index[-1].to_pydatetime()+timedelta(seconds=seconds[t])
        # Only report recent closed bars, not historical weekend repeats.
        if not 0 <= (now-end).total_seconds() < seconds[t]:continue
        c=d.close; mid=c.rolling(26).mean(); sd=c.rolling(26).std(ddof=0)
        tr=pd.concat([d.high-d.low,(d.high-c.shift()).abs(),(d.low-c.shift()).abs()],axis=1).max(axis=1)
        atr=float(tr.ewm(alpha=1/14,adjust=False,min_periods=14).mean().iloc[-1])
        if not np.isfinite(atr) or atr<=0:continue
        delta=c.diff(); g=delta.clip(lower=0).ewm(alpha=1/14,adjust=False,min_periods=14).mean(); loss=(-delta.clip(upper=0)).ewm(alpha=1/14,adjust=False,min_periods=14).mean()
        rsi=(100-100/(1+g/loss.replace(0,np.nan))).mask((loss==0)&(g>0),100).mask((g==0)&(loss>0),0)
        v=d.get('volume',pd.Series(np.nan,index=d.index)); ratio=v/v.shift().rolling(20,min_periods=20).mean().replace(0,np.nan)
        if not volume_allowed(name,d):ratio=ratio*np.nan
        for sign in (1,-1):
            band=mid-sign*2*sd; outside=d.high<band if sign==1 else d.low>band
            direction='Buy' if sign==1 else 'Sell'; entry=float(c.iloc[-1]); stamp=iso(end)
            if bool(outside.iloc[-1]) and not bool(outside.iloc[-2]):
                alerts.append(dict(
                    name=name, timeframe=t, direction=direction, reference_price=entry,
                    reference_candle_close_utc=stamp, trigger_low=float(d.low.iloc[-1]),
                    trigger_high=float(d.high.iloc[-1]), score=5, reason='第一根整根出轨；等待下一根收盘反转'))
            if not bool(outside.iloc[-2]) or bool(outside.iloc[-3]):continue
            # Do not bridge missing/inactive sessions as if adjacent intraday bars.
            if not adjacent(name,t,d.index[-2],d.index[-1],d): continue
            o=float(d.open.iloc[-1]); h=float(d.high.iloc[-1]); l=float(d.low.iloc[-1]); body=abs(entry-o)
            wick=min(o,entry)-l if sign==1 else h-max(o,entry)
            spike=bool(ratio.iloc[-1]>=2 or ratio.iloc[-2]>=2)
            back=sign*(entry-float(band.iloc[-1]))>=0
            reversal=sign*(entry-o)>0 and (wick>=max(body,.1*atr) or spike or back or sign*(entry-float(c.iloc[-2]))>0)
            # The first extreme is the same invalidation boundary used by the tracker.
            adverse=float(d.low.iloc[-2])-l if sign==1 else h-float(d.high.iloc[-2])
            if not reversal or adverse>0:continue
            extreme=bool((rsi.iloc[-2:]<30).any() if sign==1 else (rsi.iloc[-2:]>70).any())
            points={'outside':5,'reversal':3,'volume':int(spike),'rsi':int(extreme)}
            score=sum(points.values())
            stop=float(d.low.iloc[-2:].min()-.3*atr if sign==1 else d.high.iloc[-2:].max()+.3*atr)
            risk=sign*(entry-stop); tp1=float(mid.iloc[-1]); tp2=float((mid+sign*2*sd).iloc[-1]);
            if risk<=0 or min(entry,stop,tp1,tp2)<=0:continue
            rr1=sign*(tp1-entry)/risk; rr2=sign*(tp2-entry)/risk
            chase=abs(entry-float(c.iloc[-2]))/atr
            obstacle=float(d.high.iloc[-21:-2].max() if sign==1 else d.low.iloc[-21:-2].min())
            blocked=0<sign*(obstacle-entry)<2*risk
            ready=rr1>=2 and rr2>=rr1 and chase<=1 and risk<=4*atr and not blocked
            candidates.append(dict(
                mode='BOLL Reversal', score_parts=points,
                trigger_utc=iso(d.index[-2]+pd.Timedelta(seconds=seconds[t])),
                boll_chase_anchor=float(c.iloc[-2]), boll_chase_distance=atr, timeframe=t,
                direction=direction, score=float(score),
                reason=f'整根出轨5＋第二根反转3＋放量{int(spike)}＋RSI极端{int(extreme)}',
                confirmation='第二根已收盘；核对CMC及成本', reference_candle_close_utc=stamp,
                reference_price=entry, proxy_only=True, setup_ready=bool(ready),
                risk_note=f'距离首根收盘 {chase:.2f} ATR；近端阻力/支撑挡住2R={blocked}；中轨2R达标={rr1>=2}；轨道为当前快照，会移动',
                reference_entry=entry, reference_stop=stop, reference_tp1=tp1, reference_tp2=tp2,
                rr_tp1=float(rr1), rr_tp2=float(rr2), stop_pct=100*risk/entry))
    return candidates,alerts

def structural_targets(fresh,t,sign,entry,atr):
    """Confirmed pivots only; score prominence, repeated tests and higher timeframe."""
    order=['15m','1h','4h','1d']; base=order.index(t)
    pivots=[]
    for ft,frame in fresh.items():
        rank=order.index(ft)-base
        if rank not in ((0,1,2) if t=='15m' else (0,1)):continue
        frame=frame.iloc[-120:]; local=metrics(frame)['atr14']
        if not np.isfinite(local) or local<=0:continue
        s=sign*(frame.high if sign==1 else frame.low).to_numpy()
        win=np.lib.stride_tricks.sliding_window_view(s,7)
        for i in np.flatnonzero((win[:,3]>sign*entry)&(win[:,3]>=win.max(axis=1))):
            v=s[i+3]
            prom=min(v-win[i,:3].min(),v-win[i,4:].min())/local
            pivots.append((float(v-sign*entry),rank,float(prom),int(i)+3,ft))
    groups=[]
    for item in sorted(pivots):
        if not groups or item[0]-groups[-1][0][0]>.35*atr:groups.append([item])
        else:groups[-1].append(item)
    major=[]; minor=[]
    for group in groups:
        tests=[]
        for item in group:
            if not any(item[4]==q[4] and abs(item[3]-q[3])<6 for q in tests):tests.append(item)
        # For 15m entries, distinguish short-term pivots from major higher-timeframe structure.
        if t=='15m':
            strong=any((q[1]>=1 and q[2]>=1.0) or (q[1]==2 and q[2]>=.5) or (q[1]==0 and q[2]>=2.0) for q in group) or any(q[1]>=1 and sum(x[4]==q[4] for x in tests)>=2 for q in tests)
        else:
            strong=any(q[2]>=1.0 or (q[1]==1 and q[2]>=.5) for q in group) or any(sum(x[4]==q[4] for x in tests)>=2 for q in tests)
        (major if strong else minor).append(entry+sign*group[0][0])
    return major,minor


def evaluate(name,bars, double_alerts=None,now=None,only=None):
    now=utc(now)
    if double_alerts is None: double_alerts=[]
    candidates=[]
    seconds={**TF,'4h':14400}
    fresh={t:d for t,d in bars.items() if len(d)>=60 and fresh_bar(d,t,now)}
    m={t:metrics(d) for t,d in fresh.items()}
    # Volume is not reliable on cash indices or indicative FX.
    def add(mode,t,sign,points,stop,reason,ready,anchor,anchor_time=None):
        score=sum(points.values())
        # Rescore all structurally eligible patterns under the V6.1 rules.
        a=m[t]; entry=a['close']; atr=a['atr14']; risk=sign*(entry-stop)
        if not np.isfinite(risk) or risk<=0 or entry<=0:return
        # Prefer actual known resistance/support before theoretical R targets.
        offset=sign*(entry-anchor)/atr
        chase=max(0.,offset)
        limit={'Trend':.75,'Range Breakout':.75,DOUBLE_REVERSAL:1.0}.get(mode,1.)
        structure_ready=bool(ready)
        # A favorable price is not a chase, but must still pass structure confirmation.
        # Actual historical swing levels, never manufacture fixed-R targets.
        distinct,minor=structural_targets(fresh,t,sign,entry,atr)
        target=distinct[0] if distinct else None
        target2=distinct[1] if len(distinct)>1 else None
        near_minor=next((v for v in minor if target is None or sign*(v-target)<0),None)
        rr1=sign*(target-entry)/risk if target is not None else 0.
        rr2=sign*(target2-entry)/risk if target2 is not None else 0.
        blocked=bool(target is not None and rr1<2)
        counter=False
        ready=bool(ready and chase<=limit and risk<=4*atr and rr1>=2 and not counter and stop>0)
        if stop<=0:return
        candidates.append(dict(
            mode=mode, score_parts=points, timeframe=t, direction='Buy' if sign==1 else 'Sell',
            score=float(score), reason=reason, confirmation='核对CMC报价、点差、交易时段及事件；结构目标须验证',
            reference_candle_close_utc=iso(fresh[t].index[-1].to_pydatetime()+timedelta(seconds=seconds[t])),
            reference_price=entry, proxy_only=True, setup_ready=ready, trigger_price=float(anchor),
            trigger_utc=anchor_time, atr=float(atr), distance_atr=float(offset),
            distance_limit=limit, structure_ready=structure_ready, countertrend=counter,
            risk_atr=float(risk/atr),
            risk_note=f'距离参考触发点 {chase:.2f} ATR；近端阻力/支撑挡住2R={blocked}；'+('逆向反弹或回调尚未结束；' if counter else '')+('真实技术目标未核实' if target is None else '历史结构目标'),
            reference_entry=entry, reference_stop=float(stop), minor_obstacle=near_minor,
            intermediate_levels=[v for v in minor if target is None or sign*(v-target)<0],
            reference_tp1=target, reference_tp2=target2, rr_tp1=float(rr1), rr_tp2=float(rr2),
            stop_pct=100*risk/entry))
    for t,d in fresh.items():
        if t not in ('1h','4h') or (only is not None and t not in only):continue
        d=d.iloc[-160:]
        a=m[t]; atr=a['atr14']; entry=a['close']
        if not np.isfinite(atr) or atr<=0:continue
        c=d.close
        v=d.get('volume',pd.Series(np.nan,index=d.index)); ratio=v/v.shift().rolling(20,min_periods=20).mean().replace(0,np.nan) if volume_allowed(name,d) else v*np.nan
        for sign in (1,-1):
            aligned=lambda x: sign*(x['ema20']-x['ema50'])>0 and sign*(x['close']-x['ema20'])>0
            other=m.get('1h' if t=='15m' else '4h' if t=='1h' else '1d')
            momentum=a['rsi14'] is not None and (52<=a['rsi14']<=72 if sign==1 else 28<=a['rsi14']<=48)
            # Trend pullback: recent closed-bar EMA20 test, then reclaim/break of prior bar.
            # Anchor is a structural level, not reset to the current price.
            ema=d['_ema20'] if '_ema20' in d else c.ewm(span=20,adjust=False).mean()
            edge=d.low if sign==1 else d.high
            trigger=d.high if sign==1 else d.low
            touched=[i for i in range(len(d)-5,len(d)-1) if sign*(float(edge.iloc[i])-float(ema.iloc[i]))<=.35*atr and sign*(float(c.iloc[i])-float(ema.iloc[i]))>=-1.0*atr]
            j=touched[-1] if touched else None
            anchor=float(trigger.iloc[-2])
            stamp=iso(d.index[-2].to_pydatetime()+timedelta(seconds=seconds[t]))
            # A closed EMA reclaim with directional follow-through is a distinct pullback entry.
            pullback=bool(j is not None and sign*(entry-float(ema.iloc[-1]))>0 and sign*(entry-float(c.iloc[-2]))>0 and sign*(entry-float(d.open.iloc[-1]))>0)
            if pullback and sign*(entry-anchor)<=0:
                anchor=float(max(ema.iloc[-1],c.iloc[-2]) if sign==1 else min(ema.iloc[-1],c.iloc[-2]))
            confirmed=bool(j is not None and sign*(entry-anchor)>0 and sign*(entry-float(d.open.iloc[-1]))>0)
            if j is not None:
                extreme=float(d.low.iloc[j:].min() if sign==1 else d.high.iloc[j:].max())
            else:
                extreme=float(d.low.iloc[-6:].min() if sign==1 else d.high.iloc[-6:].max())
            if confirmed and j is not None:
                adverse=sign*edge
                piv=[k for k in range(max(j,2),len(d)-2) if adverse.iloc[k]<=adverse.iloc[k-2:k+3].min() and adverse.iloc[k]<=adverse.iloc[k+1:].min()]
                if piv:extreme=float(edge.iloc[piv[-1]])
            stop=extreme-sign*.3*atr
            points={'alignment':4*int(aligned(a)), 'higher':2*int(bool(other and aligned(other))), 'pullback':2*int(confirmed), 'momentum':2*int(momentum)}
            if aligned(a) and confirmed:add('Trend',t,sign,points,stop,'趋势回调确认、方向及动量评分',confirmed,anchor,stamp)
            # Freeze the range before the breakout. Require a second close outside.
            # The rolling 20-bar high/low must not move with the confirmation bar.
            for lag in (1,):
                k=len(d)-1-lag
                if not adjacent(name,t,d.index[k-1],d.index[k],d):
                    continue
                if lag and not adjacent(name,t,d.index[k],d.index[-1],d):
                    continue
                top=float(d.high.iloc[k-20:k].max())
                bottom=float(d.low.iloc[k-20:k].min())
                limit_price=top if sign==1 else bottom
                if sign*(float(c.iloc[k])-limit_price)<=0:
                    continue
                if sign*(entry-limit_price)<=0:
                    continue
                base=metrics(d.iloc[:k+1]) if lag else a
                if not base or base['atr14']<=0:
                    continue
                original_atr=base['atr14']
                rsi=base['rsi14']
                impulse=rsi is not None and (52<=rsi<=72 if sign==1 else 28<=rsi<=48)
                parts={'breakout':4,'compression':2*int(top-bottom<=5*original_atr),
                       'volume':2*int(ratio.iloc[k]>=2),'momentum':2*int(impulse)}
                # Confirmation requires a test of the broken level, not a second spike.
                test=float(d.low.iloc[-1] if sign==1 else d.high.iloc[-1])
                if not -.35 <= sign*(test-limit_price)/original_atr <= .35:
                    continue
                add('Range Breakout',t,sign,parts,limit_price-sign*original_atr,
                    '突破后第二根收稳' if lag else '等待下一根收盘守住突破位',
                    bool(lag),limit_price,iso(d.index[k]+timedelta(seconds=seconds[t])))
                break
            # First pivot: two closed bars on each side. Second: early warning,
            # then two closed bars without a new extreme. No future data.
            z=d.iloc[-60:]; x=(z.low if sign==1 else -z.high).to_numpy(); n=len(x)
            q=ratio.iloc[-60:]; raw=v.iloc[-60:]
            piv=[i for i in range(2,n-2) if x[i]<=min(x[i-2:i]) and x[i]<=min(x[i+1:i+3])]
            delta=c.diff(); g=delta.clip(lower=0).ewm(alpha=1/14,adjust=False).mean(); loss=(-delta.clip(upper=0)).ewm(alpha=1/14,adjust=False).mean()
            r=(100-100/(1+g/loss.replace(0,np.nan))).mask((loss==0)&(g>0),100).iloc[-60:]
            def stamp(k): return iso(z.index[k].to_pydatetime()+timedelta(seconds=seconds[t]))
            found=False
            for j in range(n-1,max(1,n-9),-1):
                if x[j]>min(x[j-2:j]) or (j<n-1 and min(x[j+1:])<x[j]):continue
                for i in reversed([k for k in piv if 8<=j-k<=40]):
                    if abs(x[i]-x[j])>abs(x[i])*.005 or x[j]<x[i]-.5*atr:continue
                    neck=float(z.high.iloc[i+1:j].max() if sign==1 else z.low.iloc[i+1:j].min())
                    if sign*neck-max(x[i],x[j])<2*atr:continue
                    # Real approach into BOTH pivots; no flat retests or weekend bridges.
                    if i<4 or j<4:continue
                    if any(not adjacent(name,t,z.index[k-1],z.index[k],d) for k in range(i-3,n)):continue
                    approach=lambda k: max(sign*float(v) for v in z.close.iloc[k-4:k])-x[k]
                    if min(approach(i),approach(j))<1.5*atr:continue
                    if sign*(float(z.close.iloc[i+2])-x[i]*sign)<.5*atr:continue
                    first=q.iloc[max(0,i-2):i+3]; second=q.iloc[max(0,j-2):min(n,j+3)]
                    if not bool((first>=2).any()):continue
                    first_peak=float(raw.iloc[max(0,i-2):i+3].max())
                    second_peak=float(raw.iloc[max(0,j-2):j+1].max())
                    shrink=bool(second_peak<first_peak)
                    recovery=sign*entry-x[j]>=.75*atr
                    reversal=bool((second>=2).any()) and recovery and sign*(entry-float(z.open.iloc[j]))>0
                    confirmed=n-1-j>=2 and recovery and (shrink or reversal) and sign*(float(z.close.iloc[j+2])-sign*x[j])>=.5*atr
                    crossed=confirmed and sign*(entry-neck)>0
                    break_indices=[k for k in range(j+2,n) if sign*(float(z.close.iloc[k])-neck)>0 and sign*(float(z.close.iloc[k-1])-neck)<=0]
                    break_spike=any(q.iloc[k]>=2 for k in break_indices)
                    div=bool(sign*(r.iloc[j]-r.iloc[i])>0 and x[j]<=x[i]); hourly=m.get('1h'); turn=bool(hourly and sign*(hourly['close']-hourly['ema20'])>0)
                    points={'structure':8 if confirmed else 4,'neckline':int(crossed),'divergence':.5*int(div),'hourly':.5*int(turn)}
                    score=sum(points.values()) if confirmed else 4
                    detail=dict(
                        name=name, timeframe=t, direction='Buy' if sign==1 else 'Sell',
                        first_price=float(sign*x[i]), second_price=float(sign*x[j]),
                        first_utc=stamp(i), second_utc=stamp(j),
                        difference_pct=float(100*abs(x[i]-x[j])/abs(x[i])), neckline=neck,
                        first_volume_ratio=float(first.max()),
                        second_volume_ratio=float(second.max()) if pd.notna(second.max()) else None,
                        first_volume_utc=iso(first.idxmax().to_pydatetime()+timedelta(seconds=seconds[t])),
                        breakout_volume_confirmed=bool(break_spike), second_shrinking=shrink,
                        score=score,
                        stage='颈线已突破' if crossed else '结构确认' if confirmed else '疑似第二顶底')
                    double_alerts.append(detail)
                    if confirmed:
                        before=len(candidates)
                        add(DOUBLE_REVERSAL,t,sign,points,sign*(min(x[i],x[j])-.3*atr),f"第一顶底放量{first.max():.2f}倍；颈线 {neck:.2f}；突破放量={break_spike}",crossed,neck,stamp(i+1+int(np.argmax(z.high.iloc[i+1:j].to_numpy()) if sign==1 else np.argmin(z.low.iloc[i+1:j].to_numpy()))))
                        if len(candidates)>before:candidates[-1].update(double_pattern=detail)
                    found=True;break
                if found:break
    boll,alerts=boll_events(name,{t:d for t,d in bars.items() if t in ('1h','4h') and (only is None or t in only)},now)
    candidates.extend(boll)
    candidates.sort(key=lambda w:(w['score'],w['setup_ready'],-w['stop_pct']),reverse=True)
    for w in candidates:
        w['pattern_points']=w.pop('score_parts')
        w['room_at_close']=w['rr_tp1']>=2 and '挡住2R=True' not in w.get('risk_note','')
        w['pattern_ok']=w.get('structure_ready',True)
    return candidates,None if candidates else '无候选形态或数据不足/过期',alerts

def resolve_conflicts(watches, details=()):
    """Retain weaker opposing setups for risk checks only."""
    out=[]
    groups={}
    for w in watches:
        if highest_stage(w)>=CONFLICT_FLOOR:
            groups.setdefault((w.get('name'),w.get('proxy_source'),w['timeframe']),[]).append(w)
    for (name,source,tf), group in groups.items():
        if len({w['direction'] for w in group}) < 2:
            continue
        sides={}
        for w in group:
            w.update(conflict=True,setup_ready=False)
            sides.setdefault(w['direction'],[]).append({k:w.get(k) for k in (
                'mode','score','reference_entry','reference_stop','reference_tp1','reference_tp2')})
        out.append(dict(name=name,proxy_source=source,timeframe=tf,sides=sides,
                        preferred=None,reason='同周期多空冲突，暂不确认'))
    return out


def quote_ok(q, now, since=None):
    if not q or q.get('delayed') or not q.get('utc'):
        return False
    try:
        if float(q.get('age_seconds',0)) > 300:
            return False
        price=float(q['price'])
        stamp=utc(q['utc'])
        return (math.isfinite(price) and price>0 and -5<=(utc(now)-stamp).total_seconds()<=300
                and (since is None or stamp>=utc(since)))
    except (KeyError,TypeError,ValueError,OverflowError):
        return False


def side(m):
    if not m:
        return None
    if m['close']>m['ema20']>m['ema50']:
        return 'Buy'
    if m['close']<m['ema20']<m['ema50']:
        return 'Sell'
    return 'Flat'


def trend_context(bars,now,prior=None):
    """4h is the anchor. Require a second higher timeframe for a confirmed bias."""
    prior=prior or {}
    info={t:metrics(d) for t,d in bars.items() if fresh_bar(d,t,now)}
    trend={t:side(info.get(t)) for t in SECONDS}
    four=trend['4h']
    day=trend['1d']
    hour=trend['1h']
    short=trend['15m']
    directions=('Buy','Sell')
    current=None
    if four in directions and (day==four or (day not in directions and hour==four)):
        current=four
    last=prior.get('anchor')
    last_time=prior.get('anchor_utc')
    if last_time and not 0<=(now-utc(last_time)).total_seconds()<=4*86400:
        last=None
    flip=False
    if last and current and current!=last and hour==current and len(bars['1h'])>=61:
        h=bars['1h']
        # Both closes must hold beyond the same earlier 20-hour boundary.
        flip=bool(h.close.iloc[-2:].min()>h.high.iloc[-22:-2].max() if current=='Buy'
                  else h.close.iloc[-2:].max()<h.low.iloc[-22:-2].min())
    if last and current and current!=last and not flip:
        current=None
        status='原趋势减弱，反转待确认'
    elif flip:
        status='反转已确认（规则）'
    elif current and hour in directions and hour!=current:
        status='1h逆向，主趋势减弱'
    elif current and short in directions and short!=current:
        status='短线反弹，未确认反转' if current=='Sell' else '短线回调，未确认反转'
    elif current:
        status='方向一致' if hour==current and short==current else '未确认反转'
    elif four in directions and day in directions and day!=four:
        status='4h与日线分歧'
    elif sum(x in directions for x in trend.values())<2:
        status='方向证据不足'
    else:
        status='周期分歧或震荡'
    return dict(direction=current,frames=trend,status=status,reversal=flip,
                anchor=current or last,anchor_utc=iso(now) if current else last_time)


# Simulation inputs in basis points. Each pair is (round-trip floor, per-side slip).
# These are stress assumptions, not measured brokerage costs or exchange fees.
COST_MODELS={
    'US NDAQ 100 - Cash': (5.,.5), 'Gold - Cash': (5.,.5),
    'Silver - Cash': (7.,1.), 'Crude Oil West Texas - Cash': (7.,1.),
    'Bitcoin (USD)': (5.,1.), 'Ethereum (USD)': (6.,1.5),
    'Germany 40 - Cash': (5.,.5), 'Hong Kong 50 - Cash': (7.,1.),
}


def cost_model(name,floor=None,slip=None):
    basis,leg=COST_MODELS.get(name,(5.,1.))
    basis=float(basis if floor is None else floor)
    leg=float(leg if slip is None else slip)
    if not all(math.isfinite(x) and x>=0 for x in (basis,leg)):
        raise ValueError('成本及滑点必须为非负有限数')
    return dict(fee_floor_bps=basis,slip_bps=leg)


def round_trip(px,spread,floor,slip):
    # Spread is already a full bid-to-ask crossing. Do not subtract it twice.
    return max(px*floor/10000,spread)+2*px*slip/10000


def entry_spread(q):
    """None is invalid. A missing book is allowed only on non-CFD feeds."""
    try:
        spread=float(q.get('cmc_spread') or 0)
        if not math.isfinite(spread) or spread<0:
            return None
        if q.get('bid') is not None or q.get('ask') is not None:
            bid,ask=float(q['bid']),float(q['ask'])
            if not 0<bid<=ask or not math.isfinite(ask):
                return None
            spread=max(spread,ask-bid)
        return spread
    except (KeyError,ValueError,TypeError,OverflowError):
        return None


def coherent_bars(bars,src,now,strict=False):
    for tf in SECONDS:
        d=bars.get(tf)
        if d is None or len(d)<60 or not fresh_bar(d,tf,now):
            return False
        if d.attrs.get('proxy_source',None if strict else src)!=src:
            return False
    return True


def checked_cfd(name,src,bars,q,now):
    ticker=(OANDA_COMMODITIES|OANDA_INDEX).get(name)
    if not ticker or src!='OANDA '+ticker+' cfd proxy' or not coherent_bars(bars,src,now,True):
        return False
    if (not quote_ok(q,now,bars['15m'].index[-1]+pd.Timedelta(minutes=15))
            or q.get('source')!=src or q.get('tradeable') is not True or entry_spread(q) is None):
        return False
    return bool(q.get('bid') is not None and q.get('ask') is not None
                and float(q['bid'])<=float(q['price'])<=float(q['ask']))


def score_strategy(w,d,align,near,confirmed,volume,momentum,clear,matched):
    """Independent 0–10 rubrics. Pattern detection precedes pricing and common vetoes."""
    mode=w['mode']
    facts=w.get('pattern_points',{})
    if mode=='Trend':
        return dict(alignment=2*int(align),position=2*int(near),confirmation=2*int(confirmed),
                    volume=int(volume),momentum=int(momentum),room=int(clear),regime=int(matched))
    if mode=='Range Breakout':
        return dict(retest=2*int(bool(facts.get('breakout')) and w.get('pattern_ok',False)),
                    timing=2*int(confirmed),compression=int(bool(facts.get('compression'))),
                    expansion=int(volume),impulse=int(bool(facts.get('momentum')) and momentum),
                    alignment=int(align),room=int(clear),regime=int(matched))
    if mode==DOUBLE_REVERSAL:
        pat=w.get('double_pattern',{})
        return dict(pivots=2*int(facts.get('structure',0)>=8),
                    neckline=2*int(bool(facts.get('neckline')) and near),
                    second_test=int(bool(pat.get('second_shrinking') or pat.get('breakout_volume_confirmed'))),
                    divergence=int(bool(facts.get('divergence'))),timing=int(confirmed),
                    hourly=int(bool(facts.get('hourly'))),room=int(clear),alignment=int(align))
    if mode=='BOLL Reversal':
        c=d.close.iloc[-26:]
        sign=1 if w['direction']=='Buy' else -1
        back=sign*(c.iloc[-1]-c.mean())>=-2*c.std(ddof=0)
        return dict(outside=int(bool(facts.get('outside'))),reversal=int(bool(facts.get('reversal'))),
                    back_inside=2*int(back),exhaustion=int(bool(facts.get('rsi'))),
                    volume=int(bool(facts.get('volume'))),turn=int(momentum),timing=int(confirmed),
                    midline_room=int(clear),range_regime=int(matched))
    raise ValueError('未知策略')


def rate(w,q,bars,ctx,now,cost_bps):
    """Price each strategy independently. A high score never cancels a hard veto."""
    name=w['name']
    tf=w['timeframe']
    mode=w['mode']
    direction=w['direction']
    sign=1 if direction=='Buy' else -1
    trend=ctx['frames']
    cfg=PROFILES[profile(name)]
    w['profile']=profile(name)
    d=bars.get(tf)
    a=metrics(d)
    atr=w.get('atr',w.get('boll_chase_distance'))
    adx=a.get('adx14') if a else None
    regime='不明确' if adx is None else '震荡' if adx<20 else '趋势' if adx>=cfg['adx'] else '过渡'
    w['regime']=regime
    w['adx14']=adx
    w['entry_quote']=q
    w['setup_ready']=False
    w['score']=0
    w['score_parts']={}
    w['signal_candle_price']=w['reference_price']
    w['structure_tp1']=w['reference_tp1']
    w['structure_tp2']=w['reference_tp2']
    w['reference_entry']=None
    w['entry_issue']='资料或报价不完整'
    if not atr or not np.isfinite(atr) or atr<=0 or not quote_ok(q,now,w['reference_candle_close_utc']):
        return
    if not fresh_bar(d,tf,now) or not 0<=(now-utc(w['reference_candle_close_utc'])).total_seconds()<SECONDS[tf]:
        return
    entry=float(q['price'])
    risk=sign*(entry-w['reference_stop'])
    if risk<=0:
        w['entry_issue']='止损已被触及'
        return
    anchor=w.get('trigger_price',w.get('boll_chase_anchor'))
    offset=sign*(entry-anchor)/atr
    reversal=mode in ('BOLL Reversal',DOUBLE_REVERSAL)
    align=all(trend[t]==direction for t in ('1d','4h','1h'))
    if reversal:
        # Ranges may be flat, but no higher timeframe may be actively opposed.
        align=all(trend[t] in ('Flat',direction) for t in ('1d','4h','1h'))
    if mode=='Range Breakout':
        align=(all(trend[t] in (direction,'Flat') for t in ('1d','4h','1h'))
               and direction in (trend['4h'],trend['1h']))
    matched={'Trend':regime=='趋势','Range Breakout':regime in ('趋势','过渡'),
             DOUBLE_REVERSAL:regime in ('震荡','过渡'),'BOLL Reversal':regime=='震荡'}[mode]
    near=abs(offset)<=cfg['chase'] and (mode=='BOLL Reversal' or offset>0)
    short=bars.get('15m')
    timing=False
    extended=False
    if fresh_bar(short,'15m',now) and len(short)>=60:
        row=short.iloc[-1]
        sm=metrics(short)
        timing=bool(sm['atr14']>0 and sign*(row.close-row.open)>0
                    and sign*(row.close-short.close.iloc[-2])>0
                    and sign*(row.close-sm['ema20'])>0)
        run=short.close.iloc[-5:].diff().dropna()*sign
        extended=bool(sign*(entry-sm['ema20'])>cfg['stretch']*sm['atr14']
                      or ((run>0).all() and run.sum()>2*sm['atr14']))
    last=prepare(d).iloc[-1]
    vr=last['_volume_ratio']
    volume=bool(volume_allowed(name,d) and pd.notna(vr) and vr>=cfg['volume'])
    if mode=='Range Breakout' and len(d)>=2 and volume_allowed(name,d):
        volume=volume or bool(prepare(d)['_volume_ratio'].iloc[-2]>=cfg['volume'])
    rsi=last['_rsi']
    momentum=bool((50<=rsi<=72 if sign==1 else 28<=rsi<=50) if not reversal else
                  sign*(rsi-prepare(d)['_rsi'].iloc[-2])>0)
    space=sign*(w['structure_tp1']-entry)/risk if w['structure_tp1'] else 0.
    clear=space>=2 and entry+2*sign*risk>0
    if mode=='BOLL Reversal' and w.get('rr_tp1',0)<2:
        clear=False
    confirmed=timing and bool(w.get('pattern_ok',True))
    points=score_strategy(w,d,align,near,confirmed,volume,momentum,clear,matched)
    w.update(score_parts=points,score=sum(points.values()),reference_entry=entry,
             reference_tp1=entry+sign*risk,reference_tp2=entry+2*sign*risk,
             rr_tp1=1.,rr_tp2=2.,risk_atr=risk/atr,distance_atr=abs(offset),
             structural_rr=space,stop_pct=100*risk/entry,
             reason=MODES[mode]+'独立评分')
    issues=[]
    if not align or ctx.get('status')=='原趋势减弱，反转待确认':
        issues.append('大周期未一致')
    if not matched:
        issues.append('市场环境不匹配')
    if not confirmed:
        issues.append('等待15m确认或形态完成')
    if not near or extended:
        issues.append('远离触发位或连续急涨急跌')
    if not clear or not w.get('room_at_close',True):
        issues.append('结构空间不足2R')
    if not max(.5*atr,.0003 if name=='NZD/USD' else 0.)<=risk<=4*atr:
        issues.append('止损距离超限')
    src=w['proxy_source']
    if (not coherent_bars(bars,src,now) or q.get('source',src)!=src
            or not quote_ok(q,now,bars['15m'].index[-1]+pd.Timedelta(minutes=15))):
        issues.append('四周期行情或最新报价未核实')
    if src.startswith('OANDA '):
        w['proxy_sim']=True
        if not checked_cfd(name,src,bars,q,now):
            issues.append('OANDA 同源报价未核实，仅观察')
    elif any(tag in src.lower() for tag in (' etf ',' cfd ',' twelve ')) or src.startswith('Twelve Data '):
        issues.append('该代理仅观察')
    spread=entry_spread(q)
    if spread is None or risk<3*spread:
        issues.append('点差过大或无效')
    w.update(fee_floor_bps=cost_bps,spread_at_entry=spread)
    estimate=round_trip(entry,spread or 0.,cost_bps,w.get('slip_bps',0.))
    w['cost_bps']=10000*estimate/entry
    w['cost_r']=estimate/risk
    if w['cost_r']>.15:
        issues.append('往返成本估计高于0.15R')
    for t,frame in bars.items():
        if SECONDS[t]>=SECONDS[tf] or frame.empty:
            continue
        past=frame.iloc[frame.index.searchsorted(utc(w['reference_candle_close_utc'])):]
        if len(past):
            bad=past.low.min() if sign==1 else past.high.max()
            best=past.high.max() if sign==1 else past.low.min()
            if sign*(bad-w['reference_stop'])<=0 or sign*(best-w['reference_tp1'])>=0:
                issues.append('等待期间已越过止损或TP1')
                break
    w['entry_issue']='，'.join(issues)
    w['setup_ready']=bool(not issues and w['score']>=MIN_SCORE)


# Ten-day breakout overlay. It uses only 15-minute candles from the same feed.
# A key is the CLOSE time of the last completed candle, in UTC seconds.
TEN_DAY_TTL = 24*3600
RETEST_WIDTH = .35
TEN_EMPTY = {'status':'none'}
TEN_UNKNOWN = {'status':'unavailable'}
TEN_OFF = {'status':'disabled'}
TEN_SESSIONS = {
    'us': ('America/New_York', ((570,960),),26),
    'de': ('Europe/Berlin', ((540,1050),),34),
    'hk': ('Asia/Hong_Kong', ((570,720),(780,960)),22),
}


def ten_market(name):
    n=name.upper()
    if n.startswith(('BTC','ETH','BITCOIN')):
        return 'crypto',96,20
    if name in US_STOCKS or profile(name)=='nasdaq':
        return 'us',26,6 if profile(name)=='nasdaq' else 15
    if n.startswith(('GERMANY','DAX','DE40')):
        return 'de',34,6
    if n.startswith(('HONG KONG','HK50','HSI')):
        return 'hk',22,10
    if profile(name)=='gold' or n.startswith(('SILVER','CRUDE','WTI','XAG','SI=F','CL=F')):
        return 'metal',92,6 if profile(name)=='gold' else 12
    if n in ('NZD/USD','NZDUSD','NZDUSD=X'):
        return 'fx',96,4
    return 'continuous',96,5


def ten_hours(idx,market):
    if market in ('crypto','continuous'):
        return np.ones(len(idx),dtype=bool)
    if market in TEN_SESSIONS:
        zone,spans,_=TEN_SESSIONS[market]
        local=idx.tz_convert(zone)
        m=local.hour*60+local.minute
        keep=np.zeros(len(idx),dtype=bool)
        for first,last in spans:
            keep |= (m>=first)&(m<last)
        return keep & (local.weekday<5)
    local=idx.tz_convert('America/New_York')
    w,h=local.weekday,local.hour
    start=18 if market=='metal' else 17
    keep=~((w==5)|((w==6)&(h<start))|((w==4)&(h>=17)))
    return keep & (h!=17) if market=='metal' else keep


def ten_events(d,market,n,floor_bps):
    """V7 longer entry timestamps with original pre-break level and frozen ATR."""
    c,h,l=d.close,d.high,d.low
    prev=c.shift(4)
    hi,lo=h.rolling(4).max(),l.rolling(4).min()
    tr=pd.concat([hi-lo,(hi-prev).abs(),(lo-prev).abs()],axis=1).max(axis=1)
    atr=tr.rolling(96).mean()
    fast,slow=c.rolling(2*n).mean(),c.rolling(7*n).mean()
    upper=h.shift(1).rolling(10*n).max()
    lower=l.shift(1).rolling(10*n).min()
    rel=(atr*3.5/c).clip(lower=max(.004,floor_bps/1000))
    valid=(d.index.minute==45)&(atr>0)&(tr<=2.5*atr)&(rel<=.08)
    times=d.index.as_unit('s').asi8
    if market in ('crypto','continuous'):
        valid &= pd.Series(times,index=d.index).diff(10*n).eq(10*n*900)
    buy=valid&(fast>slow)&(slow>slow.shift(n))&(c>upper)
    sell=valid&(fast<slow)&(slow<slow.shift(n))&(c<lower)
    sign=np.where(buy,1,np.where(sell,-1,0))
    open_after=ten_hours(d.index+pd.Timedelta(minutes=15),market)
    out={}
    for i in np.flatnonzero(sign):
        j=i+1
        if j>=len(d) or times[j]-times[i]!=900 or not open_after[j]:
            continue
        if abs(c.iat[j]-c.iat[i])>rel.iat[i]*c.iat[i]*.25:
            continue
        out[j]=(int(sign[i]),float(upper.iat[i] if sign[i]>0 else lower.iat[i]),float(atr.iat[i]))
    return out


def ten_path(d,events,lookback,market):
    """One active event at a time. Never mutate a past rating after a later bar."""
    times=d.index.as_unit('s').asi8+900
    values=d[['open','high','low','close']].to_numpy(dtype=float)
    tradable=ten_hours(d.index+pd.Timedelta(minutes=15),market)
    result={}
    active=False
    for i in range(lookback+1,len(d)):
        stamp=int(times[i])
        if market in ('crypto','continuous') and stamp-times[i-lookback-1]!=(lookback+1)*900:
            active=False
            continue
        fresh=i in events
        if fresh:
            side,level,atr=events[i]
            start=stamp
            active=True
            wrong=0
            retest=None
            failed=None
        if active and stamp-start>=TEN_DAY_TTL:
            active=False
        if not active:
            if tradable[i]:
                result[stamp]=TEN_EMPTY
            continue
        o,h,l,c=values[i]
        outside=side*(c-level)>0
        if failed is None:
            if not fresh and stamp-times[i-1]!=900:
                wrong=0  # two confirmations must be consecutive, not across a closure
            if not outside:
                wrong+=1
                retest=None
                if wrong>=2:
                    failed=iso(d.index[i]+pd.Timedelta(minutes=15))
            else:
                wrong=0
                edge=l if side==1 else h
                if (not fresh and retest is None and abs(edge-level)<=RETEST_WIDTH*atr
                        and side*(c-o)>0):
                    retest=iso(d.index[i]+pd.Timedelta(minutes=15))
        if tradable[i]:
            status='failed' if failed else 'pending' if wrong else 'retest' if retest else 'break'
            result[stamp]=dict(status=status,direction='Buy' if side==1 else 'Sell',
                               level=level,atr=atr,confirmed_utc=iso(pd.Timestamp(start,unit='s',tz='UTC')),
                               retest_utc=retest,failed_utc=failed)
    return result


def ten_tape(name,frame):
    if frame is None or frame.empty:
        return {}
    market,n,bps=ten_market(name)
    idx=frame.index
    mask=ten_hours(idx,market)&(idx.minute%15==0)&(idx.second==0)&(idx.microsecond==0)
    d=frame.loc[mask]
    if len(d)<n*10+2 or not d.index.is_monotonic_increasing or d.index.has_duplicates:
        return {}
    return ten_path(d,ten_events(d,market,n,bps),n*10,market)


def ten_at(name,frame,now):
    if frame is None or frame.empty:
        return TEN_UNKNOWN
    now=utc(now)
    closed=frame.loc[frame.index<=now-pd.Timedelta(minutes=15)]
    if not fresh_bar(closed,'15m',now):
        return TEN_UNKNOWN
    return ten_tape(name,closed).get(int(now.timestamp())//900*900,TEN_UNKNOWN)


def overlay(w,event):
    """Recalculate from base points. Failed breakouts veto both sides until expiry/reset."""
    if not w.get('score_parts') or w.get('reference_entry') is None:
        return
    state=event['status']
    original=w.get('base_score',w['score'])
    original_reason=w.get('base_issue',w.get('entry_issue',''))
    align=retest=0
    if state in ('break','retest','pending'):
        if event['direction']!=w['direction']:
            align=-2
        elif state!='pending':
            align=1
            retest=int(state=='retest')
    if state!='disabled':
        w['score_parts'].update(ten_day=align,ten_retest=retest)
    else:
        w['score_parts'].pop('ten_day',None)
        w['score_parts'].pop('ten_retest',None)
    veto=state=='failed'
    reason='，'.join(x for x in (original_reason,'十日假突破，禁止新入场' if veto else '') if x)
    score=original+align+retest
    w.update(base_score=original,base_issue=original_reason,score=score,score_max=10 if state=='disabled' else 12,
             ten_day=dict(event),ten_delta=align+retest,ten_veto=veto,entry_issue=reason,
             setup_ready=bool(score>=MIN_SCORE and not reason))


def ten_text(w):
    if 'ten_day' not in w:
        return ''
    state=w['ten_day']['status']
    desc={'failed':'假突破，暂停','unavailable':'时段外或数据不足','pending':'回到区间待确认',
          'retest':'同向突破及回踩','break':'同向突破','none':'无突破','disabled':'关闭'}
    label='反向突破' if w['ten_delta']==-2 else desc[state]
    return f"基础{w['base_score']:g} 十日{w['ten_delta']:+g}（{label}）"


def price_features(name,tf,d,now):
    """Compute from the candidate timeframe's latest CLOSED bar. No quote or side here."""
    if d is None or len(d)<26 or not fresh_bar(d,tf,now):
        return {}
    d=prepare(d)
    last=d.iloc[-1]
    mid=float(d['close'].iloc[-26:].mean())
    if not math.isfinite(mid) or mid<=0:
        return {}
    result=dict(mid=mid,burst=None,bar_end=iso(d.index[-1]+pd.Timedelta(seconds=SECONDS[tf])))
    if not volume_allowed(name,d) or 'volume' not in d or not d.volume.iloc[-21:].gt(0).all():
        return result
    # Never use the expansion candle in the previous range, ATR or mean volume.
    if (d.index[-1]-d.index[-2]).total_seconds()!=SECONDS[tf]:
        return result
    atr=float(d['_atr'].iloc[-2])
    hi,lo=float(last['_high20']),float(last['_low20'])
    vol=float(last['_volume_ratio'])
    body=float(last.close-last.open)
    if not all(math.isfinite(x) for x in (hi,lo,atr,vol,body)) or atr<=0:
        return result
    if not (0<hi-lo<=5*atr and vol>=2 and abs(body)>=1.5*atr and lo<=last.open<=hi):
        return result
    if (body>0 and last.close>hi) or (body<0 and last.close<lo):
        result.update(burst='up' if body>0 else 'down',volume_ratio=vol,
                      body_atr=abs(body)/atr,range_atr=(hi-lo)/atr)
    return result


def price_adjust(w,features):
    """Candidate direction stays fixed. Re-applying does not stack points."""
    if not w.get('score_parts') or w.get('reference_entry') is None or 'base_score' not in w:
        return
    price=float(w['reference_entry'])
    # Both sides of a double reversal ignore the midline, but retain
    # the independent burst bonus. Do not mutate shared market data.
    double=w.get('mode')==DOUBLE_REVERSAL
    mid=None if double else features.get('mid')
    sign=1 if w['direction']=='Buy' else -1
    boll=0
    if mid is not None and math.isfinite(price) and not math.isclose(price,mid,rel_tol=1e-12,abs_tol=0):
        boll=sign*(1 if price<mid else -1)
    shock=int(features.get('burst')==('down' if sign==1 else 'up'))
    old=w['base_score']+w['ten_delta']
    score=old+boll+shock
    w['score_parts'].update(boll_mid=boll,burst_reversal=shock)
    maximum=(10 if w['ten_day']['status']=='disabled' else 12)+1+int(not double)
    w.update(score=score,score_before_price=old,score_max=maximum,
             boll_delta=boll,burst_delta=shock,price_features=dict(features),
             setup_ready=bool(score>=MIN_SCORE and not w.get('entry_issue') and not w.get('ten_veto')))


def price_text(w):
    if 'price_features' not in w:
        return ''
    f=w['price_features']
    mid=f.get('mid')
    if w.get('mode')==DOUBLE_REVERSAL:
        label='中轨不计分'
    else:
        label='中轨待核实' if mid is None else f"中轨{w['boll_delta']:+d}"
    if w['burst_delta']:
        label+=(' 放量下破反向+1' if f['burst']=='down' else ' 放量上破反向+1')
    return label


def highest_stage(w):
    return max(w['score'],w.get('base_score',0),w.get('score_before_price',0),
               w.get('score_before_ma200',0))


def ma200_snapshot(bars,q,now):
    """Exactly one 15m SMA200 per feed. Compare a fresh price, not an hourly close."""
    d=bars.get('15m')
    if d is None or len(d)<200 or not fresh_bar(d,'15m',now):
        return None
    if not quote_ok(q,now,d.index[-1]+pd.Timedelta(minutes=15)):
        return None
    close=d.close.to_numpy(dtype=float)[-200:]
    if not np.isfinite(close).all() or not (close>0).all():
        return None
    avg=math.fsum(close)/200
    if not math.isfinite(avg) or avg<=0:
        return None
    px=float(q['price'])
    pct=round((px/avg-1.)*100,10)
    return dict(timeframe='15m',ma200=avg,price=px,quote_utc=q['utc'],pct=pct,
                buy_delta=1 if pct< -2. else -1 if pct>2. else 0)


def adjust_ma200(w,snapshot):
    """Apply the same 15m factor once to either signal timeframe, before filtering."""
    if not w.get('score_parts') or w.get('reference_entry') is None:
        return
    # The symbol-wide MA200 warning is independent of each setup's score.
    double=w.get('mode')==DOUBLE_REVERSAL
    if double:
        # Keep the freshly recalculated total, including any burst bonus.
        prior,maximum,delta=w['score'],w.get('score_max',10),0
        w['double_price_exempt']=True
    else:
        prior=w.get('score_before_ma200',w['score'])
        maximum=w.get('max_before_ma200',w.get('score_max',10))
        delta=(snapshot['buy_delta'] if snapshot else 0)*(1 if w['direction']=='Buy' else -1)
    score=prior+delta
    w['score_parts']['ma200_15m']=delta
    w.update(score_before_ma200=prior,max_before_ma200=maximum,score=score,score_max=maximum+int(not double),
             ma200_delta=delta,ma200_15m=snapshot,
             setup_ready=bool(score>=MIN_SCORE and not w.get('entry_issue') and not w.get('ten_veto')
                              and not w.get('conflict')))


MA10_RULE = "confirmed-reversal-3"


def ma10_direction(state,name,src,bars,q,now,*,live=False):
    """A confirmed crossing on session D1 restricts D2, then optionally D3.

    A confirmed reversal on D2 or D3 is itself a new D1. Same-side wicks
    cannot keep a restriction alive. Never let an unfinished day flip it.
    """
    now=utc(now)
    records=state.setdefault('ma10_days',{})
    rec=records.get(name)
    # A cash CFD and futures can have different closes. Never compare their
    # timestamps or consult the former feed's lock, even if daily bars are missing.
    if (not isinstance(rec,dict) or rec.get('rule')!=MA10_RULE
            or rec.get('source')!=src):
        records.pop(name,None)
        rec=None
    def valid_direction():
        return rec.get('direction') if rec and rec['start']<=now.timestamp()<rec['until'] else None

    d=bars.get('1d')
    if not src or (q and q.get('source',src)!=src):
        return None
    if d is None:
        # Replays can supply just the new intraday bars between daily closes.
        # The live gate separately requires a verified, current daily series.
        return None if live else valid_direction()
    if len(d)<10 or d.attrs.get('proxy_source',None if live else src)!=src:
        return None
    offset=d.attrs.get('d1_offset_hours',0)
    if rec and rec.get('d1_offset_hours',0)!=offset:
        # A new close can be EARLIER than the stored UTC close. Rebuild the
        # entry gate, keeping the instrument identity and open positions intact.
        records.pop(name,None)
        rec=None
    day=pd.Timedelta(days=1)
    end=d.index.searchsorted(now-day,side='right')
    if end<10:
        return None
    latest=int((d.index[end-1]+day).timestamp())
    if rec and latest<rec['start']:
        return None
    if rec and rec['start']==latest:
        # A provider can correct a candle without changing its close time.
        if not live or (rec.get('close')==float(d.close.iloc[end-1]) and
                        rec.get('high')==float(d.high.iloc[end-1]) and
                        rec.get('low')==float(d.low.iloc[end-1]) and
                        rec.get('ma10')==math.fsum(d.close.iloc[end-10:end])/10):
            return valid_direction()
        rec=None
    begin=9
    phase=0
    direction=None
    crossing=None
    if rec:
        where=d.index.searchsorted(utc(pd.Timestamp(rec['start'],unit='s',tz='UTC'))-day)
        if where<end and int((d.index[where]+day).timestamp())==rec['start']:
            begin=max(begin,where+1)
            phase,direction,crossing=rec['phase'],rec['direction'],rec.get('crossing')
    close=d.close.to_numpy(dtype=float)
    high=d.high.to_numpy(dtype=float)
    low=d.low.to_numpy(dtype=float)
    for i in range(begin,end):
        stamp=d.index[i]+day
        if (not adjacent(name,'1d',d.index[i-1],d.index[i],d) and
                (name.startswith(('Bitcoin','Ethereum')) or d.index[i]-d.index[i-1]>pd.Timedelta(days=5))):
            # No confirmation across missing sessions. A fresh D1 may start now.
            direction,phase,crossing=None,0,None
        price=float(close[i])
        ma=math.fsum(close[i-9:i+1])/10
        # Price p crosses its live (sum9+p)/10 precisely at sum9/9.
        crossing_price=math.fsum(close[i-9:i])/9
        if not all(math.isfinite(x) and x>0 for x in (ma,price,high[i],low[i])):
            direction,phase,crossing=None,0,None
            continue
        eps=max(1.,ma)*1e-12
        above=price>ma+eps
        below=price<ma-eps
        # Only genuine intraday crossings count. A touch or a gap entirely
        # beyond the line is not a new D1. Evaluate reversals BEFORE expiry.
        crossed=('Sell' if below and high[i]>crossing_price+eps else
                 'Buy' if above and low[i]<crossing_price-eps else None)
        if crossed and crossed!=direction:
            direction,phase,crossing=crossed,2,iso(stamp)
        elif phase==2:
            if (direction=='Sell' and above) or (direction=='Buy' and below):
                direction,phase,crossing=None,0,None
            else:
                phase=3
        elif phase==3:
            direction,phase,crossing=None,0,None
    # The next trading session can be separated by a weekend. No intraday
    # price, moving intraday MA, or weekend date starts a new phase.
    until=d.index[end-1]+day
    if d.attrs.get('daily_sessions'):
        zone=d.attrs['daily_sessions']
        until=until.tz_convert(zone).tz_localize(None)+day
        while (until-pd.Timedelta(minutes=1)).weekday()>=5:
            until+=day
        until=until.tz_localize(zone).tz_convert('UTC')
    else:
        if not name.startswith(('Bitcoin','Ethereum')):
            while until.weekday()>=5:
                until+=day
        until+=day
    rec=dict(rule=MA10_RULE,source=src,start=latest,until=int(until.timestamp()),
             phase=phase,direction=direction,crossing=crossing,
             high=float(high[end-1]) if math.isfinite(high[end-1]) else None,
             low=float(low[end-1]) if math.isfinite(low[end-1]) else None,
             ma10=ma if math.isfinite(ma) else None,close=price if math.isfinite(price) else None)
    if offset:
        rec['d1_offset_hours']=offset
    records[name]=rec
    return valid_direction()


def check_ma10(state,out,name,src,bars,q,now,live,verified):
    """Record the basis used for the entry gate and for this scan's report."""
    previous=state.get('ma10_days',{}).get(name)
    old_source=previous.get('source') if isinstance(previous,dict) else None
    lock=ma10_direction(state,name,src,bars,q,now,live=live)
    rec=state['ma10_days'].get(name)
    daily=bars.get('1d')
    valid=bool(rec and rec['source']==src and rec.get('direction')==lock
               and rec['start']<=utc(now).timestamp()<rec['until']
               and rec.get('close') and rec.get('ma10'))
    if live:
        valid=bool(valid and verified and q and q.get('source')==src
                   and daily is not None and len(daily)>=10
                   and fresh_bar(daily,'1d',now)
                   and int((daily.index[-1]+pd.Timedelta(days=1)).timestamp())==rec['start']
                   and all(d.attrs.get('proxy_source')==src for d in bars.values() if d is not None))
    check=dict(source=src,verified=valid,source_changed=bool(old_source and old_source!=src))
    if valid:
        if rec.get('d1_offset_hours'):
            check['d1_offset_hours']=rec['d1_offset_hours']
        if (old_source==src and previous.get('d1_offset_hours',0)!=rec.get('d1_offset_hours',0)):
            check['session_changed']=True
        check.update(close_utc=iso(pd.Timestamp(rec['start'],unit='s',tz='UTC')),
                     close=rec['close'],ma10=rec['ma10'],phase=rec['phase'],direction=lock)
    out.setdefault('ma10_checks',{})[name]=check
    out['ma10_locks'].pop(name,None)
    if valid and lock:
        out['ma10_locks'][name]=lock
    return lock if valid else None


def new_state(previous=None):
    previous=previous or {}
    if previous.get('schema')==6:
        return copy.deepcopy(previous)
    # Legacy BOLL snapshots have no immutable entry, never invent one.
    return dict(schema=6,tracked={},active_boll={},seen={},contexts={},totals={},
                watching={},issue_keys=[],started_utc=None)


def track_key(w):
    return '|'.join(w[k] for k in ('name','proxy_source','timeframe','mode','direction'))


def signature(w):
    if w.get('double_pattern'):
        pat=w['double_pattern']
        return pat['first_utc']+'|'+pat['second_utc']
    return w.get('trigger_utc') or w['reference_candle_close_utc']


# Position management is a simulation. Fractions refer to a planned quantity,
# never a proportion of account equity, buying power, collateral or leverage.
PLAN64='scale64'
ADD_AT=(.50,.75)
ADD_SIZE=(2/6,1/6)
VOLUME_MULTIPLE=3.
VOLUME_HOURS=72


def is_scaled(p):
    return p.get('plan')==PLAN64


def move_r(p,price,base=None):
    e=p['reference_entry']
    sign=1 if p['direction']=='Buy' else -1
    return sign*(float(price)-(e if base is None else base))/abs(e-p['initial_stop'])


def record_fill(p,kind,stamp,qty,price,reason):
    """qty is a positive fraction of the original six-unit plan."""
    p['fills'].append(dict(kind=kind,utc=iso(stamp),qty=float(qty),price=price,
        remaining=p['remaining'],average=p['avg_entry'],stop=p['active_stop'],
        reason=reason,realized_r=p['realized_r'],unit_cost=p['fee_per_unit'],
        realized_cost_r=p.get('realized_cost_r',0.)))


def reduce_position(p,qty,price,stamp,reason,kind='reduce'):
    qty=min(qty,p['remaining'])
    if qty<=0:
        return
    if price is not None:
        risk=abs(p['reference_entry']-p['initial_stop'])
        p['realized_r']+=qty*(move_r(p,price,p['avg_entry'])-p['fee_per_unit']/risk)
        p['realized_cost_r']=p.get('realized_cost_r',0.)+qty*p['fee_per_unit']/risk
    else:
        p['missing_fill']=True
    p['remaining']=max(0.,p['remaining']-qty)
    record_fill(p,kind,stamp,qty,price,reason)


def init_scale(p):
    entry=p['reference_entry']
    p.update(plan=PLAN64,remaining=.5,avg_entry=entry,realized_r=0.,
             fee_per_unit=entry*p['cost_bps']/10000,adds=0,fills=[],
             proven=False,cut=False,volume_lock=None,last_review=None)
    record_fill(p,'open',p['start'],.5,entry,'试仓 3/6')


def volume_check(p,bars,now):
    """Use the first qualifying completed daily or signal bar following entry."""
    if p.get('volume_lock'):
        return
    candidates=[]
    valid=[]
    for tf in (p['timeframe'],'1d'):
        d=bars.get(tf)
        if (d is None or len(d)<21 or 'volume' not in d or not volume_allowed(p['name'],d)
                or ' cfd ' in p['proxy_source'].lower() or ' twelve ' in p['proxy_source'].lower()):
            continue
        step=pd.Timedelta(seconds=SECONDS[tf])
        total=int(d.index.searchsorted(now-step,side='right'))
        if total<21:
            continue
        v=d.volume.iloc[:total].to_numpy(dtype=float)
        clean=np.isfinite(v)&(v>0)
        if clean[-21:].all() and now-d.index[total-1]<2*step:
            valid.append(tf)
        first=max(20,int(d.index.searchsorted(utc(p['start'])-step,side='right')))
        for i in range(first,total):
            stamp=d.index[i]+step
            if stamp>utc(p['until']) or not clean[i-20:i+1].all():
                continue
            ratio=float(v[i]/v[i-20:i].mean())
            if math.isfinite(ratio) and ratio>=VOLUME_MULTIPLE:
                candidates.append((stamp,-ratio,tf))
                break
    p['volume_checked']=valid
    if candidates:
        stamp,negative,tf=min(candidates)
        limit=stamp+pd.Timedelta(hours=VOLUME_HOURS)
        p['volume_lock']=dict(utc=iso(stamp),timeframe=tf,ratio=-negative,
                              deadline=iso(limit),processed=False)
        p['until']=iso(min(utc(p['until']),limit))


def try_add(p,quote,now,close,context,ten):
    """At most one increment per observation, with a tighter protective stop first."""
    i=p['adds']
    side=p['direction']
    sign=1 if side=='Buy' else -1
    if i>=2 or p['cut'] or p['tp1_hit'] or p['volume_lock'] or p.get('weak'):
        return
    floor=PUSH_MIN_SCORE if p.get('paper_only') else MIN_SCORE
    if not p.get('volume_checked') or p.get('score',0)<floor:
        return
    if context.get('direction')!=side or any(context.get('frames',{}).get(t)!=side for t in ('15m','1h','4h')):
        return
    if ten.get('status') in ('failed','pending','unavailable') or ten.get('direction') not in (None,side):
        return
    px=float(quote['price'])
    if min(move_r(p,px),move_r(p,close))<ADD_AT[i] or max(move_r(p,px),move_r(p,close))>=1.:
        return
    if sign*(px-p['fills'][-1]['price'])<=0:
        return
    initial=p['reference_entry']
    risk=abs(initial-p['initial_stop'])
    try:
        spread=float(quote.get('cmc_spread') or 0)
        if quote.get('bid') is not None or quote.get('ask') is not None:
            bid,ask=float(quote['bid']),float(quote['ask'])
            if not 0<bid<=px<=ask or not math.isfinite(ask):
                return
            spread=max(spread,ask-bid)
    except (ValueError,TypeError,KeyError):
        return
    if not math.isfinite(spread) or spread<0:
        return
    fee=round_trip(px,spread,p.get('fee_floor_bps',p['cost_bps']),p.get('slip_bps',0.))
    if fee>.15*risk or sign*(px-p['avg_entry'])<=p['fee_per_unit']:
        return
    qty=ADD_SIZE[i]
    total=p['remaining']+qty
    if total>1.+1e-10:
        return
    avg=(p['avg_entry']*p['remaining']+px*qty)/total
    cost=(p['fee_per_unit']*p['remaining']+fee*qty)/total
    # First add protects the original entry. Second protects the old blended entry.
    stop=initial if i==0 else p['avg_entry']
    if sign*(stop-p['active_stop'])<0 or sign*(px-stop)<=3*spread:
        return
    loss=total*(sign*(avg-stop)+cost)/risk-p['realized_r']
    if not math.isfinite(loss) or loss>1.:
        return
    p.update(avg_entry=avg,fee_per_unit=cost,remaining=min(1.,total),
             active_stop=stop,adds=i+1,last_adjusted=iso(now),risk_at_stop_r=loss)
    record_fill(p,'add',now,qty,px,'顺势加码 '+('2/6' if i==0 else '1/6'))


def review_position(p,bars,q,now,context,ten,blocked):
    """Review only a fresh 15m close. Exits and cuts take priority over additions."""
    if not is_scaled(p) or p.get('ended_utc'):
        return
    lock=p['volume_lock']
    current=quote_ok(q,now,p['start']) and utc(q['utc'])>=utc(p.get('last_tick') or p['start'])
    px=float(q['price']) if current else None
    if lock and (p['tp1_hit'] or p['cut']):
        lock['processed']=True
    if p['tp1_hit']:
        return

    def volume_cut():
        if lock and not lock['processed']:
            if current and utc(q['utc'])>=utc(lock['utc']):
                p['cut']=True
                reduce_position(p,p['remaining']/2,px,now,'巨量减半')
                lock['processed']=True
            else:
                p['status']='巨量待核价'

    data=bars.get('15m')
    if not fresh_bar(data,'15m',now):
        volume_cut()
        return
    stamp=data.index[-1]+pd.Timedelta(minutes=15)
    start=utc(p['start'])
    if data.index[-1]<start or (p['last_review'] and stamp<=utc(p['last_review'])):
        volume_cut()
        return
    step=pd.Timedelta(seconds=SECONDS[p['timeframe']])
    closes=data.loc[data.index>=start,'close']
    if p.get('last_review'):
        closes=closes.loc[closes.index>=utc(p['last_review'])]
    if not closes.empty and not p['proven']:
        peak=closes.max() if p['direction']=='Buy' else closes.min()
        p['proven']=bool(move_r(p,peak)>=ADD_AT[0])
    if not current or utc(q['utc'])<stamp:
        p['status']='行情待核实'
        volume_cut()
        return
    p['last_review']=iso(stamp)
    two=(len(data)>=2 and data.index[-2]>=start and
         data.index[-1]-data.index[-2]==pd.Timedelta(minutes=15))
    against=max(move_r(p,x,p['avg_entry']) for x in (data.close.iloc[-2],data.close.iloc[-1],px)) if two else 0.
    waiting=not p['proven'] and p.get('arm')!='patient'
    if against<=-.50 or (waiting and stamp>=start+2*step):
        close_trade(p,'持续逆向清仓' if against<=-.50 else '方向未确认清仓',now,px)
        return
    if lock and not lock['processed']:
        volume_cut()
        return
    if not p['cut'] and (against<=-.25 or (waiting and stamp>=start+step)):
        p['cut']=True
        reason='持续逆向减半' if against<=-.25 else '方向未确认减半'
        reduce_position(p,p['remaining']/2,px,now,reason)
        return
    if not blocked and p.get('arm')!='no_add' and p['proven'] and p['status']!='行情待核实':
        try_add(p,q,now,float(data.close.iloc[-1]),context,ten)


def scale_alerts(p,out,offset):
    if not is_scaled(p):
        return
    for fill in p['fills'][offset:]:
        if fill['kind'] not in ('add','reduce') or p.get('ended_utc'):
            continue
        out.setdefault('position_alerts',[]).append(dict(
            id=track_key(p)+'|'+p['start']+'|'+fill['utc']+'|'+fill['kind'],
            name=p['name'],timeframe=p['timeframe'],direction=p['direction'],
            manual_only=True,proxy_source=p['proxy_source'],**fill))


def begin(w,now,managed=True):
    keys=('name','proxy_source','direction','mode','score','timeframe','reference_entry',
          'reference_stop','reference_tp1','reference_tp2','reference_candle_close_utc',
          'trigger_price','trigger_utc','score_parts','rr_tp1','rr_tp2')
    trade={k:w.get(k) for k in keys}
    for field in ('base_score','ten_delta','ten_veto','ten_day','score_max','score_before_price','boll_delta','burst_delta','price_features',
                  'ma200_15m','ma200_delta','score_before_ma200','ma10_direction','double_price_exempt',
                  'proxy_sim','fee_floor_bps','slip_bps','spread_at_entry','structural_rr'):
        if field in w:
            trade[field]=copy.deepcopy(w[field])
    hours=SECONDS[w['timeframe']]*TRACK_BARS
    if w['name'] in US_STOCKS and w['timeframe']=='4h' and ' futures ' not in w['proxy_source'] and not w['proxy_source'].startswith(('OANDA ',CMC_PREFIX)):
        hours=TRACK_BARS*86400
    trade.update(start=iso(now),until=iso(now+pd.Timedelta(seconds=hours)),
                 checked_to=iso(now),last_tick=None,status='新增',tp1_hit=False,
                 tp2_hit=False,weak=False,signature=signature(w))
    trade.update(active_stop=trade['reference_stop'],initial_stop=trade['reference_stop'],
                 tp1_notified=False,plan='split61',remaining=1.0,
                 cost_bps=w.get('cost_bps',0.),regime=w.get('regime'),profile=w.get('profile'))
    if managed:
        init_scale(trade)
    return trade


def group_id(w):
    return '|'.join((w['name'],w['proxy_source'],w['timeframe'],w['mode'],str(float(w['score']))))


def first_outcome(p,outcome,stamp):
    if not p.get('outcome'):
        p['outcome']=outcome
        p['outcome_utc']=iso(stamp)


def finish(p,reason,stamp):
    p.update(status=reason,ended_utc=iso(stamp))
    first_outcome(p,reason,stamp)


def migrate(p):
    """Keep V6.0 trade levels. Previously reported hits never become new alerts."""
    hit=bool(p.get('tp1_hit'))
    p.setdefault('initial_stop',p['reference_stop'])
    p.setdefault('active_stop',p['reference_entry'] if hit else p['initial_stop'])
    p.setdefault('remaining',.5 if hit else 1.)
    p.setdefault('tp1_notified',hit)
    p.setdefault('plan','legacy')
    p.setdefault('cost_bps',0.)
    p.setdefault('weak',False)


def reach_one(p,stamp):
    if p['tp1_hit']:
        return
    if is_scaled(p):
        p['active_stop']=p['avg_entry']
        p['proven']=True
        reduce_position(p,p['remaining']/2,p['reference_tp1'],stamp,'TP1止盈一半','tp1')
    else:
        p.update(remaining=.5,active_stop=p['reference_entry'])
    p.update(tp1_hit=True,tp1_utc=iso(stamp),status='TP1首次触及')
    first_outcome(p,'TP1',stamp)


def close_trade(p,reason,stamp,price=None):
    if p.get('ended_utc'):
        return
    finish(p,reason,stamp)
    if is_scaled(p):
        reduce_position(p,p['remaining'],price,stamp,reason,'exit')
        if price is not None and not p.get('missing_fill'):
            p['exit_price']=float(price)
            p['net_r']=float(p['realized_r'])
        return
    p['remaining']=0.
    if price is not None:
        p['exit_price']=float(price)
        e=p['reference_entry']
        risk=abs(e-p['initial_stop'])
        sign=1 if p['direction']=='Buy' else -1
        result=sign*(price-e)/risk
        if p['tp1_hit'] and p.get('reference_tp2'):
            result=.5*sign*(p['reference_tp1']-e)/risk+.5*result
        p['realized_cost_r']=e*p['cost_bps']/10000/risk
        p['net_r']=float(result-p['realized_cost_r'])


def touch(p,low,high,stamp,opening=None,closing=None):
    """A moved stop applies from the next observation. Don't infer an OHLC path."""
    migrate(p)
    if p.get('ended_utc'):
        return
    sign=1 if p['direction']=='Buy' else -1
    t1,t2=p['reference_tp1'],p['reference_tp2']
    sl=p['active_stop']
    adverse=low if sign==1 else high
    best=high if sign==1 else low
    first=sign*(best-t1)>=0
    second=t2 is not None and sign*(best-t2)>=0
    stopped=sign*(adverse-sl)<=0
    was_hit=p['tp1_hit']
    fixed=p.get('arm')=='fixed2'
    if fixed:
        # This independent control ignores TP1. Fills start and end at half size.
        if t2 is None:
            close_trade(p,'目标数据不完整',stamp)
            return
        t1=t2
        first=second
    if opening is not None:
        if sign*(opening-sl)<=0:
            if sign*(opening-sl)<0:
                p['stop_gap']=dict(stop=sl,observed=float(opening),utc=iso(stamp))
            close_trade(p,'回到成本线' if was_hit else 'SL',stamp,opening)
            return
        if t2 is not None and sign*(opening-t2)>=0:
            if not fixed:
                reach_one(p,stamp)
            p['tp2_hit']=True
            close_trade(p,'TP2',stamp,t2)
            return
        if sign*(opening-t1)>=0:
            reach_one(p,stamp)
            if t2 is None:
                close_trade(p,'TP1',stamp,t1)
                return
            if not was_hit:
                sl=p['active_stop']
                stopped=sign*(adverse-sl)<=0
    if stopped and ((first and not p['tp1_hit']) or second):
        close_trade(p,'同根顺序不明',stamp)
        return
    if stopped:
        close_trade(p,'回到成本线' if p['tp1_hit'] else 'SL',stamp,sl)
        return
    if first and fixed:
        p['tp2_hit']=True
        close_trade(p,'TP2',stamp,t2)
        return
    if first:
        reach_one(p,stamp)
        if second:
            p['tp2_hit']=True
            close_trade(p,'TP2',stamp,t2)
        elif t2 is None:
            close_trade(p,'TP1',stamp,t1)
        elif not was_hit and closing is not None and sign*(closing-p['active_stop'])<=0:
            # TP1 and a retrace before the next scan. Never claim a fill at cost.
            close_trade(p,'已退回成本附近',stamp,closing)


def advance(p,bars,q,now,context):
    migrate(p)
    p['status']='持续'
    if is_scaled(p):
        volume_check(p,bars,now)
    start,cutoff,checked=utc(p['start']),utc(p['until']),utc(p['checked_to'])
    end=min(now,cutoff)
    available=[t for t in SECONDS if t in bars and len(bars[t]) and SECONDS[t]<=SECONDS[p['timeframe']]]
    mark=p.get('last_mark')
    if available:
        tf=available[0]
        d=bars[tf]
        step=pd.Timedelta(seconds=SECONDS[tf])
        left=max(0,d.index.searchsorted(checked,side='right')-1)
        right=d.index.searchsorted(end-step,side='right')
        for row in d.iloc[left:right][['open','high','low','close']].itertuples():
            a=row.Index
            b=a+step
            if b<=checked:
                continue
            sign=1 if p['direction']=='Buy' else -1
            if a>checked and not adjacent(p['name'],tf,checked-step,a,d):
                close_trade(p,'行情缺口',a)
                return
            mark=p['last_mark']=float(row.close)
            p['checked_to']=iso(b)
            # Ignore pre-entry highs/lows and any part of a bar before a live hit.
            partial=a<checked or (p.get('tp1_utc') and a<utc(p['tp1_utc'])<b)
            # An intrabar add must never apply its tighter stop to earlier wicks.
            if p.get('last_adjusted') and a<utc(p['last_adjusted'])<b:
                if (min(row.low,row.high)<=p['active_stop']<=max(row.low,row.high)
                        and sign*(mark-p['active_stop'])>0):
                    close_trade(p,'加码同根顺序不明',b)
                    return
                partial=True
            if partial:
                if p.get('tp1_utc') and b<=utc(p['tp1_utc']):
                    checked=b
                    continue
                best=row.high if sign==1 else row.low
                worst=row.low if sign==1 else row.high
                goal=p['reference_tp2'] if p['tp1_hit'] or p.get('arm')=='fixed2' else p['reference_tp1']
                could_stop=sign*(worst-p['active_stop'])<=0
                could_take=goal is not None and sign*(best-goal)>=0
                if could_stop and could_take:
                    close_trade(p,'入场或报价同根不明',b)
                    return
                touch(p,mark,mark,b,opening=mark)
                if not p['tp1_hit'] and not p.get('ended_utc') and (could_stop or could_take):
                    close_trade(p,'入场或报价同根不明',b)
            else:
                touch(p,row.low,row.high,b,row.open,row.close)
            checked=b
            if p.get('ended_utc'):
                return
            if p['mode']=='Range Breakout' and p.get('trigger_price') is not None:
                own=bars.get(p['timeframe'])
                key=b-pd.Timedelta(seconds=SECONDS[p['timeframe']])
                if own is not None and key in own.index:
                    if sign*(float(own.at[key,'close'])-p['trigger_price'])<=0:
                        close_trade(p,'假突破失效',b,mark)
                        return
    if now>=cutoff:
        known=available and (cutoff-checked).total_seconds()<SECONDS[available[0]]
        reason='已过期' if known else '缺数据到期'
        if p.get('volume_lock'):
            reason='巨量到期清仓' if known else '巨量到期清仓·价格待核实'
        close_trade(p,reason,cutoff,mark if known else None)
        return
    fresh=available and fresh_bar(bars[available[0]],available[0],now)
    # At an exact 15m boundary a distinct next-open quote can gap through a target.
    if quote_ok(q,now,start) and utc(q['utc'])>utc(p.get('last_tick') or p['start']) and (
            utc(q['utc'])>checked or (is_scaled(p) and utc(q['utc'])==checked)):
        tick=float(q['price'])
        touch(p,tick,tick,utc(q['utc']),opening=tick)
        p['last_tick']=q['utc']
        mark=p['last_mark']=tick
        if p.get('ended_utc'):
            return
    if not fresh:
        p['status']='行情待核实'
        return
    reverse=context.get('direction') in ('Buy','Sell') and context['direction']!=p['direction']
    if context.get('reversal') and reverse:
        close_trade(p,'反转失效',now,mark)
        return
    weak=bool(reverse or any(context.get('frames',{}).get(t) in ('Buy','Sell')
               and context['frames'][t]!=p['direction'] for t in ('15m','1h')))
    if p['status']=='持续':
        if weak:
            p['status']='减弱' if not p['weak'] else '持续减弱'
        elif p['weak']:
            p['status']='恢复'
    p['weak']=weak


def collect_tp1(p,out,now):
    """Called after ALL observations, so a late scan never asks to move a closed plan."""
    if not p.get('tp1_hit') or p.get('tp1_notified'):
        return
    p['tp1_notified']=True
    name=p['name']
    fmt=lambda x:format_price(x,name)
    event_id=track_key(p)+'|'+p['start']+'|TP1'
    basis=p.get('avg_entry',p['reference_entry'])
    title='\n'.join(['🔔 TP1 已触及', '【品种】'+ASSET_LABELS.get(name,name),
                     '【周期】'+DISPLAY_PERIODS.get(p['timeframe'],p['timeframe']),
                     '【方向】'+side_cn(p['direction']), '【策略】'+MODES[p['mode']],
                     '【行情】'+p['proxy_source']])
    if p.get('proxy_sim'):
        title+='\n【类型】OANDA 独立模拟'
    detail=f"【检出时间】{nz(now)} 新西兰\n"+level_line(p)
    actionable=not p.get('ended_utc') and p['status']!='行情待核实'
    if actionable:
        move='上移' if p['direction']=='Buy' else '下移'
        body=(f"【原止损】SL {fmt(p['initial_stop'])}\n【参考成本】{fmt(p['reference_entry'])}\n"
              "请先核对成交，按计划止盈50%。\n"
              f"余下50%的止损请手动{move}到实际成本附近。\n以实际成交均价和费用为准。")
        if is_scaled(p):
            body=(f"【模拟均价】{fmt(basis)}\n请核对成交，按计划止盈现有仓位的50%。\n"
                  f"余仓止损手动{move}到实际加权成本附近。\n以实际成交和费用为准。")
    else:
        body=f"【当前状态】{p['status']}\n请核对实际成交和剩余仓位。"
    out['tp1_alerts'].append(dict(id=event_id,name=name,timeframe=p['timeframe'],
        direction=p['direction'],mode=p['mode'],proxy_source=p['proxy_source'],tp1_utc=p.get('tp1_utc'),
        initial_stop=p['initial_stop'],reference_cost=basis,tp2=p['reference_tp2'],
        manual_only=True,actionable=actionable,text='\n'.join([title,detail,body])))


def count_result(state,p):
    if p.get('outcome') and not p.get('counted'):
        group=state['totals'].setdefault(group_id(p),{})
        key=p['outcome']
        group[key]=group.get(key,0)+1
        p['counted']=True


def statistics(groups):
    def summary(c):
        w,l=c.get('TP1',0),c.get('SL',0)
        return dict(counts=dict(c),resolved=w+l,other=sum(c.values())-w-l,
                    tp1_first_pct=round(100*w/(w+l),2) if w+l else None)
    totals=Counter()
    detail={}
    for k,c in sorted(groups.items()):
        totals.update(c)
        detail[k]=summary(c)
    return dict(overall=summary(totals),by_asset_source_tf_mode_score=detail)


# Pattern notifications are independent of entry scores, locks and news pauses.
PAIR_FRAMES={'15m':900,'30m':1800,'1h':3600,'4h':14400,'1d':86400}
PAIR_LABELS={'15m':'15分钟','30m':'30分钟','1h':'60分钟','4h':'4小时','1d':'日线'}
PAIR_TOLERANCE=0.15
PAIR_MIN_BODY=0.50


def half_hours(d, *, full=False):
    """Half-hour buckets require two exact, completed quarter-hours."""
    if d is None or len(d)<2:
        return None
    data=d if full else d.iloc[-16:]
    starts=data.index[:-1]
    ix=np.flatnonzero((starts==starts.floor('30min')) &
                      (data.index[1:]==starts+pd.Timedelta(minutes=15)))
    if not len(ix):
        return None
    a,b=data.iloc[ix],data.iloc[ix+1]
    result=pd.DataFrame(dict(open=a.open.to_numpy(),
            high=np.maximum(a.high.to_numpy(),b.high.to_numpy()),
            low=np.minimum(a.low.to_numpy(),b.low.to_numpy()),
            close=b.close.to_numpy()),index=a.index.rename('time'))
    result.attrs.update(d.attrs)
    return result


def report_half_hour(d, source, now):
    """Keep the display calculation out of the four strategy timeframes and persisted context."""
    if (not source or d is None or len(d)<120 or not d.index.is_monotonic_increasing
            or not d.index.is_unique or d.attrs.get('proxy_source',source)!=source):
        return None
    now=utc(now)
    closed=d.iloc[:d.index.searchsorted(now-pd.Timedelta(minutes=15),side='right')]
    if not fresh_bar(closed,'15m',now):
        return None
    frame=half_hours(closed,full=True)
    if frame is None or len(frame)<60:
        return None
    end=frame.index[-1]+pd.Timedelta(minutes=30)
    if end!=now.floor('30min') or not np.isfinite(frame.close).all() or (frame.close<=0).any():
        return None
    direction=side(metrics(frame))
    return dict(direction=direction,source=source,close_utc=iso(end))


def mirror_pair(a,b):
    """Prices must retrace the body; similar length alone is insufficient."""
    o,h,l,c=(float(a[k]) for k in ('open','high','low','close'))
    x,u,v,y=(float(b[k]) for k in ('open','high','low','close'))
    if not all(math.isfinite(p) and p>0 for p in (o,h,l,c,x,u,v,y)):
        return None
    if not (l<=min(o,c)<max(o,c)<=h and v<=min(x,y)<max(x,y)<=u):
        return None
    if (c-o)*(y-x)>=0:
        return None
    r1,r2=h-l,u-v
    b1,b2=abs(c-o),abs(y-x)
    if min(b1/r1,b2/r2)+1e-10<PAIR_MIN_BODY:
        return None
    err=max(abs(b1-b2)/max(b1,b2), abs(r1-r2)/max(r1,r2),
            abs(o-y)/max(b1,b2),abs(c-x)/max(b1,b2),
            abs(h-u)/max(r1,r2),abs(l-v)/max(r1,r2))
    if err>PAIR_TOLERANCE+1e-10:
        return None
    return '先阴后阳' if c<o else '先阳后阴'


PAIR_PROXIES={'Gold - Cash':'xyz:GOLD','Silver - Cash':'xyz:SILVER',
              'US NDAQ 100 - Cash':'xyz:XYZ100','Crude Oil West Texas - Cash':'xyz:CL'}


def hl_pattern_feed(coin,now):
    """Read-only fallback. Never use these contracts to score or manage a plan."""
    end=int(now.timestamp()*1000)
    req={'coin':coin,'interval':'15m','startTime':end-52*900000,'endTime':end}
    try:
        with requests.post('https://api.hyperliquid.xyz/info',
                json={'type':'candleSnapshot','req':req},timeout=(4,7),allow_redirects=False) as r:
            if r.status_code!=200:
                return {}
            rows=r.json()
        data=[]
        for row in rows:
            t=row['t']
            if (row['s']!=coin or row['i']!='15m' or type(t) is not int or t%900000 or
                    row['T']!=t+899999 or row['T']>=end or int(row['n'])<1):
                continue
            data.append([t,*(float(row[k]) for k in ('o','h','l','c','v'))])
        if len(data)<2:
            return {}
        df=pd.DataFrame(data,columns=['time','open','high','low','close','volume'])
        df.index=pd.to_datetime(df.pop('time'),unit='ms',utc=True)
        if df.index.has_duplicates:
            return {}
        base=clean(df,900,now)
        if not fresh_bar(base,'15m',now):
            return {}
        frames={'15m':base,'30m':half_hours(base)}
        for tf in ('1h','4h'):
            frames[tf]=aggregate_replay(base,900,tf)
        for d in frames.values():
            if d is not None:
                d.attrs['proxy_source']='Hyperliquid '+coin
        return frames
    except (requests.RequestException,ValueError,KeyError,TypeError,AttributeError,OverflowError):
        return {}


def pair_inputs(name,bars,item,now):
    # Select a whole frame. Never take the first candle from a different quote feed.
    frames=dict(bars)
    frames['30m']=half_hours(frames.get('15m'))
    def fresh(tf,d):
        step=pd.Timedelta(seconds=PAIR_FRAMES[tf])
        return (d is not None and len(d)>=2 and step<=now-d.index[-1]<2*step
                and (d.index[-1]-d.index[-2]==step or
                     (tf in ('4h','1d') and adjacent(name,tf,d.index[-2],d.index[-1],d))))
    missing=[tf for tf in PAIR_FRAMES if tf!='1d' and not fresh(tf,frames.get(tf))]
    if (missing and name in PAIR_PROXIES and os.getenv('VC_PAIR_PROXY','1')!='0'
            and not item.get('proxy_source','').startswith(CMC_PREFIX)):
        backup=hl_pattern_feed(PAIR_PROXIES[name],now)
        for tf in missing:
            if fresh(tf,backup.get(tf)):
                frames[tf]=backup[tf]
    item['pattern_sources']={tf:(d.attrs.get('proxy_source') or item.get('timeframe_sources',{}).get(
                '15m' if tf=='30m' else tf,'primary')) if fresh(tf,d) else None
                for tf in PAIR_FRAMES for d in [frames.get(tf)]}
    return frames


def pair_alerts(name,bars,state,now):
    """Read only closed pairs. Never join across missing intraday candles."""
    now=utc(now)
    seen=state.setdefault('pair_last_close',{})
    frames=dict(bars)
    if frames.get('30m') is None:
        frames['30m']=half_hours(bars.get('15m'))
    found=[]
    for tf,seconds in PAIR_FRAMES.items():
        d=frames.get(tf)
        if d is None or len(d)<2:
            continue
        step=pd.Timedelta(seconds=seconds)
        n=d.index.searchsorted(now-step,side='right')
        if n<2:
            continue
        key=name+'|'+tf
        last=seen.get(key)
        newest=d.index[n-1]+step
        if last and utc(last)>=newest:
            continue
        # New installs don't replay old history. A delayed run can catch up
        # missed closes for up to one hour, without spamming stale signals.
        lower=max(utc(last) if last else newest-step,now-pd.Timedelta(hours=1))
        for i in range(max(1,n-5),n):
            t=d.index[i]
            end=t+step
            if end<=lower:
                continue
            if t-d.index[i-1]!=step and not (tf in ('1d','4h') and
                    adjacent(name,tf,d.index[i-1],t,d)):
                continue
            order=mirror_pair(d.iloc[i-1],d.iloc[i])
            if order:
                feed=d.attrs.get('proxy_source','')
                rows=['🔴 出现反转组合 🔴','【品种】'+ASSET_LABELS.get(name,name),
                      '【周期】'+PAIR_LABELS[tf], '【形态】'+order,
                      '【收盘时间】'+nz(end)+' NZ']
                if feed.startswith('Hyperliquid '):
                    rows.append('【代理行情】'+feed)
                found.append(dict(name=name,timeframe=tf,order=order,close_utc=iso(end),
                                  source=feed,text='\n'.join(rows)))
        seen[key]=iso(newest)
    return found


def pair_text(alerts):
    return ('\n\n'.join(x['text'] for x in alerts)+'\n仅提示形态，方向仍需确认。') if alerts else ''


# These experiments never create reportable entries, notifications or orders.
# Each arm has independent occupancy and de-duplication. No overlapping re-entries
# in the same symbol/arm, even when both 1H and 4H qualify in one scan.
ARM_LABELS={'main':'主模拟','paper9':'9分组','no_add':'不加仓','patient':'取消定时减仓和退出',
            'fixed2':'半仓固定2R','no_ma10':'取消MA10限制','trend_neutral':'趋势与突破不计中轨及MA200'}
CONTROL_ARMS=('no_add','patient','fixed2','no_ma10','trend_neutral')


def study_state(state):
    if 'study67' not in state:
        state['study67']=dict(open={},seen={},last_shape={},funnel={},totals={},by_mode={},by_asset={},by_tf={})
    return state['study67']


def study_label(p):
    return ('oanda/' if p.get('proxy_sim') else '')+p['arm']


def track_funnel(state,w,flags):
    """Each trigger can reach each stage once, even across repeated 15m observations."""
    st=study_state(state)
    k=track_key(w)
    stamp=signature(w)
    old=st['last_shape'].get(k)
    if not old or old['id']!=stamp:
        old=st['last_shape'][k]={'id':stamp,'flags':[]}
    key=('oanda/' if w['proxy_source'].startswith('OANDA ') else '')+w['mode']
    counts=st['funnel'].setdefault(key,{})
    for flag in flags:
        if flag and flag not in old['flags']:
            counts[flag]=counts.get(flag,0)+1
            old['flags'].append(flag)


def tally(table,key,p):
    """Net plan R after partial closes, gaps, modeled spread and slippage."""
    row=table.setdefault(key,dict(closed=0,unknown=0,wins=0,losses=0,flat=0,net_r=0.,
        gross_wins_r=0.,gross_losses_r=0.,peak_r=0.,max_drawdown_r=0.,tp1=0,tp2=0,
        gap_stops=0,adds=0,modeled_cost_r=0.,tp1_pct=None,win_pct=None,mean_r=None,payoff=None,profit_factor=None))
    result=p.get('net_r')
    if result is None or not math.isfinite(result):
        row['unknown']+=1
        return
    row['closed']+=1
    row['wins']+=int(result>0)
    row['losses']+=int(result<0)
    row['flat']+=int(result==0)
    row['net_r']+=result
    row['gross_wins_r']+=max(0.,result)
    row['gross_losses_r']+=max(0.,-result)
    row['peak_r']=max(row['peak_r'],row['net_r'])
    row['max_drawdown_r']=max(row['max_drawdown_r'],row['peak_r']-row['net_r'])
    row['modeled_cost_r']+=p.get('realized_cost_r',0.)
    row['tp1']+=int(p['tp1_hit'])
    row['tp1_pct']=round(100*row['tp1']/row['closed'],2) if p['arm']!='fixed2' else None
    row['tp2']+=int(p['tp2_hit'])
    row['gap_stops']+=int(bool(p.get('stop_gap')))
    row['adds']+=p.get('adds',0)
    row['win_pct']=round(100*row['wins']/row['closed'],2)
    row['mean_r']=row['net_r']/row['closed']
    if row['gross_losses_r']>0:
        row['profit_factor']=row['gross_wins_r']/row['gross_losses_r']
        if row['wins']:
            row['payoff']=row['profit_factor']*row['losses']/row['wins']


def settle_study(state,exits):
    """Sort same-scan exits before updating realized drawdowns. No legacy pooling."""
    for p in sorted(exits,key=lambda p:utc(p['ended_utc'])):
        if p.get('study_version')!='6.7' or p.get('study_counted'):
            continue
        key=study_label(p)
        st=study_state(state)
        tally(st['totals'],key,p)
        for group,field in [('by_mode','mode'),('by_asset','name'),('by_tf','timeframe')]:
            tally(st[group].setdefault(key,{}),p[field],p)
        p['study_counted']=True
        # Keep compact complete fills for the last 64 settlements. Older
        # plans stay in cumulative metrics and the versioned report history.
        tape=st.setdefault('recent',[])
        tape.append({k:p[k] for k in (
            'arm','proxy_sim','name','timeframe','proxy_source','mode','direction','signature',
            'score','start','reference_entry','initial_stop','reference_tp1','reference_tp2',
            'fee_floor_bps','spread_at_entry','slip_bps','cost_bps','fills','stop_gap','ended_utc',
            'status','net_r','realized_cost_r','tp1_hit','tp2_hit') if k in p})
        del tape[:-64]


def study_summary(state):
    st=study_state(state)
    return dict(model='6.7',units='每笔按计划总量和最初止损距离计R，回撤只按已平仓净R计算',
                labels=ARM_LABELS,totals=st['totals'],by_mode=st['by_mode'],
                by_asset=st['by_asset'],by_tf=st['by_tf'],funnel=st['funnel'])


def score_without_trend_filters(w):
    alt=dict(w)
    if w['mode'] in ('Trend','Range Breakout'):
        alt['score']=w['score']-w.get('boll_delta',0)-w.get('ma200_delta',0)
        alt['score_parts']=dict(w['score_parts'],boll_mid=0,ma200_15m=0)
        alt.update(boll_delta=0,ma200_delta=0,setup_ready=bool(
            alt['score']>=MIN_SCORE and not w.get('entry_issue') and not w.get('ten_veto')))
    return alt


def comparisons(name,src,bars,q,now,state,out,ctx,ten,lock,block,current,unrestricted):
    """Independent 10+ portfolios. MA10 control alone may ignore the day lock."""
    st=study_state(state)
    if not current and not unrestricted and not st['open']:
        return
    ignore=[dict(w) for w in unrestricted]
    neutral=[score_without_trend_filters(w) for w in unrestricted
             if not lock or w['direction']==lock]
    resolve_conflicts(ignore)
    resolve_conflicts(neutral)
    for arm in CONTROL_ARMS:
        pool=ignore if arm=='no_ma10' else neutral if arm=='trend_neutral' else current
        slot=arm+'|'+name
        p=st['open'].get(slot)
        if p:
            if p['proxy_source']!=src:
                continue
            advance(p,bars,q,now,ctx)
            if arm!='fixed2':
                mixed=any(w.get('conflict') or w['direction']!=p['direction'] for w in pool)
                locked=arm!='no_ma10' and lock and lock!=p['direction']
                review_position(p,bars,q,now,ctx,ten,bool(block or mixed or locked))
            if p.get('ended_utc'):
                out['study_changes'].append(p)
                del st['open'][slot]
            continue
        if block or any(x['name']==name and x['arm']==arm for x in out['study_changes']):
            continue
        for w in sorted(pool,key=lambda w:-w['score']):
            if not w['setup_ready'] or w.get('conflict') or w.get('entry_issue'):
                continue
            key=arm+'|'+track_key(w)
            sig=signature(w)
            if st['seen'].get(key)==sig:
                continue
            p=begin(w,now)
            p.update(arm=arm,study_version='6.7',silent=True)
            st['open'][slot]=p
            st['seen'][key]=sig
            break


def study_exits(out):
    return out['changes']+out['paper_changes']+out['study_changes']


def study_lines(data):
    # Report only when a visible simulation ends. Shadow exits never trigger messages.
    visible=data.get('changes',[])+data.get('paper_changes',[])
    summary=data.get('statistics',{}).get('v67',{})
    totals=summary.get('totals',{})
    lines=[]
    for prefix,title in [('', '模拟复盘'),('oanda/','OANDA 独立复盘')]:
        if not any(p.get('study_version')=='6.7' and study_label(p).startswith('oanda/')==bool(prefix)
                   for p in visible):
            continue
        lines+=['',title+'（V6.7 累计扣费后）']
        for arm in ('main','paper9'):
            row=totals.get(prefix+arm)
            if not row:
                continue
            lines.extend(['',ARM_LABELS[arm],f"【已结束】{row['closed']}笔"])
            if row['closed']:
                payoff='—' if row['payoff'] is None else f"{row['payoff']:.2f}"
                lines.extend([f"【TP1触及】{row['tp1_pct']:.1f}%",f"【净胜率】{row['win_pct']:.1f}%",
                              '【盈亏比】'+payoff,f"【平均】{row['mean_r']:+.2f}R",
                              f"【合计】{row['net_r']:+.2f}R",f"【最大回撤】{row['max_drawdown_r']:.2f}R"])
            if row['unknown']:
                lines.append(f"【无法判定】{row['unknown']}笔")
        for mode,row in summary.get('by_mode',{}).get(prefix+'main',{}).items():
            if row['closed']:
                lines.extend(['','【策略】'+MODES[mode],f"【笔数】{row['closed']}笔",
                              f"【合计】{row['net_r']:+.2f}R"])
        controls=[]
        for arm in CONTROL_ARMS:
            row=totals.get(prefix+arm)
            if row and row['closed']:
                controls.extend(['','【对照】'+ARM_LABELS[arm], f"【笔数】{row['closed']}笔",
                                 f"【合计】{row['net_r']:+.2f}R"])
        if controls:
            lines.extend(['','独立对照',*controls])
    return lines


def empty_output(now,state):
    return dict(version=VERSION,min_score=MIN_SCORE,push_min_score=PUSH_MIN_SCORE,
                scan_utc=iso(now),timezone='UTC',type='public_proxy_research_only',
                cmc_quotes_verified=False,high_quality_signals=[],assets=[],risk_context={},
                watch_candidates=[],research_setups=[],position_alerts=[],double_alerts=[],conflicts=[],
                active_boll={},ended_boll=[],boll_alerts=[],changes=[],contexts={},
                notification_state=state,issues=[],paper_changes=[],study_changes=[],proxy_setups=[],ma200_15m={},ma10_locks={},reversal_alerts=[])


def record_closed(state,p):
    """Compare net outcomes of new plans only, independently of TP1 statistics."""
    group=p.get('score_group')
    if not group or not p.get('ended_utc') or p.get('net_counted'):
        return
    row=state.setdefault('score_groups',{}).setdefault(group,dict(
        closed=0,unknown=0,wins=0,net_r=0.,win_pct=None))
    p['net_counted']=True
    result=p.get('net_r')
    if result is None or not math.isfinite(result):
        row['unknown']+=1
        return
    row['closed']+=1
    row['wins']+=int(result>0)
    row['net_r']+=result
    row['win_pct']=round(100*row['wins']/row['closed'],2)


def observe(w,now,state,out,managed):
    """A 9-point setup is reportable, but cannot reserve a main plan or emit orders."""
    if w.get('conflict'):
        return  # The grouped conflict line is the only notice for either side.
    key=track_key(w)
    sig=signature(w)
    if key in state['tracked'] or state['seen'].get(key)==sig:
        return
    paper=state.setdefault('paper_tracked',{})
    seen=state.setdefault('paper_seen',{})
    if key not in paper and seen.get(key)==sig:
        return
    reason=w.get('entry_issue','')
    if not reason and any(p['name']==w['name'] for p in [*state['tracked'].values(),*out['changes']]):
        reason='已有主计划或本轮刚退出'
    if not reason and key in paper and paper[key]['signature']==sig:
        reason='独立模拟中'
    if not reason and any(p['name']==w['name'] for p in [*paper.values(),*out['paper_changes']]):
        reason='同品种已有独立模拟或本轮刚结束'
    if not reason and not w.get('ten_veto') and w.get('reference_entry') is not None:
        p=begin(w,now,managed=managed)
        p.update(paper_only=True,arm='paper9',study_version='6.7',
                 score_group='oanda_score_9' if p.get('proxy_sim') else 'score_9')
        track_funnel(state,w,['paper9'])
        paper[key]=p
        seen[key]=sig
        reason='独立模拟中'
    watching=state.setdefault('paper_watching',{})
    token=sig+'|'+reason
    status='持续观察' if watching.get(key)==token else '新增观察'
    watching[key]=token
    out['watch_candidates'].append(dict(w,setup_ready=False,paper_only=True,
                                         status=status,entry_issue=reason or '待确认'))


def process(name,src,bars,now,state,out,quote_fn,only=None,live=False,seeds=None,ten=None,exit_only=False):
    prefix=name+'|'+src
    out.setdefault('tp1_alerts',[])
    out.setdefault('blocks',[])
    old={k:v for k,v in state['tracked'].items() if k.startswith(prefix+'|')}
    paper_old={k:v for k,v in state.get('paper_tracked',{}).items() if k.startswith(prefix+'|')}
    controls=any(p['name']==name and p['proxy_source']==src for p in study_state(state)['open'].values())
    if seeds is None:
        seeds=evaluate(name,bars,now=now,only=only)[0]
    need_quote=bool(seeds or old or paper_old or controls or '1d' in bars or '15m' in bars)
    q=quote_fn() if need_quote else None
    if live:
        now=utc()
    if q and (q.get('source',src)!=src or not quote_ok(q,now) or entry_spread(q) is None):
        q=None
    if q and src.startswith('OANDA ') and (q.get('tradeable') is not True or q.get('source')!=src
            or q.get('bid') is None or q.get('ask') is None
            or not float(q['bid'])<=float(q['price'])<=float(q['ask'])):
        q=None
    short=bars.get('15m')
    last_close=short.index[-1]+pd.Timedelta(minutes=15) if short is not None and len(short) else None
    verified=quote_ok(q,now,last_close)
    if need_quote and not verified and not exit_only:
        out['issues'].append(name+' 报价未核实')
    if live and not exit_only:
        out.setdefault('quote_status',{})[name]=dict(source=src,verified=verified,
            quote_utc=q.get('utc') if q else None,complete=coherent_bars(bars,src,now))
    ma200=ma200_snapshot(bars,q,now)
    if '15m' in bars and not exit_only:
        out['ma200_15m'][name]=dict(source=src,**ma200) if ma200 else None
    lock=None if exit_only else check_ma10(state,out,name,src,bars,q,now,live,verified)
    ctx=trend_context(bars,now,state['contexts'].get(prefix))
    state['contexts'][prefix]=ctx
    out['contexts'][prefix]=ctx
    if live and not exit_only and out.get('price_scoring',True):
        for tf in ('1h','4h'):
            feature=price_features(name,tf,bars.get(tf),now)
            if feature.get('burst'):
                out.setdefault('volume_events',[]).append(dict(name=name,source=src,timeframe=tf,
                    bonus_direction='Buy' if feature['burst']=='down' else 'Sell',**feature))
    managed=out.get('managed',True)
    block='成本配置待核实' if out.get('config_hold') else block_event(name,now,out.get('calendar',{}))
    if exit_only:
        block='仅跟踪旧来源'
    if block and not exit_only and block not in out['blocks']:
        out['blocks'].append(block)
    if live and not exit_only and not out['ma10_checks'][name]['verified']:
        # Local to this asset. Existing stops, exits and paper trades still update.
        block=block or 'MA10 同源数据待核实'
    if ten is None:
        ten=ten_at(name,bars.get('15m'),now) if (seeds or old or paper_old or controls) and not block else TEN_UNKNOWN
    ctx['ten_day']=ten
    current=[]
    unrestricted=[]
    features={}
    costs=out.get('costs_by_asset',{}).get(name,{})
    if block:
        for seed in seeds:
            track_funnel(state,dict(seed,name=name,proxy_source=src),['shapes','paused'])
    for seed in (() if block else seeds):
        w=dict(seed,name=name,proxy_source=src)
        if w['timeframe'] not in ('1h','4h'):
            continue
        w['slip_bps']=costs.get('slip_bps',0.)
        rate(w,q,bars,ctx,now,costs.get('fee_floor_bps',out.get('cost_bps',5.)))
        overlay(w,ten)
        if out.get('price_scoring',True) and w.get('reference_entry') is not None:
            tf=w['timeframe']
            if tf not in features:
                features[tf]=price_features(name,tf,bars.get(tf),now)
            price_adjust(w,features[tf])
        adjust_ma200(w,ma200)
        w['ma10_direction']=lock
        locked=lock and w['direction']!=lock
        flags=['shapes']
        if w.get('reference_entry') is not None:
            flags.append('priced')
        if w['score']>=PUSH_MIN_SCORE:
            flags.append('scored_9_plus')
        if w['score']>=MIN_SCORE:
            flags.append('scored_10_plus')
        if w.get('entry_issue'):
            flags.extend(w['entry_issue'].split('，'))
        if locked:
            flags.append('ma10_filtered')
            out.setdefault('ma10_filtered',[]).append(dict(w,setup_ready=False,entry_issue='日线MA10方向限制'))
        track_funnel(state,w,flags)
        if highest_stage(w)<CONFLICT_FLOOR:
            continue
        if w['mode']=='BOLL Reversal':
            frame=bars[w['timeframe']]
            buy=w['direction']=='Buy'
            edge=float(frame.low.iloc[-2] if buy else frame.high.iloc[-2])
            subset=[d.iloc[d.index.searchsorted(utc(w['trigger_utc'])):] for d in bars.values()]
            if any(len(d) and (d.low.min()<edge if buy else d.high.max()>edge) for d in subset):
                continue
            if (w['reference_entry']<edge if buy else w['reference_entry']>edge):
                continue
        unrestricted.append(dict(w))
        if not locked:
            current.append(w)
    out['conflicts'].extend(resolve_conflicts(current))
    for w in current:
        if w.get('conflict') or w['setup_ready']:
            track_funnel(state,w,['conflict' if w.get('conflict') else 'eligible_10_plus'])
    hold=block or (live and (not verified or not coherent_bars(bars,src,now)))
    if managed:
        comparisons(name,src,bars,q,now,state,out,ctx,ten,lock,hold,current,unrestricted)
    for key,p in [*old.items(),*paper_old.items()]:
        offset=len(p.get('fills',[]))
        advance(p,bars,q,now,ctx)
        mixed=any(w.get('conflict') or w['direction']!=p['direction'] for w in current)
        review_position(p,bars,q,now,ctx,ten,bool(hold or mixed or (lock and p['direction']!=lock)))
        record_closed(state,p)
        if p.get('paper_only'):
            if p.get('ended_utc'):
                out['paper_changes'].append(p)
                del state['paper_tracked'][key]
            continue  # No manual TP1, size or stop messages for the comparison group.
        scale_alerts(p,out,offset)
        collect_tp1(p,out,now)
        if not p.get('proxy_sim'):
            count_result(state,p)
        if p.get('ended_utc'):
            out['changes'].append(p)
            del state['tracked'][key]
    if block:
        return
    if managed:
        # One plan per instrument, even when several timeframes/feeds qualify.
        current.sort(key=lambda w:(w['setup_ready'],w['score']),reverse=True)
    for w in current:
        if w['score']<MIN_SCORE:
            out.setdefault('score_filtered',[]).append(w)
            if w['score']>=PUSH_MIN_SCORE:
                observe(w,now,state,out,managed)
            continue
        key=track_key(w)
        sig=signature(w)
        if key in state['tracked']:
            if w.get('conflict'):
                state['tracked'][key].update(weak=True,status='多空冲突')
            continue
        if state['seen'].get(key)==sig:
            continue
        if any(p['name']==name and p['proxy_source']==src and p['direction']!=w['direction']
               for p in state['tracked'].values()):
            w.update(setup_ready=False,entry_issue='已有反方向跟踪，未确认反转')
        if w.get('conflict'):
            w['entry_issue']='同周期多空冲突'
        if managed and w['setup_ready'] and any(
                x['name']==name for x in [*state['tracked'].values(),*out['changes']]):
            w.update(setup_ready=False,entry_issue='已有计划或本轮刚退出，不重复开仓')
        if w['setup_ready']:
            p=begin(w,now,managed=managed)
            p.update(arm='main',study_version='6.7',
                     score_group='oanda_score_10_plus' if p.get('proxy_sim') else 'score_10_plus')
            track_funnel(state,w,['main'])
            state['tracked'][key]=p
            state['seen'][key]=sig
            state['watching'].pop(key,None)
            out['proxy_setups' if p.get('proxy_sim') else 'research_setups'].append(w)
        else:
            token=sig+'|'+w.get('entry_issue','')
            w['status']='持续观察' if state['watching'].get(key)==token else '新增观察'
            state['watching'][key]=token
            out['watch_candidates'].append(w)


def finalize(out):
    state=out['notification_state']
    stamp=utc(out['scan_utc']).timestamp()
    # Never recreate a lock from saved state when this scan has not verified it.
    for name,direction in list(out['ma10_locks'].items()):
        check=out.get('ma10_checks',{}).get(name,{})
        rec=state.get('ma10_days',{}).get(name,{})
        if not (check.get('verified') and rec.get('source')==check['source']
                and check.get('direction')==direction==rec.get('direction')
                and rec['start']<=stamp<rec['until']):
            del out['ma10_locks'][name]
            if check:
                check.update(verified=False,direction=None)
    state['active_boll']=out['active_boll']
    state['issue_keys']=sorted(set(out['issues']))
    settle_study(state,study_exits(out))
    out['statistics']=statistics(state['totals'])
    out['statistics']['v67']=study_summary(state)
    out['statistics']['score_groups']=copy.deepcopy(state.get('score_groups',{}))
    out['tracked']=list(state['tracked'].values())
    out['watch_candidates'].sort(key=lambda w:-w['score'])
    out['research_setups'].sort(key=lambda w:-w['score'])
    out['proxy_setups'].sort(key=lambda w:-w['score'])
    return out


def source_options(name,symbol,default):
    """Priority applies to an entire instrument. Never splice different products."""
    cmc=cmc_connection()[0].get(name)
    if cmc:
        yield 'cmc',cmc,CMC_PREFIX+cmc
    cfd=(OANDA_INDEX|OANDA_COMMODITIES).get(name)
    if cfd and os.getenv('OANDA_API_TOKEN') and os.getenv('OANDA_ACCOUNT_ID'):
        yield 'cfd',cfd,'OANDA '+cfd+' cfd proxy'
    if name in INDEX_FUTURES:
        for x in [INDEX_FUTURES[name],*INDEX_EXTRA_FUTURES[name]]:
            yield 'futures',x,'Yahoo Finance '+x+' futures proxy'
        yield 'cash',symbol,'Yahoo Finance '+symbol+' cash proxy'
        for x in INDEX_ETFS[name]:
            yield 'etf',x,'Yahoo Finance '+x+' etf proxy'
        suffix={'US NDAQ 100 - Cash':'NDX','Germany 40 - Cash':'DAX','Hong Kong 50 - Cash':'HSI'}[name]
        ticker=os.getenv('TWELVE_DATA_'+suffix+'_SYMBOL')
        if ticker and os.getenv('TWELVE_DATA_API_KEY'):
            yield 'twelve',ticker,'Twelve Data '+ticker+' twelve proxy'
    elif symbol:
        yield 'futures',symbol,default
    else:
        yield 'spot','BTC-USD' if 'Bitcoin' in name else 'ETH-USD',default


def fetch_asset(name,symbol,source,preferred=None):
    item=dict(name=name,proxy_source=preferred or source,currency='USD' if symbol is None else None,
              timeframes={},candle_close_utc={},last_complete_candle_utc=None,errors={},metrics={},
              watch=None,source_attempts={},timeframe_sources={})
    attempts=item['source_attempts']
    best=None
    bars={}
    budget=time.monotonic()+45
    periods={'15m':'1mo','1h':'6mo','1d':'6mo'}
    for kind,ticker,label in source_options(name,symbol,source):
        if preferred and label!=preferred:
            continue
        if best is not None and time.monotonic()>budget:
            break
        frames={}
        errors={}
        meta=attempts[label]={}
        q=None
        if kind=='cmc':
            q=cmc_quote(name,label)
            if not q:
                meta.update(errors={'quote':'MT4 bid/ask unavailable or stale'},quote_ok=False)
                continue
        for tf in (SECONDS if kind in ('cmc','cfd') else TF):
            if tf!='15m' and time.monotonic()>budget and not preferred:
                errors[tf]='provider time budget'
                break
            if kind=='cmc':
                df,err=cmc_candles(name,ticker,tf,q)
            elif kind=='cfd':
                df,err=oanda_index(name,tf)
            elif kind=='twelve':
                df,err=twelve_index(name,tf)
            elif kind=='spot':
                if tf=='1d' and coinbase_day_offset():
                    df,err=coinbase_days(frames.get('1h'),coinbase_day_offset(),utc())
                else:
                    df,err=coinbase(ticker,TF[tf])
            else:
                df,err=yahoo(ticker,tf,periods[tf])
            if err:
                errors[tf]=err
            if df is None or df.empty:
                if tf=='15m' and not preferred and kind!='spot':
                    break
                continue
            df.attrs.update(proxy_source=label,futures=kind=='futures',etf=kind=='etf')
            frames[tf]=df
        if kind=='spot' and '1h' in frames and coinbase_day_offset():
            # Preserve the existing H1/H4 history window for other strategies.
            h=frames['1h']
            frames['1h']=h.loc[h.index>=utc().floor('h')-pd.Timedelta(hours=600)]
        now=utc()
        method='native'
        if kind!='cmc' and session_status(name,label,frames.get('4h'),'4h',now)!='可用':
            agg=aggregate_4h(frames.get('1h'),name)
            original=frames.get('4h')
            if agg is not None and (original is None or
                    session_status(name,label,agg,'4h',now)=='可用' or
                    (len(original)<60 and len(agg)>=60)):
                frames['4h']=agg
                method='four consecutive H1'
                errors.pop('4h',None)
            elif original is None:
                method='missing'
                errors['4h']='no complete 4h bars'
        meta.update(errors=errors,bars={tf:len(d) for tf,d in frames.items()},h4=method)
        valid={t for t in SECONDS if session_status(name,label,frames.get(t),t,now)=='可用'}
        meta['fresh']=[t for t in SECONDS if t in valid]
        full=len(valid)==len(SECONDS)
        # Validate the price before selecting a source. Stale prices can't authorize a plan.
        if kind!='cmc' and frames and (full or preferred or '15m' in valid):
            if kind=='cfd':
                q,error=oanda_quote(label)
                if error:
                    errors['quote']=error
            else:
                q=latest_quote(name,symbol,label)
        now=utc()
        valid_q=bool(q and q.get('source')==label and '15m' in valid and
                     quote_ok(q,now,frames['15m'].index[-1]+pd.Timedelta(minutes=15)))
        if kind=='cfd':
            valid_q=checked_cfd(name,label,frames,q,now)
        meta['quote_ok']=valid_q
        ready=full and valid_q and kind not in ('etf','twelve')
        if kind=='cmc' and not ready and not preferred:
            # No trading or fallback assembled from fragments of a CMC feed.
            continue
        rank=(ready,full and valid_q,full,valid_q,len(valid),len(frames))
        if best is None or rank>best:
            best=rank
            bars=frames
            item.update(proxy_source=label,errors=errors,h4_method=method,_quote=q)
        if ready or preferred:
            break
    label=item['proxy_source']
    if '1d' in bars and 'd1_offset_hours' in bars['1d'].attrs:
        item['d1_offset_hours']=bars['1d'].attrs['d1_offset_hours']
    for tf in SECONDS:
        item['timeframes'][tf]=tf in bars
        if tf in bars:
            item['timeframe_sources'][tf]=label
            item['metrics'][tf]=metrics(bars[tf])
            closed=iso(bars[tf].index[-1]+pd.Timedelta(seconds=SECONDS[tf]))
            item['candle_close_utc'][tf]=closed
            if not item['last_complete_candle_utc'] or closed>item['last_complete_candle_utc']:
                item['last_complete_candle_utc']=closed
    return item,bars



# Independent, single-scan ideas. This module never reads the scored candidates,
# MA10 locks, simulation state or performance. It also never sends orders.
IDEA_MIN_RR = 2.0


def independent_setup(name,src,bars,q,costs):
    """One limit idea on completed candles, in the feed's price units.

    Reflect prices for shorts so that favourable moves always increase the
    working price. Only use the observed quote to check reachability and costs.
    """
    d,h,f=(bars[tf] for tf in ('15m','1h','4h'))
    m=d.iloc[-1]
    h1,h4=h.iloc[-1],f.iloc[-1]
    atr=float(m['_atr'])
    if not math.isfinite(atr) or atr<=0:
        return None
    sign=1 if h1.close>h1['_ema20'] else -1
    trend=[h1.close-h1['_ema20'],h1['_ema20']-h1['_ema50'],
           h1['_ema20']-h['_ema20'].iloc[-4],h4.close-h4['_ema20'],
           h4['_ema20']-f['_ema20'].iloc[-4]]
    if not all(math.isfinite(x) and sign*x>0 for x in trend):
        return None

    highs,lows=(d.high,d.low) if sign==1 else (-d.low,-d.high)
    hi,lo=float(highs.iloc[-1]),float(lows.iloc[-1])
    close,opening,avg=sign*float(m.close),sign*float(m.open),sign*float(m['_ema20'])
    # A directional close in the top 40% of its range, no spike chasing.
    if not (0<hi-lo<=2.2*atr and close-opening>=.2*atr and
            close>=hi-.40*(hi-lo) and close>avg):
        return None
    ceiling=float(highs.iloc[-17:-1].max())
    base=float(lows.iloc[-17:-1].min())
    pad=.15*atr
    if close>=ceiling+.05*atr:
        # Wait at the broken 4-hour channel edge. Project part of its width.
        method='breakout'
        entry=ceiling+.04*atr
        stop=min(lo-.20*atr,entry-.85*atr)
        target=entry+min(.8*(ceiling-base),4.5*atr)
    else:
        # Pullback and recovery at EMA20. Take profit before the prior extreme.
        tests=lows.iloc[-3:]-sign*d['_ema20'].iloc[-3:]
        if tests.min()>.20*atr or tests.min() < -1.2*atr or close<=sign*d.close.iloc[-2]:
            return None
        method='pullback'
        entry=(close+avg)/2
        stop=min(float(lows.iloc[-3:].min())-.20*atr,entry-.85*atr)
        target=min(ceiling-pad,entry+4.5*atr)

    # Confirmed hourly pivots only. No projected move through a nearby obstacle.
    levels=(h.high if sign==1 else -h.low).iloc[-48:]
    peaks=levels[(levels==levels.rolling(5,center=True).max()) & (levels>close)]
    if len(peaks):
        target=min(target,float(peaks.min())-pad)
    digits=3 if name=='Silver - Cash' or (name=='Crude Oil West Texas - Cash'
                and src.startswith(('OANDA ',CMC_PREFIX))) else 2
    entry,stop,target=[round(float(x),digits) for x in (entry,stop,target)]
    current=sign*float(q['price'])
    # These are reference limit levels. Never suggest chasing through a target,
    # entering after invalidation, or a limit already marketable at the quote.
    touch=sign*float(q.get('ask' if sign==1 else 'bid',q['price']))
    if not (stop<entry<min(touch,current) and max(touch,current,close)<target
            and .03*atr<=current-entry<=.9*atr and abs(current-close)<=.6*atr
            and .70*atr<=entry-stop<=2*atr and
            all(math.isfinite(p) and sign*p>0 for p in (entry,stop,target))):
        return None
    spread=entry_spread(q)
    if spread is None:
        return None
    cost=round_trip(sign*entry,spread,costs['fee_floor_bps'],costs['slip_bps'])
    risk=entry-stop+cost
    reward=target-entry-cost
    if not (math.isfinite(cost) and cost>=0 and reward>=IDEA_MIN_RR*risk):
        return None
    closed=d.index[-1]+pd.Timedelta(minutes=15)
    return dict(name=name,proxy_source=src,direction='Buy' if sign==1 else 'Sell',
                method=method,reference_entry=sign*entry,reference_stop=sign*stop,
                reference_target=sign*target,price_digits=digits,
                cost_points=cost,risk_points=risk,reward_points=reward,risk_reward=reward/risk,
                quote_utc=iso(q['utc']),quote_price=float(q['price']),
                trigger_close_utc=iso(closed),valid_until_utc=iso(closed+pd.Timedelta(minutes=15)))


def independent_feed_ok(name,src,bars,q,now):
    """Check only the timeframes used here, including freshness at scan end."""
    if (' etf ' in src or ' twelve ' in src or not q or q.get('source')!=src
            or q.get('tradeable') is False or entry_spread(q) is None):
        return False
    for tf in ('15m','1h','4h'):
        d=bars.get(tf)
        if (d is None or len(d)<60 or d.attrs.get('proxy_source')!=src or not fresh_bar(d,tf,now)
                or not d.index.is_monotonic_increasing or not d.index.is_unique):
            return False
    d=bars['15m']
    close=d.index[-1]+pd.Timedelta(minutes=15)
    # A missing bar in the 16-candle channel can create a false breakout.
    steps=d.index[-17:].to_series().diff().iloc[1:]
    if (not quote_ok(q,now,close) or now>=close+pd.Timedelta(minutes=14)
            or not steps.eq(pd.Timedelta(minutes=15)).all()):
        return False
    if src.startswith('OANDA '):
        ticker=(OANDA_COMMODITIES|OANDA_INDEX).get(name)
        if not ticker or src!='OANDA '+ticker+' cfd proxy' or q.get('tradeable') is not True:
            return False
    if src.startswith(('OANDA ',CMC_PREFIX)):
        return (q.get('bid') is not None and q.get('ask') is not None
                and float(q['bid'])<=float(q['price'])<=float(q['ask']))
    return True


def autonomous_review(feeds,now,book,models):
    """Rank valid ideas by net reward per unit of net risk, stable in watchlist order."""
    result={'plan':None,'checks':{},'qualified':0,'paused':False}
    if not models or not book.get('ok'):
        result['paused']=True
        return result
    for name,src,bars,q in feeds:
        checks=result['checks']
        try:
            if name not in models or block_event(name,now,book):
                checks[name]='暂停新增'
                continue
            if not independent_feed_ok(name,src,bars,q,now):
                checks[name]='行情不适用'
                continue
            expiry=bars['15m'].index[-1]+pd.Timedelta(minutes=30)
            # Do not issue a limit that would remain valid into a news blackout.
            if block_event(name,expiry,book) or any(
                    w['cc'] in market_codes(name) and now<w['start']<=expiry for w in windows(book)):
                checks[name]='入场时段与暂停窗口重叠'
                continue
            plan=independent_setup(name,src,bars,q,models[name])
            if plan is None:
                checks[name]='形态、入场距离或净回报不符合'
                continue
            checks[name]='符合'
            result['qualified']+=1
            if result['plan'] is None or plan['risk_reward']>result['plan']['risk_reward']:
                result['plan']=plan
        except (KeyError,IndexError,TypeError,AttributeError,ValueError,ArithmeticError) as exc:
            # A bad input for one idea must never interrupt existing trade alerts.
            checks[name]='无法计算 '+type(exc).__name__
    result['paused']=bool(feeds) and all(v=='暂停新增' for v in result['checks'].values())
    return result


def scan(previous=None):
    cmc_connection.cache_clear()
    now=utc()
    state=new_state(previous)
    if not state['started_utc']:
        state['started_utc']=iso(now)
    out=empty_output(now,state)
    symbols,status=cmc_connection()
    if status!='disabled':
        out['cmc_mt4']={'status':status,'mapped':list(symbols)}
    out['tp1_alerts']=[]
    try:
        floor,slip=os.getenv('VC_COST_BPS'),os.getenv('VC_SLIPPAGE_BPS')
        out['costs_by_asset']={n:cost_model(n,floor,slip) for n,_,_ in ASSETS}
        out['cost_bps']=float(floor) if floor is not None else None
    except (ValueError,OverflowError):
        out.update(cost_bps=None,costs_by_asset={},config_hold=True)
        out['issues'].append('成本或滑点配置无效，新计划暂缓，已有计划继续跟踪')
    out['price_scoring']=os.environ.get('VC_PRICE_SCORE','1')!='0'
    out['ten_day_enabled']=os.environ.get('VC_TEN_DAY','1')!='0'
    out['calendar']=planned_calendar(get_calendar(state,now),now)
    if not out['calendar']['ok']:
        out['issues'].append('重大事件日历未核实，新信号暂缓')
    if previous and previous.get('schema')!=6:
        out['issues'].append('已开启V6独立跟踪，旧版未记录首次入场的预警不纳入统计')
    # Stop reporting retired symbols without closing or fabricating trade results.
    keep={a[0] for a in ASSETS}
    for key,p in list(state['tracked'].items()):
        if p.get('name') not in keep:
            state.setdefault('retired_plans',{})[key]=state['tracked'].pop(key)
    for old_key in list(state.get('totals',{})):
        if old_key.split('|')[0] not in keep:
            state.setdefault('retired_totals',{})[old_key]=state['totals'].pop(old_key)
    for section in ('contexts','watching','seen','active_boll','paper_tracked','paper_seen','paper_watching'):
        state[section]={k:v for k,v in state.get(section,{}).items() if k.split('|')[0] in keep}
    study=study_state(state)
    study['open']={k:v for k,v in study['open'].items() if v.get('name') in keep}
    idea_feeds=[]
    for name,symbol,default in ASSETS:
        pinned=next((p['proxy_source'] for p in state['tracked'].values() if p['name']==name),None)
        try:
            item,bars=(fetch_asset(name,symbol,default,preferred=pinned) if pinned
                       else fetch_asset(name,symbol,default))
        except Exception as exc:
            item=dict(name=name,timeframes={},timeframe_sources={},metrics={},errors={'fetch':type(exc).__name__})
            bars={}
        primary=item.get('proxy_source',pinned or default)
        quotes={primary:item.pop('_quote')} if '_quote' in item else {}
        pattern_time=utc()
        inputs=pair_inputs(name,bars,item,pattern_time)
        out['reversal_alerts'].extend(pair_alerts(name,inputs,state,pattern_time))
        bars={t:prepare(d) for t,d in bars.items()}
        groups={}
        for t,d in bars.items():
            src=item['timeframe_sources'].get(t,default)
            groups.setdefault(src,{})[t]=d
        primary_sources=set(groups) or {primary}
        for old in [*state['tracked'].values(),*state['paper_tracked'].values(),*study['open'].values()]:
            src=old['proxy_source']
            if old['name']!=name or src in groups:
                continue
            groups[src]={}
            if src not in primary_sources:
                # A comparison never changes the live choice of instrument.
                try:
                    alt,history=fetch_asset(name,symbol,default,preferred=src)
                    quotes[src]=alt.get('_quote')
                    groups[src]={t:prepare(d) for t,d in history.items() if d.attrs.get('proxy_source')==src}
                except Exception:
                    quotes[src]=None
        item['session_status']={t:session_status(name,default,bars.get(t),t) for t in SECONDS}
        unavailable=[t for t,status in item['session_status'].items() if status!='可用']
        if unavailable:
            out['issues'].append(name+' '+','.join(unavailable))
        offset=len(out['watch_candidates'])
        for src,subset in sorted(groups.items(),key=lambda kv:(kv[0] not in primary_sources,'1d' not in kv[1])):
            def get_quote():
                if src not in quotes:
                    quotes[src]=latest_quote(name,symbol,src) if subset else None
                return quotes[src]
            old_feed=src not in primary_sources
            process(name,src,subset,utc(),state,out,get_quote,live=True,exit_only=old_feed,
                    seeds=[] if old_feed else None,ten=None if out['ten_day_enabled'] else TEN_OFF)
        watches=out['watch_candidates'][offset:]
        item['watch']=watches[0] if watches else None
        ready=out.get('quote_status',{}).get(name,{})
        ma10_ok=out.get('ma10_checks',{}).get(name,{}).get('verified',False)
        item['eligibility']=('行情待核实' if unavailable or not ready.get('complete') or not ready.get('verified') or not ma10_ok
                else 'OANDA独立模拟' if primary.startswith('OANDA ')
                else '仅观察' if ' etf ' in primary or ' twelve ' in primary
                else '主模拟')
        if item['eligibility']=='行情待核实':
            item['screen_reason']='行情不完整、过期或休市'
        elif item['eligibility']=='仅观察':
            item['screen_reason']='仅观察'
        elif out.get('config_hold') or block_event(name,utc(),out['calendar']):
            item['screen_reason']='新增暂停'
        elif any(w['name']==name for w in out['research_setups']+out['proxy_setups']):
            item['screen_reason']='新增模拟'
        elif any(w['name']==name for w in out.get('ma10_filtered',[]) if w['score']>=PUSH_MIN_SCORE):
            item['screen_reason']='日线方向限制'
        else:
            item['screen_reason']='观察中' if watches else '无达标新候选'
        # No extra network request. Never pass 30m into process() or the score gates.
        src15=item.get('timeframe_sources',{}).get('15m')
        if src15 and item['session_status'].get('15m')=='可用':
            half=report_half_hour(bars.get('15m'),src15,utc())
            if half:
                item['display_30m']=half
        out['assets'].append(item)
        idea_feeds.append((name,primary,groups.get(primary,{}),quotes.get(primary)))
    finished=utc()
    out['scan_utc']=iso(finished)
    out['autonomous']=autonomous_review(idea_feeds,finished,out['calendar'],out['costs_by_asset'])
    out['news_alerts']=news_alerts(out['calendar'],state,finished)
    # An event may expire while the other instruments are downloading.
    out['blocks']=[b for b in out.get('blocks',[]) if ' ｜ 暂停新增至 ' not in b or
                   any(e['stage']=='暂停新入场' and e['title'] in b and nz(e['until_utc'])+' NZ（含）' in b
                       for e in out['news_alerts'])]
    return finalize(out)


def format_price(v,name):
    if v is None or not np.isfinite(v):
        return '—'
    return format(v,'.5f' if name=='NZD/USD' else '.2f')


def level_line(plan,label='参考入场'):
    """Use the active stop for an existing plan, and the scored stop for a watch."""
    values=[plan.get('reference_entry'),plan.get('active_stop',plan.get('reference_stop')),
            plan.get('reference_tp1'),plan.get('reference_tp2')]
    prices=[format_price(v,plan['name']) if v is not None and v>0 and math.isfinite(v)
            else '待核实' for v in values]
    return '\n'.join((f'【{label}】{prices[0]}',f'【止损】SL {prices[1]}',
                      f'【止盈一】TP1 {prices[2]}',f'【止盈二】TP2 {prices[3]}'))


def side_cn(direction):
    return {'Buy':'🟢 多','Sell':'🔴 空','Flat':'震荡'}.get(direction,'待定')


ASSET_LABELS = {
    'US NDAQ 100 - Cash':'纳指', 'Gold - Cash':'黄金', 'Silver - Cash':'白银',
    'Bitcoin (USD)':'比特币', 'Ethereum (USD)':'以太坊', 'Germany 40 - Cash':'德指',
    'Hong Kong 50 - Cash':'恒生', 'Crude Oil West Texas - Cash':'WTI原油',
}
BIAS_ICONS = {'纳指':'🔵','黄金':'🟡','白银':'⚪','比特币':'🟠',
              '以太坊':'🟣','德指':'🇩🇪','恒生':'🇭🇰','WTI原油':'🛢️'}
TF_LABELS = {'15m':'15分钟','1h':'1H','4h':'4H','1d':'日线'}
DISPLAY_PERIODS = {'15m':'15分钟','30m':'30分钟','1h':'1小时','4h':'4小时','1d':'日线'}


def issue_summary(issues):
    """Short quote and bar labels only. Operational alerts are handled separately."""
    data,other=[],[]
    for issue in dict.fromkeys(issues):
        if issue.startswith('已开启V6独立跟踪，'):
            continue  # Keep the migration notice in latest.json.
        for name,label in ASSET_LABELS.items():
            if not issue.startswith(name+' '):
                continue
            detail=issue[len(name)+1:]
            frames=detail.split(',')
            if detail=='报价未核实':
                data.append(label+'报价')
            elif all(tf in TF_LABELS for tf in frames):
                data.append(label+('/'.join(TF_LABELS[t] for t in frames) if set(frames)!=set(SECONDS) else '全部周期'))
            else:
                other.append(issue)
            break
        else:
            other.append(issue)
    return data,other


def event_lines(data):
    """Render stored news windows in Auckland time without re-running the alert logic."""
    day=nz(data['scan_utc'])[:5]
    sections={}
    active=[]
    for ev in data.get('news_alerts',[]):
        if ev.get('stage')=='今日已过保护时段' or (ev.get('until_utc') and utc(ev['until_utc'])<utc(data['scan_utc'])):
            continue
        if not all(key in ev for key in ('stage','title','scope','event_utc','pause_utc','until_utc')):
            sections.setdefault('',[]).append(ev['text'])
            continue
        stage=ev['stage']
        at,start,stop=[nz(ev[k]) for k in ('event_utc','pause_utc','until_utc')]
        if stage in ('提前预警','补发预警'):
            heading='⚠️ '+stage
        else:
            heading='⚠️ 今日重大事件' if at[:5]==day else '⚠️ 跨日重大事件'
        rows=sections.setdefault(heading,[])
        title=ev['title']
        cc=ev.get('id','').split('|')[0]
        if cc and (cc!='USD' or not title.startswith(('美国','FOMC'))):
            title=cc+' '+title
        when=at[6:] if at[:5]==day else at
        if start[:5]==stop[:5]:
            period=(start[6:] if start[:5]==day else start)+'–'+stop[6:]
        else:
            period=start+'–'+stop
        if stage=='暂停新入场':
            marker='⛔ 已暂停新入场'
            active.append(ev)
        else:
            marker='🔴 暂停新入场'
        if rows:
            rows.append('')
        rows.extend(['【事件】'+title, '【公布时间】'+when+' NZ',
                     '【影响范围】'+ev['scope'],marker, '【暂停时段】'+period+'（含）'])
    lines=[]
    for heading,rows in sections.items():
        lines.append('')
        if heading:
            lines.append(heading)
        lines.extend(rows)
    return lines,active


def position_lines(w,alerts):
    """Always prefix sizes with simulated/plan context. Do not imply a broker fill."""
    if not is_scaled(w):
        return []
    fmt=lambda x: format_price(x,w['name'])
    pct=f"{w['remaining']*100:.1f}".removesuffix('.0')+'%'
    rows=[]
    if w['status']=='新增':
        rows.append('模拟试仓 3/6（计划量的50%）')
    else:
        rows.extend([f"【模拟余仓】{pct}",f"【模拟均价】{fmt(w['avg_entry'])}"])
    own=[a for a in alerts if a['id'].startswith(track_key(w)+'|'+w['start']+'|')]
    for a in own:
        if a['kind']=='add':
            rows.extend(['➕ '+a['reason'],'【模拟加仓价】'+fmt(a['price']),'仅限已有前笔，先核对并收紧SL'])
        else:
            rows.extend(['🔻 '+a['reason'],'【模拟减仓价】'+fmt(a['price']),'停止加仓'])
    lock=w.get('volume_lock')
    if lock:
        tf=DISPLAY_PERIODS.get(lock['timeframe'],lock['timeframe'])
        rows.extend([f"⚠️ {tf}巨量 {lock['ratio']:.1f}倍",'禁止加仓',f"【最迟清仓】{nz(w['until'])} NZ"])
        if not lock['processed']:
            rows.append('巨量减仓待核价，请手动核对')
    elif w['cut'] and not any(a['kind']=='reduce' for a in own):
        rows.append('已减仓，禁止补仓')
    elif 'volume_checked' in w and not w['volume_checked'] and not w['tp1_hit']:
        rows.append('量能待核实，暂停加仓')
    if not w['tp1_hit'] and not w['proven'] and w['status']=='行情待核实':
        rows.append('无法核实减仓或退出条件，请检查实际持仓')
    return rows


def bias_frames(item,data):
    """Display only current, closed bars from this scan's own quoted feed."""
    name=item['name']
    sources=item.get('timeframe_sources',{})
    src=sources.get('4h')
    quote=data.get('quote_status',{}).get(name)
    if (not src or name+' 报价未核实' in data.get('issues',[])
            or (quote is not None and (not quote.get('verified') or quote.get('source')!=src))):
        return {}
    ctx=data.get('contexts',{}).get(name+'|'+src,{})
    now=utc(data['scan_utc'])
    frames={}
    for tf,seconds in SECONDS.items():
        if sources.get(tf)!=src or item.get('session_status',{}).get(tf)!='可用':
            continue
        stamp=item.get('candle_close_utc',{}).get(tf)
        direction=ctx.get('frames',{}).get(tf)
        if not stamp or direction not in ('Buy','Sell','Flat'):
            continue
        try:
            if 0<=(now-utc(stamp)).total_seconds()<seconds:
                frames[tf]=direction
        except (ValueError,TypeError,OverflowError):
            continue
    half=item.get('display_30m') or {}
    if '15m' in frames and half.get('source')==src and half.get('direction') in ('Buy','Sell','Flat'):
        try:
            if half.get('close_utc') and utc(half['close_utc'])==now.floor('30min'):
                frames['30m']=half['direction']
        except (TypeError,ValueError,OverflowError):
            pass
    return frames


def market_bias(item,data,frames=None):
    """A trend summary is context only. Never infer a trade from a score."""
    if frames is None:
        frames=bias_frames(item,data)
    failed=('待核实','')
    four,day,hour,short=(frames.get(t) for t in ('4h','1d','1h','15m'))
    if not four or not (day or hour):
        return failed
    name=item['name']
    src=item['timeframe_sources']['4h']
    ctx=data.get('contexts',{}).get(name+'|'+src,{})
    if any(c.get('name')==name and c.get('proxy_source')==src
           for c in data.get('conflicts',[])):
        return '待确认','多空冲突'
    if ctx.get('status')=='原趋势减弱，反转待确认':
        return '待确认','反转未确认'
    sides=('Buy','Sell')
    if four in sides and day in sides and day!=four:
        return '待确认','4H与日线相反'
    if four=='Flat':
        return ('震荡','') if 'Flat' in (hour,day) else ('待确认','4H不明确')
    if not (four==day or (day not in sides and four==hour)):
        return ('待确认','周期分歧') if hour and day else failed
    if ctx.get('direction')!=four or four not in sides:
        return '待确认',''
    tags=[]
    if not day:
        tags.append('仅1H确认')
    if hour in sides and hour!=four:
        tags.append('1H逆向')
    elif short in sides and short!=four:
        tags.append('15分反弹' if four=='Sell' else '15分回调')
    return ('偏多' if four=='Buy' else '偏空'),'，'.join(tags)


def direction_rows(frames):
    labels={'Buy':'🟢偏多','Sell':'🔴偏空','Flat':'⚪中立'}
    return [text+' '+labels[frames[tf]] for tf,text in DISPLAY_PERIODS.items()
            if frames.get(tf) in labels]


def bias_lines(data,shown):
    """One closed timeframe per line. Do not restate the trend in a second summary."""
    rows=[]
    seen=set(shown)
    for item in data.get('assets',[]):
        name=item.get('name')
        if name not in ASSET_LABELS or name in seen:
            continue
        seen.add(name)
        frames=bias_frames(item,data)
        kind,note=market_bias(item,data,frames)
        if kind=='待核实':
            continue
        label=ASSET_LABELS[name]
        if note=='多空冲突':
            rows.extend(['','⚠️ '+label+'（多空冲突）'])
            continue
        rows.extend(['',BIAS_ICONS.get(label,'▪️')+' '+label])
        limit={'Buy':'🔒 仅做多','Sell':'🔒 仅做空'}.get(data.get('ma10_locks',{}).get(name))
        if limit:
            rows.append(limit)
        rows.extend(direction_rows(frames))
    return ['','🧭 方向参考（已收盘K线，仅观察）',*rows] if rows else []


def moving_average_lines(data,only=None):
    rows=[]
    limits=data.get('ma10_locks',{})
    checks=data.get('ma10_checks',{})
    snapshots=data.get('ma200_15m',{})
    for name in dict.fromkeys([*limits,*snapshots,*checks]):
        if only is not None and name!=only:
            continue
        check=checks.get(name,{})
        if check and not check['verified']:
            continue
        body=[]
        if name in limits:
            phase=check.get('phase')
            above=limits[name]=='Buy'
            restriction='仅做多' if above else '仅做空'
            if phase in (2,3):
                restriction+=f'（第{phase}个交易日）'
            body.extend(['🔒 '+restriction,'【依据】日线收盘确认'+('上破' if above else '跌破')+' MA10'])
        elif check.get('source_changed'):
            body.extend(['【MA10】无方向限制','已按新来源重算'])
        elif check.get('session_changed'):
            body.extend(['【MA10】无方向限制','已按新日线收盘时间重算'])
        if check.get('verified') and body:
            feed=check['source'].removesuffix(' proxy').removesuffix(' cfd')
            body.append('【日线来源】'+feed)
            if check.get('d1_offset_hours'):
                body.append(f"【合成日线】UTC{check['d1_offset_hours']:+d}")
            body.extend(['【收盘时间】'+nz(check['close_utc'])+' NZ',
                         f"【日线收盘】{check['close']:,.2f}",f"【MA10】{check['ma10']:,.2f}"])
        snap=snapshots.get(name)
        if snap and snap['buy_delta']:
            side='低于' if snap['pct']<0 else '高于'
            body.extend([f'⚠️ 当前价格{side}15分钟 MA200 超过2%',f"【偏离】{snap['pct']:+.3f}%"])
        if body:
            if rows:
                rows.append('')
            rows.extend(['【品种】'+ASSET_LABELS.get(name,name),*body])
    return rows


def plan_rows(w, data, watch=False):
    """Only render fields already computed by the strategy or its simulation."""
    tf=DISPLAY_PERIODS.get(w['timeframe'],w['timeframe'])
    rows=['【周期】'+tf,'【方向】'+side_cn(w['direction'])]
    if not watch and w['score']<MIN_SCORE:
        return ['旧计划跟踪',*rows,'【策略】'+MODES[w['mode']]]
    rows.extend([f"【评分】{w['score']:g}/{w.get('score_max',10)}分",'【策略】'+MODES[w['mode']]])
    if w.get('proxy_sim') and not watch:
        rows.append('【类型】OANDA 独立模拟')
    if w.get('double_price_exempt'):
        rows.append('中轨和MA200不计分')
    if w.get('ten_delta')==2:
        rows.append('十日回踩')
    if w.get('burst_delta'):
        rows.append('放量反向+1')
    if w.get('ma200_delta'):
        rows.append(f"{'初始' if w.get('start') else ''}MA200{w['ma200_delta']:+d}")
    if not watch and data.get('ma10_locks',{}).get(w['name']) not in (None,w['direction']):
        rows.append('仅管理原仓，禁止加仓')
    return rows



def autonomous_lines(data,paused=False):
    section=['💡 自主推荐']
    review=data.get('autonomous',{})
    plan=review.get('plan')
    if paused or review.get('paused'):
        return section+['本轮暂停推荐。']
    if not plan or not (utc(plan['trigger_close_utc'])<=utc(data['scan_utc'])<utc(plan['valid_until_utc'])):
        return section+['本轮观望。']
    name=plan['name']
    label=ASSET_LABELS.get(name,name)
    src=plan['proxy_source']
    feed=('Coinbase 现货' if src.startswith('Coinbase ') else
          'OANDA 参考' if src.startswith('OANDA ') else
          'Yahoo 期货参考' if src.startswith('Yahoo ') and 'futures' in src else
          'Yahoo 指数参考' if src.startswith('Yahoo ') else src)
    buy=plan['direction']=='Buy'
    if plan['method']=='breakout':
        action='突破后等回踩' if buy else '跌破后等反抽'
    else:
        action='回踩 EMA20 企稳' if buy else '反抽 EMA20 受阻'
    def price(field):
        return format(plan[field],f",.{plan['price_digits']}f")
    section.extend([BIAS_ICONS.get(label,'▪️')+' '+label+'（'+feed+'）',
                    '【方向】'+('🟢 做多' if buy else '🔴 做空'),
                    '【依据】1小时、4小时同向',
                    '【入场条件】15分钟'+action,
                    '【入场价】'+price('reference_entry')+'（限价）',
                    '【出场目标】'+price('reference_target'),
                    '【止损】'+price('reference_stop'),
                    f"【风险回报比】1:{plan['risk_reward']:.2f}（已计预估成本）",
                    '【入场截止】'+nz(plan['valid_until_utc'])+' NZ',
                    '仅供模拟，未成交到期作废。'])
    if data.get('ma10_locks',{}).get(name) not in (None,plan['direction']):
        section.append('⚠️ 与主计划 MA10 限制方向相反。')
    if any(p['name']==name and p['direction']!=plan['direction'] for p in data.get('tracked',[])):
        section.append('⚠️ 与跟踪中的主计划反向，不自动反手。')
    return section


def report(data,previous=None):
    """Compact push text. The full state, statistics and diagnostics stay in JSON."""
    lines=['📊 胜利循环 '+VERSION, nz(data['scan_utc'])+' 新西兰时间']
    for notice in data.get('tp1_alerts',[]):
        lines.extend(['',notice['text']])
    pairs=[x for x in data.get('reversal_alerts',[]) if x.get('telegram')!='sent']
    if pairs:
        lines.extend(['',pair_text(pairs)])
    news,active=event_lines(data)
    lines.extend(news)

    _,alerts=issue_summary(data.get('issues',[]))
    blocks=list(dict.fromkeys(data.get('blocks',[])))
    all_paused=any(e['scope']=='全部8个品种' for e in active)
    if data.get('calendar',{}).get('ok') is False:
        all_paused=True
        if '重大事件日历未核实，暂停新计划' not in blocks:
            blocks.append('重大事件日历未核实，暂停新计划')
    if data.get('config_hold') and '成本配置待核实' not in blocks:
        blocks.append('成本配置待核实')
    for reason in blocks:
        # Events are rendered exclusively from their unexpired windows.
        if ' ｜ 暂停新增至 ' in reason:
            continue
        if reason=='重大事件日历未核实，暂停新计划':
            alerts=[a for a in alerts if a!='重大事件日历未核实，新信号暂缓']
        if reason=='成本配置待核实':
            reason='成本配置无效，暂停新计划'
            alerts=[a for a in alerts if not a.startswith(('VC_COST_BPS 无效','成本或滑点配置无效'))]
        if '暂停新计划' in reason:
            all_paused=True
        lines.append('⏸ '+reason)
    if data.get('price_scoring') is False:
        alerts.append('中轨及放量反向评分已关闭')
    if data.get('ten_day_enabled') is False:
        alerts.append('十日评分已关闭')
    for message in alerts:
        lines.append('⚠️ '+message)
    reminders=moving_average_lines(data)
    if reminders:
        lines.extend(['',*reminders])

    lines.extend(['',f'【推送门槛】≥{PUSH_MIN_SCORE}分',f'【主计划】≥{MIN_SCORE}分'])
    # Keep feed metadata in latest.json, MA10 evidence and individual trade details.
    lines.extend(['',*autonomous_lines(data,all_paused)])
    buckets={}
    def emit(w,*rows):
        section=buckets.setdefault((w['name'],w['proxy_source']),[])
        if section:
            section.append('')
        section.extend(rows)
    for w in data.get('changes',[]):
        reason=w['status']
        outcome=[]
        if w.get('tp1_hit') and reason not in ('TP1','TP2'):
            outcome.append('此前已到TP1')
        if is_scaled(w):
            if w.get('missing_fill'):
                outcome.append('请立即核对实际持仓')
            elif reason=='已过期':
                reason='到期清仓'
            if w.get('exit_price') is not None:
                outcome.append('【模拟退出价】'+format_price(w['exit_price'],w['name']))
        if w.get('stop_gap'):
            reason=reason.replace('回到成本线','越过移动止损')
            outcome.extend(['【越过止损】SL '+format_price(w['stop_gap']['stop'],w['name']),
                            '按首个可见价模拟'])
        if w.get('net_r') is not None:
            outcome.append(f"【净结果】{w['net_r']:+.2f}R")
        emit(w,'【状态】结束','【结果】'+reason,*outcome,*plan_rows(w,data),level_line(w,'原入场'))
    for w in data.get('tracked',[]):
        mark='余仓跟踪' if w['status']=='TP1首次触及' else w['status']
        extra=position_lines(w,data.get('position_alerts',[]))
        if w.get('tp1_hit') and 'TP1' not in mark and mark!='余仓跟踪':
            extra.insert(0,'TP1后余仓')
        emit(w,'【状态】'+mark,*plan_rows(w,data),level_line(w),*extra)
    # A continuing observation uses the saved fill and adjusted stop, not a
    # fresh hypothetical entry every time a new quote arrives.
    paper=data.get('notification_state',{}).get('paper_tracked',{})
    covered={track_key(p) for p in data.get('tracked',[])+data.get('changes',[])}
    for w in data.get('watch_candidates',[]):
        if all_paused or w['setup_ready'] or w.get('conflict') or w['score']<PUSH_MIN_SCORE:
            continue
        key=track_key(w)
        p=paper.get(key) if w.get('paper_only') else None
        matched=p and p.get('signature')==signature(w)
        reason=w.get('entry_issue') or '待确认'
        info=['【说明】'+reason]
        if matched:
            covered.add(key)
            if p.get('tp1_hit'):
                info.append('TP1已触及')
        emit(w,'👀 '+w['status'],*plan_rows(w,data,watch=True),*info,
             level_line(p if matched else w))
    for p in [*paper.values(),*data.get('paper_changes',[])]:
        if track_key(p) in covered:
            continue
        ended=bool(p.get('ended_utc'))
        mark='独立模拟结束' if ended else '独立模拟跟踪'
        info=['【状态】'+p['status']]
        if not ended and p.get('tp1_hit') and 'TP1' not in p['status']:
            info.append('TP1已触及')
        if not ended and data.get('ma10_locks',{}).get(p['name']) not in (None,p['direction']):
            info.append('仅管理原模拟，禁止加仓')
        if ended and p.get('stop_gap'):
            info.extend(['跳过止损','【首个可见价】'+format_price(p['exit_price'],p['name'])])
        if ended and p.get('net_r') is not None:
            info.append(f"【净结果】{p['net_r']:+.2f}R")
        emit(p,'👀 '+mark,*plan_rows(p,data,watch=True),*info,
             level_line(p,'原入场' if ended else '参考入场'))
    for c in data.get('conflicts',[]):
        parts=[]
        for direction,values in c['sides'].items():
            for x in values:
                if x['score']>=PUSH_MIN_SCORE:
                    parts.extend(['','【方向】'+side_cn(direction),'【策略】'+MODES[x['mode']],
                                  f"【评分】{x['score']:g}分",level_line(dict(x,name=c['name']))])
        if parts and not all_paused:
            emit(c,'⚖️ 多空冲突，仅观察','【周期】'+DISPLAY_PERIODS.get(c['timeframe'],c['timeframe']),*parts)
    by_name={a['name']:a for a in data.get('assets',[]) if a.get('name')}
    if buckets and not all_paused and data.get('autonomous',{}).get('plan'):
        lines.extend(['','📋 评分信号与跟踪'])
    for (name,source),rows in buckets.items():
        label=ASSET_LABELS.get(name,name)
        lines.extend(['','📌 '+label,'【行情】'+source,*rows])
        # Older plans can use a different feed. Never borrow directions from that new feed.
        item=by_name.get(name)
        if item and item.get('timeframe_sources',{}).get('4h')==source:
            frames=bias_frames(item,data)
            kind,note=market_bias(item,data,frames)
            if kind!='待核实' and note!='多空冲突':
                lines.extend(['【已收盘K线】',*direction_rows(frames)])
    if buckets:
        lines.append('')
    if any(is_scaled(w) for w in data.get('tracked',[])+data.get('changes',[])):
        lines.extend(['仅模拟提醒，实际仓位与止损需手动核对。','CMC 成交价及费用未核实。'])
    elif any(src.startswith(CMC_PREFIX) for _,src in buckets):
        lines.append('MT4 按 Bid 估算，实际成交价及费用需自行核对。')
    elif buckets:
        lines.append('参考价来自代理行情，未核实 CMC 成交价及费用。')
    if not buckets:
        lines.append('')
        if not all_paused and data.get('autonomous',{}).get('plan'):
            lines.append('原评分系统本轮无新增计划。')
        elif not all_paused and data.get('assets') and all(a.get('eligibility')=='仅观察' for a in data['assets']):
            lines.append('本轮只有观察行情，未建立模拟计划。')
        elif not all_paused and any(a.get('screen_reason')=='行情不完整、过期或休市' for a in data.get('assets',[])):
            lines.append('本轮未产生新计划。')
        else:
            lines.append('本轮暂停新增信号。' if all_paused else '原评分系统暂无符合条件的交易机会。')
    lines.extend(bias_lines(data,{name for name,_ in buckets}))
    lines.extend(study_lines(data))
    return '\n'.join(lines)+'\n'


def as_json(value):
    def cast(v):
        if isinstance(v,np.generic):
            return v.item()
        raise TypeError(type(v).__name__)
    return json.dumps(value,ensure_ascii=False,allow_nan=False,indent=2,default=cast)+'\n'


def write_atomic(path,text):
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',dir=path.parent,encoding='utf-8',delete=False) as f:
        temp=Path(f.name)
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    try:
        os.replace(temp,path)
    finally:
        temp.unlink(missing_ok=True)


def load_state(path):
    path=Path(path)
    if not path.exists():
        return {}
    try:
        obj=json.loads(path.read_text(encoding='utf-8'))
        state=obj['notification_state']
        if not isinstance(state,dict) or state.get('schema') not in (None,6):
            raise ValueError('无法识别的状态版本')
        if state.get('schema')==6:
            for k in ('tracked','active_boll','seen','contexts','totals','watching'):
                if not isinstance(state.get(k),dict):
                    raise ValueError('旧状态不完整')
        return state
    except (KeyError,ValueError,TypeError) as e:
        raise ValueError('无法读取历史状态。请检查 '+str(path)+'，原文件已保留。') from e


def demo_tp1():
    """Example only. No I/O or broker access."""
    now=utc()
    w=dict(name='Gold - Cash',proxy_source='DEMO',timeframe='1h',direction='Sell',
           mode='Trend',score=MIN_SCORE,reference_entry=3500.,reference_stop=3510.,
           reference_tp1=3490.,reference_tp2=3480.,trigger_utc=iso(now))
    p=begin(w,now-pd.Timedelta(minutes=15))
    out={'tp1_alerts':[]}
    touch(p,3489.,3499.,now,3498.,3492.)
    collect_tp1(p,out,now)
    return '演示数据，不是当前行情\n'+out['tp1_alerts'][0]['text']


# Keep the optional direct channel usable with just scanner.py installed.
def telegram_payload(chat_id, text):
    """Telegram entity positions are UTF-16 code units within each message."""
    payload = {'chat_id': chat_id, 'text': text}
    bold = [
        {'type': 'bold', 'offset': len(text[:m.start(1)].encode('utf-16-le')) // 2,
         'length': len(m.group(1).encode('utf-16-le')) // 2}
        for m in re.finditer(r'(?m)^🔴 (出现反转组合) 🔴(?=\r?$)', text)
    ]
    if bold:
        payload['entities'] = bold
    return payload


def post_notice(text):
    """Opt-in second channel. Never include the token or HTTP body in reports."""
    token=os.environ.get('TELEGRAM_BOT_TOKEN','').strip()
    cid=os.environ.get('TELEGRAM_CHAT_ID','').strip()
    if not token or not cid:
        return 'missing_settings'
    try:
        response=requests.post('https://api.telegram.org/bot'+token+'/sendMessage',
                               json=telegram_payload(cid,text),timeout=8,allow_redirects=False)
        if response.status_code==200 and response.json().get('ok') is True:
            return 'sent'
        return 'rejected'
    except (requests.RequestException,ValueError,AttributeError):
        return 'unverified'


def run(folder=Path('reports')):
    folder=Path(folder)
    path=folder/'latest.json'
    previous=load_state(path)
    data=scan(previous)
    state=data['notification_state']
    extra=os.getenv('VC_TP1_TELEGRAM','0')=='1'
    alerts=data.get('tp1_alerts',[])
    # Persist the report before the optional direct send. The standard report
    # remains the primary delivery route. Don't automatically replay stale advice.
    def tp1_message(event):
        return '\n'.join([event['text'],*moving_average_lines(data,event['name'])])
    alert_text='\n\n'.join(tp1_message(x) for x in alerts)
    message=report(data,previous)
    payload=as_json(data)
    write_atomic(folder/'news_alerts.md','\n\n'.join(e['text'] for e in data.get('news_alerts',[])))
    write_atomic(folder/'tp1_alerts.md',alert_text+'\n' if alert_text else '')
    pairs=data.get('reversal_alerts',[])
    pattern_message=pair_text(pairs)
    write_atomic(folder/'reversal_alerts.md',pattern_message+'\n' if pairs else '')
    write_atomic(folder/'latest.md',message)
    write_atomic(path,payload)
    if pairs and os.getenv('VC_REVERSAL_TELEGRAM','1')!='0':
        # A single compact message for all fresh patterns, with fallback to
        # latest.md when the direct Telegram configuration is unavailable.
        status=post_notice(pattern_message)
        for event in pairs:
            event['telegram']=status
        if status=='sent':
            message=report(data,previous)
            write_atomic(folder/'latest.md',message)
        write_atomic(path,as_json(data))
    if extra and alerts:
        for event in alerts:
            result=post_notice(tp1_message(event))
            event['telegram']=result
            if result!='sent':
                data['issues'].append('TP1独立推送未确认，请查本轮报告')
        state['issue_keys']=sorted(set(data['issues']))
        message=report(data,previous)
        write_atomic(folder/'latest.md',message)
        write_atomic(path,as_json(data))
    print(message)


def read_candles(file,interval):
    d=pd.read_csv(file)
    d.columns=d.columns.str.lower().str.strip()
    if not set(('time','open','high','low','close')).issubset(d):
        raise ValueError('CSV 至少包含 time,open,high,low,close')
    ts=d.pop('time')
    if pd.api.types.is_numeric_dtype(ts):
        d.index=pd.to_datetime(ts,unit='ms' if ts.max()>1e11 else 's',utc=True)
    else:
        d.index=pd.to_datetime(ts,utc=True)
    if d.index.has_duplicates or d.index.hasnans or not d.index.is_monotonic_increasing:
        raise ValueError('时间须升序、唯一、非空')
    if 'volume' not in d:
        d['volume']=np.nan
    valid=clean(d,SECONDS[interval])
    if valid is None or len(valid)<61 or len(valid)!=len(d):
        raise ValueError('至少61根有效已收盘K线，不接受未完成、缺失或异常价格')
    spacing=valid.index.to_series().diff().dropna().dt.total_seconds()
    if (spacing<SECONDS[interval]).any():
        raise ValueError('间隔小于所选周期，请检查 --interval 与时区')
    return valid[['open','high','low','close','volume']]


def aggregate_replay(frame,seconds,target,offset=0):
    n=SECONDS[target]//seconds
    freq=str(SECONDS[target])+'s'
    groups=frame.resample(freq,origin='epoch',offset=pd.Timedelta(hours=-offset))
    higher=groups.agg({'open':'first','high':'max','low':'min','close':'last'})
    higher['volume']=groups.volume.sum(min_count=n)
    higher=higher.loc[groups.size()==n]
    return higher


def summary_stats(rows,key):
    values=[x[key] for x in rows if x.get(key) is not None]
    return dict(known=len(values),excluded=len(rows)-len(values),net_wins=sum(v>0 for v in values),
                win_pct=round(100*sum(v>0 for v in values)/len(values),2) if values else None,
                mean_r=round(float(np.mean(values)),4) if values else None)


def backtest(frame,name,source='CSV',cost_bps=None,start=None,calendar=None,ten_enabled=True,
             price_scoring=True,managed=True,slippage_bps=None,comparison_ledger=None):
    """Replay closed 15m candles; compare independent, non-overlapping portfolios."""
    costs=cost_model(name,cost_bps,slippage_bps)
    if source.startswith(('OANDA ',CMC_PREFIX)):
        raise ValueError('单价CSV无法验证券商买卖价，请使用明确的历史代理标签')
    if len(frame)<61 or any((x.value//10**9)%900 for x in frame.index):
        raise ValueError('请提供对齐到15分钟的已收盘K线')
    if name in US_STOCKS and 'futures' not in source.lower():
        raise ValueError('此回放器适用于连续行情。请勿用美股现金时段填补隔夜行情。')
    frame=frame.copy(deep=False)
    frame.attrs.update(proxy_source=source,futures='futures' in source.lower())
    frames={'15m':prepare(frame)}
    for t in ('1h','4h','1d'):
        offset=(coinbase_day_offset() if t=='1d' and source.startswith('Coinbase ')
                and name in (CMC_CODES['BTC'],CMC_CODES['ETH']) else 0)
        h=aggregate_replay(frame,900,t,offset)
        h.attrs.update(frame.attrs)
        if offset:
            h.attrs['d1_offset_hours']=offset
        frames[t]=prepare(h)
    state=new_state()
    cal=calendar if calendar is not None else {'skip_history':True}
    if not cal.get('skip_history') and not cal.get('ok'):
        raise ValueError('事件日历无效')
    ledger=[]
    features=ten_tape(name,frame) if ten_enabled else {}
    counts=Counter()
    prev={}
    positions={t:data.index.searchsorted(frame.index-pd.Timedelta(seconds=SECONDS[t]),side='right')
               for t,data in frames.items()}
    start_at=max(60,frame.index.searchsorted(utc(start))) if start is not None else 60
    if start_at>=len(frame):
        raise ValueError('起始时间超出数据末尾')
    # Setup geometry is constant until the next hourly close. Re-score and
    # re-check the 15m entry, cost and quote on every observation.
    seeds=[]
    cache={}
    blocked=0
    for i in range(start_at,len(frame)):
        now=frame.index[i]
        k=positions['1h'][i]
        recalc=(k!=prev.get('1h') or positions['4h'][i]!=prev.get('4h')
                or positions['1d'][i]!=prev.get('1d'))
        if not recalc and not seeds and not state['tracked'] and not state.get('paper_tracked') and not study_state(state)['open']:
            continue
        for t,data in frames.items():
            n=int(positions[t][i])
            if n!=prev.get(t):
                if n:
                    cache[t]=data.iloc[max(0,n-200):n]
                prev[t]=n
        if recalc:
            seeds=evaluate(name,cache,now=now)[0] if positions['1d'][i]>=60 else []
        q=dict(price=float(frame.open.iloc[i]),utc=iso(now),source=source,delayed=False)
        out=empty_output(now,state)
        out.update(calendar=cal,costs_by_asset={name:costs},price_scoring=price_scoring,managed=managed)
        ten=features.get(int(now.timestamp()),TEN_UNKNOWN) if ten_enabled else TEN_OFF
        process(name,source,cache,now,state,out,lambda:q,seeds=seeds,ten=ten)
        counts[f'below_{MIN_SCORE}']+=len(out.get('score_filtered',[]))
        counts[f'below_{PUSH_MIN_SCORE}']+=sum(w['score']<PUSH_MIN_SCORE for w in out.get('score_filtered',[]))
        counts['ma10_blocked']+=len(out.get('ma10_filtered',[]))
        for w in out['watch_candidates']:
            if w.get('ten_veto'):
                counts['veto_observations']+=1
        for w in out['research_setups']:
            counts['delta_'+str(w.get('ten_delta',0))]+=1
            counts['boll_'+str(w.get('boll_delta',0))]+=1
            counts['burst_'+str(w.get('burst_delta',0))]+=1
            counts['ma200_'+str(w.get('ma200_delta',0))]+=1
        if out.get('blocks'):
            blocked+=1
        ledger.extend(out['changes'])
        if out['changes'] or out['paper_changes'] or out['study_changes']:
            settle_study(state,study_exits(out))
            if comparison_ledger is not None:
                comparison_ledger.extend(out['study_changes']+out['paper_changes'])
    end=frame.index[-1]+pd.Timedelta(minutes=15)
    pending=Counter()
    for section in (state['tracked'],state.get('paper_tracked',{}),study_state(state)['open']):
        for p in section.values():
            advance(p,frames,None,end,{})
            if p.get('ended_utc'):
                record_closed(state,p)
                settle_study(state,[p])
            else:
                pending[study_label(p)]+=1
                p['status']='样本末未决'
            if section is state['tracked']:
                ledger.append(p)
            elif comparison_ledger is not None:
                comparison_ledger.append(p)
    v67=study_summary(state)
    stats=dict(name=name,source=source,profile=profile(name),bars=len(frame),min_score=MIN_SCORE,
               push_min_score=PUSH_MIN_SCORE,score_groups=state.get('score_groups',{}),
               position_model=PLAN64 if managed else 'split61',pending=dict(pending),v67=v67,
               position_actions=dict(Counter(f['kind'] for r in ledger for f in r.get('fills',[]))),
               volume_locks=sum(bool(r.get('volume_lock')) for r in ledger),
               ten_day_enabled=ten_enabled,price_scoring=price_scoring,score_counts=dict(counts),
               start=iso(frame.index[start_at]),end_exclusive=iso(end),**costs,
               cost_bps=costs['fee_floor_bps']+2*costs['slip_bps'],
               calendar='not supplied' if cal.get('skip_history') else 'local',blocked_checks=blocked,
               signals=len(ledger),tp1=sum(p['tp1_hit'] for p in ledger),tp2=sum(p['tp2_hit'] for p in ledger),
               exits=dict(Counter(p['status'] for p in ledger)),overall=summary_stats(ledger,'net_r'),by_group={})
    for k in sorted(set(group_id(p) for p in ledger)):
        stats['by_group'][k]=summary_stats([p for p in ledger if group_id(p)==k],'net_r')
    return stats,sorted(ledger,key=lambda x:x['start'])


def main():
    parser=argparse.ArgumentParser(description=f'胜利循环 {VERSION} ｜ 研究与提醒，不交易')
    parser.add_argument('--backtest',metavar='CSV',help='15m历史回放，主模拟与对照各自独立跟踪')
    parser.add_argument('--legacy-exit',action='store_true',help='回测专用，按 V6.3.2 原仓位和退出方式独立回放')
    parser.add_argument('--no-price-score',action='store_true',help='回测时关闭中轨和放量反向加分，分数门槛不变')
    parser.add_argument('--no-ten-day',action='store_true',help='回测时停用十日评分，用于对照')
    parser.add_argument('--name',default='CSV')
    parser.add_argument('--source',default='CSV')
    parser.add_argument('--cost-bps',type=float,help='历史回放往返成本下限，基点')
    parser.add_argument('--slippage-bps',type=float,help='历史回放单边滑点，基点')
    parser.add_argument('--events',help='回测专用的历史经济事件 JSON')
    parser.add_argument('--start',help='回测起点 UTC，文件可在起点之前包含预热数据')
    parser.add_argument('--output',type=Path)
    parser.add_argument('--demo-tp1',action='store_true',help='本地演示，不读写报告，不发消息')
    args=parser.parse_args()
    if args.demo_tp1:
        print(demo_tp1())
        return
    if not args.backtest:
        if args.cost_bps is not None or args.slippage_bps is not None:
            parser.error('扫描时用 VC_COST_BPS 和 VC_SLIPPAGE_BPS 设置成本及滑点')
        if args.legacy_exit:parser.error('--legacy-exit 仅用于回测')
        if args.no_price_score:parser.error('--no-price-score 仅用于回测')
        if args.no_ten_day:parser.error('--no-ten-day 仅用于回测')
        run(args.output or Path('reports'))
        return
    if '|' in args.name+args.source:
        parser.error('品种和数据源不得包含 |')
    folder=args.output or Path('backtests')
    frame=read_candles(args.backtest,'15m')
    comparisons_log=[]
    stats,ledger=backtest(frame,args.name,args.source,args.cost_bps,args.start,
                          local_book(args.events) if args.events else None,ten_enabled=not args.no_ten_day,price_scoring=not args.no_price_score,
                          managed=not args.legacy_exit,slippage_bps=args.slippage_bps,comparison_ledger=comparisons_log)
    write_atomic(folder/'comparisons.json',as_json(comparisons_log))
    write_atomic(folder/'signals.json',as_json(ledger))
    write_atomic(folder/'summary.json',as_json(stats))
    print(as_json({k:v for k,v in stats.items() if k!='by_group'}))


if __name__=='__main__':
    main()


