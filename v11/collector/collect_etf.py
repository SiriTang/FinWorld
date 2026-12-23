"""Collect raw and hfq actual ETF price bars. No synthetic data; fail closed."""
import argparse,json,time,zipfile,datetime
from pathlib import Path
import pandas as pd
# fixed research watchlist, not investment recommendations; coverage starts when each ETF has quotes
FUNDS={'510300':'沪深300','510500':'中证500','510050':'上证50','159915':'创业板','512100':'中证1000','510880':'上证红利','515180':'中证红利','518880':'黄金','159934':'黄金','511010':'国债','511260':'十年国债','511220':'城投债','512880':'证券','512800':'银行','512010':'医药','512480':'半导体','512690':'酒','515220':'煤炭','512400':'有色','159928':'消费','159995':'芯片','512660':'军工'}
def run(ak,root,start,end):
 root=Path(root);root.mkdir(parents=True,exist_ok=True);records=[]
 def collect(path,attempts):
  f=root/path;f.parent.mkdir(parents=True,exist_ok=True);errs=[]
  # Only reuse files in the exact requested date-range directory.
  if f.exists() and f.stat().st_size>0:
   try:
    q=pd.read_csv(f);assert len(q)>0;records.append(dict(file=path,status='cached',rows=len(q)));return
   except Exception:pass
  for api,kw in attempts:
   for trial in range(2):
    try:
     q=getattr(ak,api)(**kw);assert isinstance(q,pd.DataFrame) and not q.empty,'empty result; not evidence of no events'
     dc=next((c for c in ['日期','date','净值日期','除息日'] if c in q),None)
     if dc and path.startswith(('raw/','hfq/')):
      dates=pd.to_datetime(q[dc],errors='coerce');q=q[dates.between(pd.Timestamp(start),pd.Timestamp(end))].copy();assert len(q)>0,'empty after date filter';assert dates.notna().any()
     tmp=f.with_suffix('.tmp');q.to_csv(tmp,index=False,encoding='utf-8-sig');tmp.replace(f);records.append(dict(file=path,status='ok',source=api,kwargs=kw,rows=len(q)));print('OK',path,len(q),flush=True);return
    except Exception as e:errs.append(f'{api}: {type(e).__name__}: {e}');time.sleep(.7*(trial+1))
  records.append(dict(file=path,status='failed',errors=errs));print('FAILED',path,flush=True)
 for i,(c,n) in enumerate(FUNDS.items(),1):
  prefix='sh' if c.startswith('5') else 'sz';kw=dict(symbol=c,period='daily',start_date=start,end_date=end)
  print(f'{i}/{len(FUNDS)} {c} {n}',flush=True)
  collect(f'raw/{c}.csv',[('fund_etf_hist_em',dict(kw,adjust='')),('fund_etf_hist_sina',dict(symbol=prefix+c))]);collect(f'hfq/{c}.csv',[('fund_etf_hist_em',dict(kw,adjust='hfq'))]);collect(f'dividend_cumulative/{c}.csv',[('fund_etf_dividend_sina',dict(symbol=prefix+c))])
 collect('dividends/all_funds.csv',[('fund_fh_em',{})]);collect('metadata/etf_snapshot.csv',[('fund_etf_spot_em',{})]);(root/'manifest.json').write_text(json.dumps(dict(start=start,end=end,akshare=getattr(ak,'__version__','unknown'),watchlist=FUNDS,records=records),ensure_ascii=False,indent=2),encoding='utf-8')
 target=root.parent/f'FinWorld_ETF_UPLOAD_{start}_{end}_{datetime.datetime.now():%Y%m%d_%H%M%S}.zip'
 with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED) as z:
  for f in root.rglob('*'):
   if f.is_file() and f.suffix!='.tmp':z.write(f,f.relative_to(root))
 print('UPLOAD',target,flush=True);return target
if __name__=='__main__':
 import akshare as ak
 p=argparse.ArgumentParser();p.add_argument('--start',default='20160101');p.add_argument('--end',default=(datetime.date.today()-datetime.timedelta(days=1)).strftime('%Y%m%d'));a=p.parse_args();run(ak,Path(f'etf_data_{a.start}_{a.end}'),a.start,a.end)
