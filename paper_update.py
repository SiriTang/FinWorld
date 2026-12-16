"""Append genuine daily bars to immutable baseline; no model retraining. Fail closed for new actions requiring review."""
from pathlib import Path
import argparse,zipfile,json,hashlib,shutil,subprocess,sys,io,datetime
import pandas as pd,numpy as np
ROOT=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
def readraw(z,c):
 d=pd.read_csv(z.open(f'raw/{c}.csv'));d=d.rename(columns={'日期':'date','开盘':'open','收盘':'close','最高':'high','最低':'low','成交额':'amount','成交量':'volume'});d['date']=pd.to_datetime(d.date);d=d.set_index('date').sort_index();assert not d.index.duplicated().any();return d
def main():
 p=argparse.ArgumentParser();p.add_argument('--update',required=True);p.add_argument('--out',required=True);a=p.parse_args();out=Path(a.out);assert not out.exists(),'choose a fresh snapshot directory';freeze=json.loads((ROOT/'freeze.json').read_text())
 for name,h in freeze['sha256'].items():assert sha(ROOT/name)==h, f'frozen artifact changed: {name}'
 with zipfile.ZipFile(ROOT/'frozen_etf.zip') as old,zipfile.ZipFile(a.update) as new:
  m=json.loads(old.read('manifest.json'));codes=list(m['watchlist']);cut=pd.Timestamp('2026-12-16');histend=pd.Timestamp('2026-12-15');parts={};has=[];today=pd.Timestamp(datetime.date.today())
  for c in codes:
   a0=readraw(old,c);a1=readraw(new,c);over=a1.index.intersection(a0.index)
   for k in ['open','high','low','close']:
    if len(over) and not np.allclose(a0.loc[over,k],a1.loc[over,k],rtol=0,atol=1e-8):raise ValueError(f'Historical revision {c} {k}; review, do not overwrite history')
   extra=a1[a1.index>histend];assert (extra.index<today).all(),'partial or future session';assert (extra[['open','close']]>0).all().all();has.append(int((extra.index>cut).sum()))
   # preserve exact original history, add only append data; missing dates remain missing
   both=pd.concat([a0,extra.reindex(columns=a0.columns)]);gap=both.open/both.close.ffill().shift()-1
   if (gap.loc[gap.index>histend].abs()>.15).any():raise ValueError(f'Unverified price jump {c}; manually audit corporate action before replay')
   parts[f'raw/{c}.csv']=both.reset_index().to_csv(index=False)
   f=f'dividend_cumulative/{c}.csv'
   if f in new.namelist():
    v=pd.read_csv(new.open(f),parse_dates=['日期']);
    if (v['日期']>histend).any():raise ValueError(f'New distribution/split record {c}; manual company-action review required before replay')
  if not any(has):print('No independent post-cutoff market data');return
  if min(has)==0:raise ValueError('One or more funds lack all new observations; review missing data before running')
  # fresh snapshot. Frozen corporate actions retained; stop if new known events appear, not a completeness guarantee.
  out.mkdir(parents=True);merged=out/'merged_etf.zip'
  with zipfile.ZipFile(merged,'w',zipfile.ZIP_DEFLATED) as zz:
   for name in old.namelist():zz.writestr(name,parts[name] if name in parts else old.read(name))
 for name in ['frozen_params.joblib','jepa_2026_17.pt','jepa_2026_29.pt','jepa_2026_43.pt']:shutil.copy2(ROOT/'results_final'/name,out/name)
 shutil.copy2(a.update,out/'source_update.zip');subprocess.run([sys.executable,str(ROOT/'run.py'),'--etf',str(merged),'--out',str(out),'--paper'],check=True);print('Prospective replay only; archive all snapshots, never retune frozen parameters.')
if __name__=='__main__':main()
