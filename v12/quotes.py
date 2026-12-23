"""Import actual provider quote snapshot separately from finalized daily bars."""
import argparse,io,json,zipfile,datetime as dt
import pandas as pd
from store import connect,now,num,CN,event

def ingest_quotes(db,path):
 with zipfile.ZipFile(path) as z:
  m=json.loads(z.read('manifest.json')); assert m.get('type')=='quote_snapshot','wrong snapshot type';captured=m['captured_at'];when=dt.datetime.fromisoformat(captured);assert when.tzinfo and when<=dt.datetime.now(CN)+dt.timedelta(minutes=2),'invalid capture timestamp';d=pd.read_csv(io.BytesIO(z.read('quotes/etf.csv')),dtype={'代码':str});assert {'代码','最新价'}<=set(d),'missing quote fields';rows=[];seen=set()
  for r in d.to_dict('records'):
   code=str(r['代码']).zfill(6);v=num(r['最新价']);
   if code not in m['watchlist'] or v is None or v<=0:continue
   if code in seen:raise ValueError('duplicate quote symbol')
   seen.add(code);pt=r.get('更新时间');pdte=r.get('数据日期');pt=str(pt) if pd.notna(pt) else None;pdte=str(pdte) if pd.notna(pdte) else None
   if pt:
    t=pd.to_datetime(pt,errors='coerce');
    if pd.isna(t):pt=None
    else:
     if t.tzinfo is None:t=t.tz_localize('Asia/Shanghai')
     if t>when+dt.timedelta(minutes=2):raise ValueError('provider timestamp after capture')
     pt=t.isoformat()
   rows.append(('ETF',code,captured,pt,pdte,v,num(r.get('涨跌幅')),'fund_etf_spot_em'))
  assert rows,'no valid quotes'
 c=connect(db)
 with c:
  before=c.total_changes;c.executemany('INSERT OR IGNORE INTO quotes VALUES(?,?,?,?,?,?,?,?)',rows);n=c.total_changes-before;event(c,'info',f'Imported quote snapshot {captured}: {n} rows; not daily bars')
 c.close();return {'inserted':n,'capture':captured,'valid':len(rows)}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('zip');p.add_argument('--db',default='warehouse.sqlite');a=p.parse_args();print(json.dumps(ingest_quotes(a.db,a.zip),ensure_ascii=False))
