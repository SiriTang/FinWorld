"""FinWorld V0.8: private, append-only daily data warehouse; never a trading feed."""
import argparse, csv, datetime as dt, hashlib, io, json, math, re, sqlite3, zipfile
from pathlib import Path
import pandas as pd
CN=dt.timezone(dt.timedelta(hours=8)); CUTOFF='2026-12-16'
ALIASES={'日期':'date','交易日期':'date','开盘':'open','开盘价':'open','收盘':'close','收盘价':'close','最高':'high','最高价':'high','最低':'low','最低价':'low','成交量':'volume','成交额':'amount'}
GROUPS={'raw':('ETF','raw'),'hfq':('ETF','hfq'),'stocks_raw':('stock','raw'),'stocks_hfq':('stock','hfq'),'delisted_raw':('stock','raw'),'delisted_hfq':('stock','hfq'),'indices':('index','raw'),'futures_main':('futures_continuous','raw'),'gold_sge':('metal_spot','raw'),'industry':('industry_index','raw')}
SCHEMA='''CREATE TABLE IF NOT EXISTS batches(id TEXT PRIMARY KEY, filename TEXT, imported_at TEXT, mode TEXT, manifest TEXT); CREATE TABLE IF NOT EXISTS catalog(batch TEXT, member TEXT, sha256 TEXT, rows INTEGER, status TEXT, detail TEXT, source TEXT, PRIMARY KEY(batch,member)); CREATE TABLE IF NOT EXISTS bars(kind TEXT,symbol TEXT,variant TEXT,date TEXT,open REAL,high REAL,low REAL,close REAL,volume REAL,amount REAL,batch TEXT,member TEXT,PRIMARY KEY(kind,symbol,variant,date)); CREATE TABLE IF NOT EXISTS series(kind TEXT,symbol TEXT,date TEXT,value REAL,batch TEXT,member TEXT,PRIMARY KEY(kind,symbol,date)); CREATE TABLE IF NOT EXISTS quotes(kind TEXT,symbol TEXT,captured_at TEXT,provider_time TEXT,provider_date TEXT,price REAL,change_pct REAL,source TEXT,PRIMARY KEY(kind,symbol,captured_at)); CREATE TABLE IF NOT EXISTS events(ts TEXT,level TEXT,message TEXT);'''
def now():return dt.datetime.now(CN).isoformat(timespec='seconds')
def connect(path):
 c=sqlite3.connect(path,timeout=30);c.row_factory=sqlite3.Row;c.executescript(SCHEMA);return c
def sha(b):return hashlib.sha256(b).hexdigest()
def event(c,l,m):c.execute('INSERT INTO events VALUES(?,?,?)',(now(),l,m))
def num(v):
 try:
  f=float(v);return f if math.isfinite(f) else None
 except (ValueError,TypeError):return None
def normalize(raw):
 d=pd.read_csv(io.BytesIO(raw),encoding='utf-8-sig').rename(columns=ALIASES)
 if not {'date','open','high','low','close'}<=set(d):raise ValueError('missing OHLC columns')
 d['date']=pd.to_datetime(d['date'],errors='coerce').dt.strftime('%Y-%m-%d')
 for k in ['open','high','low','close','volume','amount']:
  d[k]=pd.to_numeric(d[k],errors='coerce') if k in d else float('nan')
 valid=d.date.notna() & (d[['open','high','low','close']]>0).all(axis=1) & (d.high+1e-7>=d[['open','close','low']].max(axis=1)) & (d.low-1e-7<=d[['open','close','high']].min(axis=1))
 valid &= d[['open','high','low','close']].apply(lambda s:s.map(math.isfinite)).all(axis=1)
 good=d.loc[valid,['date','open','high','low','close','volume','amount']].copy()
 if good.date.duplicated().any():raise ValueError('duplicate dates within file')
 return good.sort_values('date'),int((~valid).sum()),len(d)
def sources(z,manifest):
 result={r.get('file'):r.get('source',r.get('api','')) for r in manifest.get('records',[]) if r.get('file')}
 for n in ['download_status.csv','status.csv']:
  if n in z.namelist():
   for r in csv.DictReader(io.StringIO(z.read(n).decode('utf-8-sig'))):
    if r.get('file'):result[r['file']]=r.get('api') or r.get('source') or ''
 return result
def ingest(db,archive,mode='baseline'):
 archive=Path(archive);bid=sha(archive.read_bytes()); c=connect(db)
 if c.execute('SELECT 1 FROM batches WHERE id=?',(bid,)).fetchone():c.close();return {'status':'duplicate_archive','batch':bid,'inserted':0}
 counts={'inserted':0,'duplicate_rows':0,'invalid_rows':0,'files':0,'catalog_only':0,'rejected_files':0}; today=dt.datetime.now(CN).date().isoformat()
 try:
  with zipfile.ZipFile(archive) as z, c:
   ns=z.namelist(); assert len(ns)==len(set(ns)), 'duplicate ZIP members'
   manifest={}
   for n in ('manifest.json','metadata.json'):
    if n in ns:manifest=json.loads(z.read(n));break
   if mode=='update' and not isinstance(manifest.get('watchlist'),dict):raise ValueError('update requires ETF collector manifest')
   src=sources(z,manifest); c.execute('INSERT INTO batches VALUES(?,?,?,?,?)',(bid,archive.name,now(),mode,json.dumps(manifest,ensure_ascii=False)))
   for n in ns:
    if n.endswith('/'):continue
    if not n.endswith('.csv'):continue
    raw=z.read(n); group=n.split('/')[0];sym=Path(n).stem; status='catalog_only';detail='Original source retained in supplied ZIP; not normalized';rows=None
    counts['files']+=1
    if group in GROUPS and '/' in n and n!='industry/current_list.csv':
     kind,variant=GROUPS[group]; oldcount=counts.copy()
     c.execute('SAVEPOINT onefile')
     try:
      if mode=='update' and (kind!='ETF' or variant!='raw'):raise ValueError('updates accept ETF raw daily only')
      d,invalid,rows=normalize(raw);counts['invalid_rows']+=invalid
      if mode=='update' and invalid:raise ValueError('invalid OHLC in update')
      if not len(d):raise ValueError('no valid bars')
      existing={r['date']:r for r in c.execute('SELECT date,open,high,low,close FROM bars WHERE kind=? AND symbol=? AND variant=?',(kind,sym,variant))};last=max(existing,default='')
      if mode=='update' and not last:raise ValueError('unknown ETF in update; register baseline first')
      to_insert=[];previous=existing[last]['close'] if last else None
      for r in d.itertuples(index=False):
       if r.date>=today:raise ValueError('current/incomplete or future session')
       if r.date in existing:
        if any(abs(getattr(r,k)-existing[r.date][k])>1e-8 for k in ('open','high','low','close')):raise ValueError('historical OHLC conflict '+r.date)
        counts['duplicate_rows']+=1;continue
       if mode=='update' and r.date<=last:raise ValueError('historical gap/backfill requires manual review')
       if mode=='update' and previous and abs(r.open/previous-1)>.15:raise ValueError('unverified opening jump '+r.date)
       to_insert.append((kind,sym,variant,r.date,r.open,r.high,r.low,r.close,num(r.volume),num(r.amount),bid,n));previous=r.close
      c.executemany('INSERT INTO bars VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',to_insert);counts['inserted']+=len(to_insert)
      status='imported';detail=f'valid {len(d)}, inserted {len(to_insert)}, invalid {invalid}; raw fields, provider volume units may differ';c.execute('RELEASE onefile')
     except Exception as e:
      c.execute('ROLLBACK TO onefile');c.execute('RELEASE onefile');counts=oldcount;counts['rejected_files']+=1;status='rejected';detail=str(e)
      if mode=='update':raise ValueError(n+': '+detail) from e
    elif n=='bonds/chinabond_wealth.csv':
     d=pd.read_csv(io.BytesIO(raw)); rows=len(d); insert=[]
     for r in d.itertuples(index=False):
      day=pd.to_datetime(r.date,errors='coerce');v=num(r.value)
      if pd.notna(day) and v is not None and v>0 and day.strftime('%Y-%m-%d')<today:insert.append(('bond_index','chinabond_wealth',day.strftime('%Y-%m-%d'),v,bid,n))
     c.executemany('INSERT OR IGNORE INTO series VALUES(?,?,?,?,?,?)',insert);status='imported';detail=f'{len(insert)} valid value records (not OHLC)';counts['inserted']+=len(insert)
    else:counts['catalog_only']+=1
    c.execute('INSERT INTO catalog VALUES(?,?,?,?,?,?,?)',(bid,n,sha(raw),rows,status,detail,src.get(n,'')))
   if mode=='update':
    expected={r[0] for r in c.execute("SELECT DISTINCT symbol FROM bars WHERE kind='ETF' AND variant='raw'")}; supplied={Path(n).stem for n in ns if n.startswith('raw/') and n.endswith('.csv')}
    if expected!=supplied:raise ValueError('ETF coverage mismatch; entire update rolled back')
   event(c,'info',archive.name+' '+json.dumps(counts))
  return dict(status='ok',batch=bid,**counts)
 except Exception as e:
  with c:event(c,'error',archive.name+': '+str(e))
  raise
 finally:c.close()
def status(db,public=False):
 c=sqlite3.connect(Path(db).resolve().as_uri()+'?mode=ro',uri=True);c.row_factory=sqlite3.Row; out={'generated_at':now(),'cutoff':CUTOFF,'live_connected':False,'groups':[dict(r) for r in c.execute('SELECT kind,variant,COUNT(DISTINCT symbol) AS symbols,COUNT(*) AS rows,MIN(date) AS start,MAX(date) AS end FROM bars GROUP BY kind,variant ORDER BY kind,variant')], 'value_series':[dict(r) for r in c.execute('SELECT kind,COUNT(DISTINCT symbol) AS symbols,COUNT(*) AS rows,MIN(date) AS start,MAX(date) AS end FROM series GROUP BY kind')], 'catalog':[dict(r) for r in c.execute('SELECT status,COUNT(*) AS files FROM catalog GROUP BY status')],'batch_count':c.execute('SELECT COUNT(*) FROM batches').fetchone()[0],'latest_etf_date':c.execute("SELECT MAX(date) FROM bars WHERE kind='ETF' AND variant='raw'").fetchone()[0],'quote_count':c.execute('SELECT COUNT(*) FROM quotes').fetchone()[0],'last_quote_capture':c.execute('SELECT MAX(captured_at) FROM quotes').fetchone()[0],'post_cutoff_etf_dates':c.execute("SELECT COUNT(DISTINCT date) FROM bars WHERE kind='ETF' AND variant='raw' AND date>?",(CUTOFF,)).fetchone()[0]}
 if not public:
  out['batches']=[dict(r) for r in c.execute('SELECT id,filename,imported_at,mode FROM batches ORDER BY imported_at DESC')];out['issues']=[dict(r) for r in c.execute("SELECT member,status,detail FROM catalog WHERE status='rejected' OR (status='imported' AND detail NOT LIKE '%invalid 0%' AND detail LIKE '%invalid%') LIMIT 100")];out['events']=[dict(r) for r in c.execute('SELECT * FROM events ORDER BY rowid DESC LIMIT 20')]
 c.close();return out
def main():
 p=argparse.ArgumentParser();p.add_argument('--db',default='warehouse.sqlite');s=p.add_subparsers(dest='cmd',required=True);i=s.add_parser('import');i.add_argument('files',nargs='+');i.add_argument('--update',action='store_true');s.add_parser('status');a=p.parse_args()
 if a.cmd=='import':
  for f in a.files:print(json.dumps(ingest(a.db,f,'update' if a.update else 'baseline'),ensure_ascii=False))
 else:print(json.dumps(status(a.db),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
