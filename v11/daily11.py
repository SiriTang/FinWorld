"""FinWorld V1.1. Daily ETF ETL, data health, research report and guarded frozen replay.
Market data is sourced only from supplied/collected provider archives. No synthetic fallback.
"""
from __future__ import annotations
import argparse, csv, datetime as dt, hashlib, io, json, math, os, re, sqlite3, statistics, subprocess, shutil, sys, time, uuid, zipfile
from pathlib import Path
from contextlib import closing, contextmanager
import pandas as pd
from store import normalize, ingest, CN, now
from collector.collect_etf import FUNDS
from platform10 import Workspace, frozen, filehash

ROOT=Path(__file__).resolve().parent
START='2026-12-16'
HISTEND='2026-12-15'
CUTOFF='2026-12-16'
CODES=tuple(FUNDS)
LIMITS={'absolute_raw_move':.05,'annualized_raw_volatility':.30,'portfolio_single_position_weight':.40,'calendar_age_days':3}
def today(): return dt.datetime.now(CN).date()
def day(v): return dt.date.fromisoformat(str(v)).isoformat()
def yesterday():return (today()-dt.timedelta(days=1)).isoformat()
def require(ok,msg):
    if not ok:raise ValueError(msg)
def sha_bytes(b):return hashlib.sha256(b).hexdigest()
def json_write(path,obj):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
    os.replace(tmp,path)
def ro(db):
    c=sqlite3.connect(Path(db).resolve().as_uri()+'?mode=ro',uri=True,timeout=30);c.row_factory=sqlite3.Row;return c
def days_from_frame(frame,col):
    require(col in frame,'calendar column missing: '+col)
    d=pd.to_datetime(frame[col],errors='coerce')
    require(d.notna().all() and len(d)>0,'invalid/empty calendar')
    out=d.dt.strftime('%Y-%m-%d').tolist()
    require(len(out)==len(set(out)),'duplicate calendar days')
    return sorted(out)
def collect(root,end=None,provider=None,pause=.6):
    """Cumulative provider archive; preserve failures, no insertion here."""
    root=Path(root);root.mkdir(parents=True,exist_ok=True);end=day(end or yesterday())
    require(START<=end<=yesterday(),'invalid collection range')
    if provider is None:
        import akshare as provider
    records=[];parts={}
    def record(path,api,kwargs,calendar=False,price=False):
        try:
            f=getattr(provider,api)(**kwargs)
            if not isinstance(f,pd.DataFrame) or f.empty:raise ValueError('empty response; not evidence of absence')
            if calendar:
                days=days_from_frame(f,'trade_date')
                require(days[0]<=START and days[-1]>=end,'calendar coverage incomplete')
                f=pd.DataFrame({'trade_date':days})
            if price:
                col=next((c for c in ('date','日期','交易日期') if c in f),None)
                require(col is not None,'date missing')
                dates=pd.to_datetime(f[col],errors='coerce');require(dates.notna().all(),'invalid date')
                f=f.loc[dates.between(pd.Timestamp(START),pd.Timestamp(end))].copy()
                require(not f.empty,'no completed bars in requested range')
            b=f.to_csv(index=False).encode('utf-8-sig')
            parts[path]=b;records.append({'file':path,'source':api,'status':'ok','rows':len(f),'sha256':sha_bytes(b)})
            print('OK',path,len(f),flush=True);return True
        except Exception as exc:
            records.append({'file':path,'source':api,'status':'failed','error':type(exc).__name__+': '+str(exc)[:260]})
            print('FAILED',path,type(exc).__name__,flush=True);return False
    if not record('calendar.csv','tool_trade_date_hist_sina',{},calendar=True):
        # Without a session calendar, no atomic daily update is eligible.
        pass
    else:
        cal=pd.read_csv(io.BytesIO(parts['calendar.csv']))
        has=any(START<=str(d)<=end for d in cal['trade_date'])
        if has:
            for c in CODES:
                s=('sh' if c.startswith('5') else 'sz')+c
                if not record(f'raw/{c}.csv','fund_etf_hist_sina',{'symbol':s},price=True):
                    record(f'raw/{c}.csv','fund_etf_hist_em',{'symbol':c,'period':'daily','start_date':START.replace('-',''),'end_date':end.replace('-',''),'adjust':''},price=True)
                record(f'dividend_cumulative/{c}.csv','fund_etf_dividend_sina',{'symbol':s})
                if pause:time.sleep(pause)
    m={'version':'V1.1','type':'daily_increment','start':START,'end':end,'captured_at':now(),'watchlist':FUNDS,'provider':'AKShare','akshare':str(getattr(provider,'__version__','unknown')),'records':records,
       'note':'Raw provider quotes; cumulative from 2026-12-16; calendar from Sina via AKShare, not independently authenticated. Failed dividend call is not evidence of no event.'}
    target=root/('FinWorld_ETF_DAILY_'+dt.datetime.now(CN).strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:8]+'.zip')
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED) as z:
        for n,b in parts.items():z.writestr(n,b)
        z.writestr('manifest.json',json.dumps(m,ensure_ascii=False))
    return target

def validate(archive):
    """Validate trusted local provider ZIP before touching warehouse. No path extraction."""
    archive=Path(archive);require(archive.is_file() and archive.stat().st_size<=60_000_000,'missing/oversized archive')
    with zipfile.ZipFile(archive) as z:
        names=z.namelist()
        allowed={'manifest.json','calendar.csv'}|{f'{g}/{c}.csv' for g in ('raw','dividend_cumulative') for c in CODES}
        require(len(names)==len(set(names)) and set(names)<=allowed and 'manifest.json' in names,'unexpected/duplicate archive members')
        require(sum(i.file_size for i in z.infolist())<=150_000_000,'archive expanded size limit')
        m=json.loads(z.read('manifest.json'));require(m.get('version')=='V1.1' and m.get('type')=='daily_increment' and m.get('provider')=='AKShare','V1.1 provider manifest required')
        require(m.get('watchlist')==FUNDS and m.get('start')==START,'watchlist/start mismatch')
        end=day(m['end']);cap=dt.datetime.fromisoformat(m['captured_at'])
        require(cap.tzinfo is not None and START<=end<=yesterday() and end<cap.astimezone(CN).date().isoformat() and cap<=dt.datetime.now(CN)+dt.timedelta(minutes=5),'partial/current/future session or invalid capture')
        recs=m.get('records');require(isinstance(recs,list),'missing source records')
        records={}
        for v in recs:
            if v.get('status')=='ok':
                n=v.get('file');require(n not in records and n in names and n!='manifest.json','duplicate/missing success member')
                require(sha_bytes(z.read(n))==v.get('sha256'),'member hash mismatch: '+str(n))
                records[n]=v
        require(set(records)==set(names)-{'manifest.json'},'untracked archive members')
        require(records.get('calendar.csv',{}).get('source')=='tool_trade_date_hist_sina','provider calendar required')
        cal=days_from_frame(pd.read_csv(io.BytesIO(z.read('calendar.csv'))),'trade_date')
        require(cal[0]<=START and cal[-1]>=end,'calendar does not cover requested range')
        sessions=[d for d in cal if START<=d<=end]
        for c in CODES:
            n=f'raw/{c}.csv'
            if not sessions:require(n not in names,'unexpected bars without sessions');continue
            require(records.get(n,{}).get('source') in ('fund_etf_hist_sina','fund_etf_hist_em'),'missing real raw series '+c)
            d,invalid,total=normalize(z.read(n))
            require(invalid==0 and total==len(sessions) and list(d.date)==sessions,'missing/extra/invalid sessions '+c)
            for col in ('volume','amount'):
                require(not (d[col].dropna()<0).any(),'negative '+col+' '+c)
        dividends={c:records.get(f'dividend_cumulative/{c}.csv',{}).get('source')=='fund_etf_dividend_sina' for c in CODES}
        return {'archive_sha256':filehash(archive),'archive':archive.name,'captured_at':m['captured_at'],'end':end,'sessions':sessions,'expected_latest':sessions[-1] if sessions else HISTEND,'source':'AKShare/Sina trade-date calendar; provider evidence, not official exchange verification','dividend_files':dividends,'provider_failures':sum(x.get('status')=='failed' for x in recs)}
def import_verified(db,archive,validated=None):
    require(Path(db).is_file(),'private warehouse missing; import baseline first')
    v=validated or validate(archive)
    require(filehash(Path(archive))==v['archive_sha256'],'archive changed after validation')
    if not v['sessions']:return {'status':'no_completed_sessions','inserted':0}
    # Existing V0.8 ingestion is all-or-nothing for updates and excludes revisions/jumps.
    return ingest(db,archive,'update')

def paper_gate(root,archive,v,review=None):
    """No replay on new raw prices alone. Manual evidence bound to archive hash."""
    f=frozen(root)
    if not f.get('available') or not f.get('verified'):return {'status':'blocked','reason':'original frozen files missing/changed'}
    independent=[d for d in v['sessions'] if d>CUTOFF]
    if not independent:return {'status':'waiting','reason':'no independent post-cutoff sessions'}
    if not review:return {'status':'manual_review_required','reason':'review official split/distribution announcements for every ETF; no automatic zero-action assumption'}
    try:
        r=json.loads(Path(review).read_text(encoding='utf-8-sig'))
        require(r.get('archive_sha256')==v['archive_sha256'] and r.get('through')==v['expected_latest'],'review not bound to this exact input/date')
        require(isinstance(r.get('reviewed_by'),str) and r['reviewed_by'].strip() and r.get('reviewed_at') and day(r['reviewed_at'])>=v['expected_latest'] and day(r['reviewed_at'])<=today().isoformat(),'review metadata invalid')
        checks=r.get('funds',{});require(set(checks)==set(CODES),'review all 22 funds')
        for c,x in checks.items():
            require(x.get('status')=='no_new_actions' and isinstance(x.get('evidence'),list) and x['evidence'] and all(isinstance(u,str) and u.startswith('https://') for u in x['evidence']),'unresolved action review '+c)
        with zipfile.ZipFile(archive) as z:
            for c,ok in v['dividend_files'].items():
                if ok:
                    q=pd.read_csv(io.BytesIO(z.read(f'dividend_cumulative/{c}.csv')))
                    require('日期' in q,'unknown dividend date schema '+c)
                    dates=pd.to_datetime(q['日期'],errors='coerce');require(dates.notna().all(),'invalid dividend date '+c)
                    require(not (dates>pd.Timestamp(HISTEND)).any(),'new distribution/split record '+c)
        return {'status':'eligible','independent_sessions':independent,'reason':'user-attested evidence and provider check; not independently authenticated'}
    except (OSError,ValueError,TypeError,KeyError,AttributeError) as e:return {'status':'blocked','reason':str(e)}
def validate_paper_output(out,expected,models):
    """Only report actual completed original-engine NAV, never inferred paper returns."""
    out=Path(out);p=pd.read_csv(out/'daily.csv')
    wanted={f'10000_{m}_0_base' for m in models}
    require(set(p.config)==wanted and not p.duplicated(['config','date']).any(),'frozen accounts mismatch')
    accounts=[]
    for k,q in p.groupby('config'):
        q=q.sort_values('date');require(list(q.date)==expected,'paper session coverage mismatch')
        require(q.nav.map(lambda x:math.isfinite(x) and x>0).all() and q.cash.map(lambda x:math.isfinite(x) and x>=-1e-6).all(),'invalid NAV/cash')
        accounts.append({'account':k,'days':len(q),'as_of':str(q.date.iloc[-1]),'nav':float(q.nav.iloc[-1]),'total_return':float(q.nav.iloc[-1]/10000-1)})
    require((out/'orders.csv').exists() and (out/'metrics.csv').exists(),'paper ledger incomplete')
    return accounts
def try_paper(root,archive,v,review,run_dir,enabled):
    gate=paper_gate(root,archive,v,review)
    if gate['status']!='eligible':return gate
    if not enabled:return {'status':'reviewed_not_run','reason':'requires explicit --paper','independent_sessions':gate['independent_sessions']}
    out=Path(run_dir)/'paper_snapshot'
    base=Path(root)/'baseline_v06'
    try:
        require(filehash(Path(archive))==v['archive_sha256'],'archive changed before replay')
        proc=subprocess.run([sys.executable,str(base/'paper_update.py'),'--update',str(Path(archive).resolve()),'--out',str(out.resolve())],cwd=base,capture_output=True,text=True,timeout=1200)
        (Path(run_dir)/'paper_engine.log').write_text(proc.stdout+'\n'+proc.stderr,encoding='utf-8')
        require(proc.returncode==0,'original paper engine returned failure; see paper_engine.log')
        require(frozen(root).get('verified'),'frozen files changed')
        accounts=validate_paper_output(out,gate['independent_sessions'],frozen(root)['models'])
        return {'status':'completed','reason':'original V0.6 replay, not brokerage execution','accounts':accounts,'independent_sessions':gate['independent_sessions'],'review_sha256':filehash(Path(review)),'source_sha256':v['archive_sha256']}
    except (OSError,ValueError,subprocess.TimeoutExpired) as e:return {'status':'blocked','reason':str(e)}

def audit(db,expected=None,state=None,root=ROOT):
    """Read-only audit of actual warehouse. Stale dates stay explicit."""
    with closing(ro(db)) as c:
        c.execute('BEGIN')
        groups=[dict(r) for r in c.execute('SELECT kind,variant,count(DISTINCT symbol) symbols,count(*) rows,min(date) start,max(date) end FROM bars GROUP BY kind,variant ORDER BY kind,variant')]
        coverage=[dict(r) for r in c.execute("SELECT symbol,max(date) latest,count(*) rows FROM bars WHERE kind='ETF' AND variant='raw' GROUP BY symbol ORDER BY symbol")]
        latest=max((r['latest'] for r in coverage),default=None)
        complete=sum(r['latest']==latest and r['symbol'] in CODES for r in coverage) if latest else 0
        alerts=[];assets=[]
        def alert(level,code,detail):alerts.append({'level':level,'code':code,'detail':detail})
        if set(r['symbol'] for r in coverage)!=set(CODES) or complete!=len(CODES):alert('high','ETF_COVERAGE','ETF universe or latest session coverage incomplete')
        age=(today()-dt.date.fromisoformat(latest)).days if latest else None
        if expected:
            if not latest or latest<expected or complete!=len(CODES):alert('high','STALE_ETF','ETF data do not cover latest provider-calendar session '+expected)
        else:
            alert('warning','CALENDAR_UNVERIFIED','No current checked provider calendar; freshness in calendar days only')
        if age is None or age>LIMITS['calendar_age_days']:alert('high','STALE_ETF_AGE','Latest data exceeds calendar-day freshness threshold; holidays may affect this')
        for group in groups:
            if group['kind']!='ETF' and (today()-dt.date.fromisoformat(group['end'])).days>LIMITS['calendar_age_days']:
                alert('warning','OTHER_ASSET_STALE',group['kind']+'/'+group['variant']+' ends '+group['end']+'; V1.1 automatic refresh is ETF raw only')
        for code in CODES:
            a=list(reversed(c.execute("SELECT date,close,open,batch,member FROM bars WHERE kind='ETF' AND variant='raw' AND symbol=? ORDER BY date DESC LIMIT 21",(code,)).fetchall()))
            if not a:continue
            prices=[r['close'] for r in a];r=a[-1]
            require(all(math.isfinite(x) and x>0 for x in prices),'invalid audited price')
            changes=[b/a-1 for a,b in zip(prices,prices[1:])]
            raw_move=changes[-1] if changes else None
            vol=statistics.stdev(changes)*math.sqrt(252) if len(changes)==20 else None
            asset={'symbol':code,'name':FUNDS[code],'date':r['date'],'close':r['close'],'prior_date':a[-2]['date'] if len(a)>1 else None,'raw_move':raw_move,'vol20':vol,'batch':r['batch'],'member':r['member']}
            assets.append(asset)
            if raw_move is not None and abs(raw_move)>=LIMITS['absolute_raw_move']:alert('warning','RAW_MOVE',code+' '+r['date']+' raw close change '+f'{raw_move:.2%}'+'; check corporate action')
            if vol is not None and vol>=LIMITS['annualized_raw_volatility']:alert('warning','RAW_VOL',code+' historical 20-interval raw price vol '+f'{vol:.2%}')
        catalog=[dict(r) for r in c.execute('SELECT status,count(*) files FROM catalog GROUP BY status')]
        if latest and latest>=today().isoformat():alert('high','FUTURE_BAR','Unexpected current/future price in warehouse')
    portfolios=[]
    if state and Path(state).is_file():
        # user state is private; do not create a new portfolio or submit API calls
        w=Workspace(db,state,root)
        for p in w.portfolios():
            s=w.snapshot(p['id']);weights=s['weights'];portfolios.append({'id':s['id'],'name':s['name'],'as_of':s['as_of'],'positions':len(s['positions']),'valuation_available':s['historical_mark_value'] is not None,'weights':weights})
            if weights is None:alert('high','PORTFOLIO_STALE',s['name']+' incomplete same-date marks; no combined risk result')
            else:
                for code,weight in weights.items():
                    if weight>LIMITS['portfolio_single_position_weight']:alert('warning','CONCENTRATION',s['name']+' '+code+' weight '+f'{weight:.2%}'+' at historical marks')
    return {'generated_at':now(),'classification':'historical_snapshot','latest_etf_date':latest,'calendar_age_days':age,'expected_latest':expected,'latest_coverage':complete,'watchlist_size':len(CODES),'groups':groups,'total_ohlc':sum(g['rows'] for g in groups),'catalog':catalog,'assets':assets,'alerts':alerts,'portfolios':portfolios,'thresholds':LIMITS,'note':'Raw close-to-close movement and raw volatility, not dividend-adjusted P&L or trading advice. No current-session prices or LLM calls.'}

def report(result):
    a=result['audit'];p=result['paper'];u=result['update'];v=result.get('validation') or {}
    r=['# FinWorld V1.1 | 每日投研与数据健康报告','',f"生成时间（北京时间）：{result['generated_at']}",f"数据截止：{a['latest_etf_date'] or '无数据'} | ETF 同日覆盖：{a['latest_coverage']}/{a['watchlist_size']} | 行情记录：{a['total_ohlc']:,}",f"更新结果：{u['status']} ｜ 新增 {u.get('inserted',0)} 条；{u.get('reason','')}",f"日历最新完整日：{a['expected_latest'] or '未核验'}；距最后行情 {a['calendar_age_days']} 个自然日（不是缺失交易日数量）",'', '## 数据闸门与告警']
    r.extend(f"- [{x['level']}] {x['code']}：{x['detail']}" for x in a['alerts'])
    if not a['alerts']:r.append('- 未命中当前配置的告警阈值；不代表无风险。')
    r+=['','## ETF 历史快照（不复权；不是今日行情）','| 代码 | 名称 | 日期 | 收盘 | 前一可用收盘变动 | 20间隔年化原始价格波动率 | 来源 |','|---|---|---|---:|---:|---:|---|']
    pct=lambda x:'—' if x is None else f'{x:.2%}'
    for x in a['assets']:r.append(f"| {x['symbol']} | {x['name']} | {x['date']} | {x['close']:.4f} | {pct(x['raw_move'])} | {pct(x['vol20'])} | {x['member']} / {x['batch'][:12]} |")
    if a['portfolios']:
        r+=['','## 用户组合历史风险（私人）']
        for port in a['portfolios']:r.append(f"- {port['name']}：{port['positions']} 只资产，估值截止 {port['as_of']}；同日估值{'可用' if port['valuation_available'] else '不可用'}。")
    r+=['','## 冻结模拟盘',f"状态：{p['status']}。{p.get('reason','')}"]
    for x in p.get('accounts',[]):r.append(f"- {x['account']}：{x['days']} 个独立日，{x['as_of']} NAV {x['nav']:.2f}，累计模拟收益 {x['total_return']:.2%}")
    if p['status']!='completed':r.append('没有新增经审核且成功执行的独立前向结果；收益不可用，而非 0%。')
    r+=['','## 数据来源与边界',f"更新包 SHA-256：{v.get('archive_sha256','无')}",a['note'],'未调用外部 LLM；报告由可追溯确定性工具生成。股票、商品期货、指数、债券仍为历史快照。','不自动下单；不把假设情景或历史回测作为独立收益。']
    return '\n'.join(r)+'\n'

@contextmanager
def exclusive(root):
    root=Path(root);root.mkdir(parents=True,exist_ok=True);lock=root/'.daily.lock'
    try:fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
    except FileExistsError:raise RuntimeError('daily run already active; if crashed, confirm process is stopped before deleting .daily.lock')
    try:
        with os.fdopen(fd,'w') as f:f.write(str(os.getpid()))
        yield
    finally:lock.unlink(missing_ok=True)
def run_daily(db,root=ROOT,state=None,run_root=None,collect_live=False,archive=None,review=None,paper=False):
    root=Path(root);run_root=Path(run_root or root/'daily_runs')
    require(Path(db).is_file(),'warehouse missing')
    require(not (collect_live and archive),'choose live collect or existing archive')
    with exclusive(run_root):
        stamp=dt.datetime.now(CN).strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:8]
        d=run_root/stamp;d.mkdir()
        u={'status':'report_only','inserted':0,'reason':'no new data requested'}
        p={'status':'not_run','reason':'no checked cumulative input'}
        v=None
        try:
            if collect_live:archive=collect(d/'downloads')
            if archive:
                if not collect_live:
                    require(Path(archive).is_file() and Path(archive).stat().st_size<=60_000_000,'missing/oversized archive')
                    retained=d/'input.zip';shutil.copyfile(archive,retained);archive=retained
                v=validate(archive)
                u=import_verified(db,archive,v)
        except Exception as e:
            u={'status':'failed','inserted':0,'reason':type(e).__name__+': '+str(e)}
            p={'status':'blocked','reason':'collection/import failed; no replay'}
        if v and u['status']!='failed':
            try:p=try_paper(root,archive,v,review,d,paper)
            except Exception as e:p={'status':'blocked','reason':'replay error: '+type(e).__name__+': '+str(e)}
        a=audit(db,v['expected_latest'] if v else None,state,root)
        if v and v['end']<yesterday():a['alerts'].insert(0,{'level':'warning','code':'ARCHIVE_STALE','detail':'Archive only through '+v['end']+'; not current provider coverage'})
        if u['status']=='failed':a['alerts'].insert(0,{'level':'high','code':'UPDATE_FAILED','detail':u['reason']})
        result={'version':'V1.1','run_id':stamp,'generated_at':now(),'update':u,'validation':v,'paper':p,'audit':a}
        json_write(d/'result.json',result)
        (d/'report.md').write_text(report(result),encoding='utf-8')
        # Latest points only to a finished report; old outputs remain immutable.
        json_write(run_root/'latest.json',{'run_id':stamp})
        return result
def latest(root):
    p=Path(root)/'latest.json'
    if not p.is_file():return None
    rid=json.loads(p.read_text())['run_id'];require(re.fullmatch(r'\d{8}_\d{6}_[0-9a-f]{8}',rid),'invalid run id')
    return json.loads((Path(root)/rid/'result.json').read_text(encoding='utf-8'))
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',default=str(ROOT/'warehouse.sqlite'));p.add_argument('--state',default=str(ROOT/'workspace.sqlite'));p.add_argument('--run-root',default=str(ROOT/'daily_runs'));p.add_argument('--collect',action='store_true');p.add_argument('--archive',type=Path);p.add_argument('--review',type=Path);p.add_argument('--paper',action='store_true');p.add_argument('--review-template',type=Path);a=p.parse_args()
    if a.review_template:
        require(a.archive,'--archive required for review template');v=validate(a.archive)
        json_write(a.review_template,{'archive_sha256':v['archive_sha256'],'through':v['expected_latest'],'reviewed_by':'','reviewed_at':'','funds':{c:{'status':'pending','evidence':[]} for c in CODES}});return
    r=run_daily(a.db,ROOT,a.state,a.run_root,a.collect,a.archive,a.review,a.paper)
    print(report(r));print('Run:',Path(a.run_root)/r['run_id'])
    sys.exit(1 if r['update']['status']=='failed' or (a.paper and r['paper']['status']!='completed') else 0)
if __name__=='__main__':main()
