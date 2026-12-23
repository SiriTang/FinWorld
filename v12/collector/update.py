"""Collect ETF end-of-day append ZIP and optional market snapshot; no synthetic prices."""
import argparse, datetime as dt, json, sys, time, zipfile
from pathlib import Path
import pandas as pd
from collect_etf import FUNDS
CN=dt.timezone(dt.timedelta(hours=8))
def main():
 p=argparse.ArgumentParser();p.add_argument('--start',default='20261216');p.add_argument('--out',default='downloads');p.add_argument('--quotes-only',action='store_true');p.add_argument('--daily-only',action='store_true');a=p.parse_args();import akshare as ak
 root=Path(a.out);root.mkdir(parents=True,exist_ok=True);captured=dt.datetime.now(CN);stamp=captured.strftime('%Y%m%d_%H%M%S');records=[];parts={};end=(captured.date()-dt.timedelta(days=1)).strftime('%Y%m%d')
 def fetch(name,api,kw,filter_dates=False):
  try:
   q=getattr(ak,api)(**kw);assert isinstance(q,pd.DataFrame) and len(q)>0,'empty response'
   if filter_dates:
    dc=next(c for c in ['日期','date'] if c in q);dates=pd.to_datetime(q[dc],errors='coerce');q=q.loc[dates.between(pd.Timestamp(a.start),pd.Timestamp(end))];assert len(q)>0,'no completed session in range'
   parts[name]=q.to_csv(index=False,encoding='utf-8-sig');records.append(dict(file=name,status='ok',source=api,rows=len(q)));print('OK',name,len(q),flush=True);return True
  except Exception as e:records.append(dict(file=name,status='failed',source=api,error=f'{type(e).__name__}: {e}'));print('FAILED',name,str(e)[:160],flush=True);return False
 def archive(prefix,extra):
  f=root/f'{prefix}_{stamp}.zip';m=dict(version='V0.8',watchlist=FUNDS,captured_at=captured.isoformat(),start=a.start,end=end,akshare=ak.__version__,records=records,**extra)
  with zipfile.ZipFile(f,'w',zipfile.ZIP_DEFLATED) as z:
   for k,v in parts.items():z.writestr(k,v)
   z.writestr('manifest.json',json.dumps(m,ensure_ascii=False,indent=2))
  print('UPLOAD',f,flush=True)
 if not a.daily_only:
  fetch('quotes/etf.csv','fund_etf_spot_em',{}); # one bulk request; preserve provider timestamps
  if 'quotes/etf.csv' in parts:
   import io
   q=pd.read_csv(io.StringIO(parts['quotes/etf.csv']),dtype={'代码':str});q=q[q['代码'].str.zfill(6).isin(FUNDS)];parts['quotes/etf.csv']=q.to_csv(index=False)
  archive('FinWorld_QUOTES',{'type':'quote_snapshot','warning':'capture time is not exchange time; latency not guaranteed'});parts.clear();records.clear()
 if not a.quotes_only:
  if a.start>end:print('No completed daily session range; not creating daily update');return
  for code in FUNDS:
   prefix='sh' if code.startswith('5') else 'sz';name=f'raw/{code}.csv'
   # Sina first: prior collection had Eastmoney rate limits; avoid repeated requests after failure.
   if not fetch(name,'fund_etf_hist_sina',{'symbol':prefix+code},True):
    fetch(name,'fund_etf_hist_em',dict(symbol=code,period='daily',start_date=a.start,end_date=end,adjust=''),True)
   fetch(f'dividend_cumulative/{code}.csv','fund_etf_dividend_sina',dict(symbol=prefix+code));time.sleep(.6)
  archive('FinWorld_ETF_INCREMENTAL',{'type':'daily_increment','warning':'dividend absence is not evidence of no corporate action; manually review before simulation'})
if __name__=='__main__':main()
