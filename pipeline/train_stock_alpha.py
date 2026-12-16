import argparse,zipfile,copy,warnings
from pathlib import Path
import numpy as np,pandas as pd,torch,joblib
from torch import nn
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
from scipy.stats import spearmanr
warnings.filterwarnings('ignore');torch.set_num_threads(2)
REN={'日期':'date','开盘':'open','收盘':'close','成交额':'amount','成交量':'volume','开盘价':'open','收盘价':'close','value':'close'}
def series(z,n):
 d=pd.read_csv(z.open(n),low_memory=False).rename(columns=REN);d['date']=pd.to_datetime(d.date,errors='coerce');return d.dropna(subset=['date']).drop_duplicates('date',keep='last').set_index('date').sort_index().apply(pd.to_numeric,errors='coerce')
class JEPA(nn.Module):
 def __init__(self,n):
  super().__init__();self.enc=nn.Sequential(nn.Linear(n,48),nn.LayerNorm(48),nn.GELU(),nn.Linear(48,8));self.pred=nn.ModuleList([nn.Sequential(nn.Linear(8,24),nn.GELU(),nn.Linear(24,8)) for _ in range(2)])
 def forward(self,x):return self.enc(x)
def loss(m,x,ys,dirs):
 z=m(x);zs=[m(y) for y in ys];mse=sum((p(z)-y).square().mean() for p,y in zip(m.pred,zs))/2;t=torch.linspace(.2,3,10);a=(torch.cat([z,*zs])@dirs)[:,:,None]*t;w=torch.exp(-t*t/2);return mse+25*((a.cos().mean(0)-w).square()+a.sin().mean(0).square()).mul(w).mean()
def main():
 p=argparse.ArgumentParser();p.add_argument('--original',required=True);p.add_argument('--supplement',required=True);p.add_argument('--out',default='results');p.add_argument('--frozen-from');a=p.parse_args();out=Path(a.out);out.mkdir(parents=True,exist_ok=True);z=zipfile.ZipFile(a.original);s=zipfile.ZipFile(a.supplement)
 cal=series(z,'indices/SSE_sh000001.csv').index;N=len(cal);orig=sorted(Path(n).stem for n in z.namelist() if n.startswith('stocks_raw/') and Path(n).stem.startswith(('00','60')));ext=sorted(Path(n).stem for n in s.namelist() if n.startswith('delisted_raw/') and Path(n).stem.startswith(('00','60')) and Path(n).stem not in orig);codes=orig+ext;M=len(codes)
 panels={k:[] for k in ['O','C','A','AO','amount','valid']}
 for c in codes:
  zz,pr=(z,'stocks') if c in orig else (s,'delisted');r=series(zz,f'{pr}_raw/{c}.csv').reindex(cal);h=series(zz,f'{pr}_hfq/{c}.csv').reindex(cal);o,cl,ao,ac=r.open,r.close,h.open,h.close;am=r.get('amount',pd.Series(np.nan,index=cal));good=(o>0)&(cl>0)&(ao>0)&(ac>0)&(r.volume>0)&(np.abs(np.log(ac/ao)-np.log(cl/o))<.025)
  for k,x in zip(panels,[o,cl,ac.where(good),ao.where(good),am,good]):panels[k].append(x)
 D={k:pd.concat(x,axis=1,keys=codes) for k,x in panels.items()};A,AO,C=D['A'],D['AO'],D['C'];ret=A.pct_change(fill_method=None);base=(D['valid']&(C>=2)&(D['amount'].rolling(20,min_periods=15).median()>5e6)&A.shift(60).notna()&(ret.rolling(20,min_periods=15).count()>=15));masks={'original':base.copy(),'expanded':base.copy()};masks['original'].loc[:,ext]=False
 assets={}
 for zz in [z,s]:
  for n in zz.namelist():
   if not (n.startswith(('indices/','industry/sw_','futures_main/','gold_sge/')) or n=='bonds/chinabond_wealth.csv') or not n.endswith('.csv'):continue
   q=series(zz,n).close.where(lambda x:x>0).reindex(cal);name=Path(n).stem
   if 'Dividend' in name:name='Dividend'
   if q.loc[:'2018-12-31'].notna().mean()>.4:assets[name]=q
 px=pd.DataFrame(assets,index=cal);idx=px['CSI300_sh000300'];ir=idx.pct_change(fill_method=None);ar=px.pct_change(fill_method=None);market=pd.concat([px.pct_change(k,fill_method=None).clip(-.5,.5).add_suffix(f'_r{k}') for k in [5,20,60]]+[ar.rolling(20,min_periods=15).std().add_suffix('_vol')],axis=1).shift(1).replace([np.inf,-np.inf],np.nan)
 fraw=[A.pct_change(k,fill_method=None) for k in [20,60,120]]+[-A.pct_change(5,fill_method=None),-ret.rolling(20,min_periods=15).std(),np.log(D['amount'].where(D['amount']>0)).rolling(20,min_periods=15).mean(),A/A.rolling(120,min_periods=60).max()-1]
 scores={};labels={};feats={};ics=[];diag=[];gate=np.full(N,np.nan);gate_p=gate.copy();gate_vol=gate.copy()
 for pool,mask in masks.items():
  feats[pool]=np.stack([(f.where(mask).rank(axis=1,pct=True)-.5).fillna(0).values for f in fraw],axis=-1).astype('float32')
  for h in [20,60]:
   raw=(AO.shift(-h-1)/AO.shift(-1)-1).where(mask);labels[pool,h]=raw.sub(raw.mean(axis=1),axis=0).values;scores[pool,h]=np.full((N,M),np.nan,dtype=np.float32)
 if a.frozen_from:
  import hashlib,json
  root=Path(a.frozen_from);freeze=json.loads((root/'freeze.json').read_text());cut=pd.Timestamp(freeze['cutoff']);old=np.load(root/'inputs.npz',allow_pickle=True);old_dates=pd.DatetimeIndex(old['dates']);nold=len(old_dates)
  if list(codes)!=list(old['codes']) or not cal[:nold].equals(old_dates):raise ValueError('historical dates or stock universe changed; append-only data required')
  for key,cur in [('O',D['O'].values),('C',C.values),('A',A.values),('eligible_original',masks['original'].values)]:
   if not np.allclose(cur[:nold],old[key],equal_nan=True,rtol=0,atol=0):raise ValueError('historical data changed: '+key)
  oldpx=pd.read_csv(root/'asset_proxies.csv',index_col=0,parse_dates=True)
  if list(px.columns)!=list(oldpx.columns) or not np.allclose(px.iloc[:nold],oldpx,equal_nan=True,rtol=1e-12,atol=1e-12):raise ValueError('historical asset inputs changed')
  for name,digest in freeze['sha256'].items():
   if hashlib.sha256((root/name).read_bytes()).hexdigest()!=digest:raise ValueError('frozen model changed: '+name)
  te=np.flatnonzero(cal>cut)
  if not len(te):print('No post-cutoff quotes; no independent simulation result.');return
  preds=[];vols=[]
  for seed in [17,29,43]:
   b=joblib.load(root/f'probe_2026_{seed}.joblib');arr=b['market_scaler'].transform(market[b['features']]);x=torch.tensor(np.c_[np.nan_to_num(np.clip(arr,-6,6),nan=0),np.isnan(arr)],dtype=torch.float32);m=JEPA(x.shape[1]);m.load_state_dict(torch.load(root/f'jepa_2026_{seed}.pt',map_location='cpu',weights_only=True));m.eval()
   with torch.no_grad():zz=m(x);ctx=torch.cat([zz,*[p(zz) for p in m.pred]],dim=1).numpy()
   cx=b['context_scaler'].transform(ctx);preds.append(b['return_probe'].predict(cx[te]));vols.append(b['vol_probe'].predict(cx[te]))
  gate_p[te]=np.mean(preds,axis=0);gate_vol[te]=np.mean(vols,axis=0);gate[te]=np.clip(.12/np.maximum(gate_vol[te],.08),.25,1)*np.where(gate_p[te]<-.02,.35,np.where(gate_p[te]<0,.65,1.0))
  for h in [20,60]:
   model=joblib.load(root/f'ridge_original_{h}_2026.joblib');F=feats['original'];scores['original',h][te]=np.where(masks['original'].values[te],model.predict(F[te].reshape(-1,F.shape[-1])).reshape(len(te),M),np.nan)
  trend=(idx/idx.rolling(120,min_periods=100).mean()).shift(1);v=ir.rolling(20,min_periods=15).std().shift(1)*np.sqrt(252);rule=(.12/v.clip(lower=.08)).clip(.25,1)*np.where(trend<1,.4,1)
  np.savez_compressed(out/'inputs.npz',dates=cal.astype(str).values,codes=np.array(codes),O=D['O'].values,C=C.values,A=A.values,eligible_original=masks['original'].values,eligible_expanded=masks['expanded'].values,rule=rule.values,jepa=gate,**{f'{k}_{h}':v for (k,h),v in scores.items()});print('Frozen inference only',len(te),'new sessions');return
 for y in range(2020,2027):
  st=cal.searchsorted(f'{y}-01-01');en=cal.searchsorted(f'{y+1}-01-01');ts=max(125,st-1008);te=np.arange(st,en);vs=st-126;tr=np.arange(ts,vs-61);va=np.arange(vs,st-61);sc=StandardScaler().fit(market.iloc[ts:vs]);arr=sc.transform(market);x=torch.tensor(np.c_[np.nan_to_num(np.clip(arr,-6,6),nan=0),np.isnan(arr)],dtype=torch.float32)
  preds=[];vols=[]
  for seed in [17,29,43]:
   torch.manual_seed(seed);m=JEPA(x.shape[1]);opt=torch.optim.AdamW(m.parameters(),lr=.001);best=float('inf');dirs=nn.functional.normalize(torch.randn(8,32),dim=0)
   for ep in range(10):
    m.train()
    for ix in torch.tensor(tr)[torch.randperm(len(tr))].split(128):
     if len(ix)<8:continue
     l=loss(m,x[ix],[x[ix+20],x[ix+60]],nn.functional.normalize(torch.randn(8,24),dim=0));opt.zero_grad();l.backward();nn.utils.clip_grad_norm_(m.parameters(),5);opt.step()
    m.eval()
    with torch.no_grad():vl=float(loss(m,x[va],[x[va+20],x[va+60]],dirs))
    if vl<best:best=vl;state=copy.deepcopy(m.state_dict());be=ep+1
   m.load_state_dict(state);m.eval()
   with torch.no_grad():zz=m(x).numpy();ph=[p(m(x)).numpy() for p in m.pred]
   ctx=np.concatenate([zz,*ph],axis=1);cs=StandardScaler().fit(ctx[tr]);cx=cs.transform(ctx);yr=(idx.shift(-20)/idx-1).values;yv=np.sqrt(252)*ir.rolling(20).std().shift(-20).values;ix=np.arange(ts,st-61);ok=np.isfinite(yr[ix])&np.isfinite(yv[ix]);rp=Ridge(alpha=200).fit(cx[ix][ok],yr[ix][ok]);vp=Ridge(alpha=200).fit(cx[ix][ok],yv[ix][ok]);preds.append(rp.predict(cx[te]));vols.append(vp.predict(cx[te]));row={'year':y,'seed':seed,'best_epoch':be,'val_loss':best}
   eig=np.maximum(np.linalg.eigvalsh(np.cov(zz[te],rowvar=False)),0);w=eig/max(eig.sum(),1e-12);row['effective_rank']=np.exp(-np.sum(w*np.log(np.maximum(w,1e-12))))
   for h,pp in zip([20,60],ph):
    ev=te[te+h<en];scale=np.maximum(zz[tr].std(0),1e-5);row[f'mse{h}']=np.mean(((pp[ev]-zz[ev+h])/scale)**2);row[f'persist{h}']=np.mean(((zz[ev]-zz[ev+h])/scale)**2)
   diag.append(row);torch.save(state,out/f'jepa_{y}_{seed}.pt');joblib.dump({'market_scaler':sc,'context_scaler':cs,'return_probe':rp,'vol_probe':vp,'features':market.columns.tolist()},out/f'probe_{y}_{seed}.joblib')
  gate_p[te]=np.mean(preds,axis=0);gate_vol[te]=np.mean(vols,axis=0);gate[te]=np.clip(.12/np.maximum(gate_vol[te],.08),.25,1)*np.where(gate_p[te]<-.02,.35,np.where(gate_p[te]<0,.65,1.0))
  for pool,mask in masks.items():
   for h in [20,60]:
    F=feats[pool];Y=labels[pool,h];ix=np.arange(ts,st-h-1,5);tm=mask.values[ix]&np.isfinite(Y[ix]);model=Ridge(alpha=100).fit(F[ix][tm],Y[ix][tm]);v=model.predict(F[te].reshape(-1,F.shape[-1])).reshape(len(te),M);scores[pool,h][te]=np.where(mask.values[te],v,np.nan);joblib.dump(model,out/f'ridge_{pool}_{h}_{y}.joblib')
    for i in te[::5]:
     if i+h+1>=N:continue
     good=mask.values[i]&np.isfinite(Y[i]);n=good.sum();elig=mask.values[i].sum()
     if n>5:ics.append(dict(year=y,date=cal[i],pool=pool,horizon=h,n=n,eligible=elig,missing_endpoint=elig-n,ic=spearmanr(scores[pool,h][i,good],Y[i,good]).statistic))
  print('fold',y,flush=True)
 trend=(idx/idx.rolling(120,min_periods=100).mean()).shift(1);v=ir.rolling(20,min_periods=15).std().shift(1)*np.sqrt(252);rule=(.12/v.clip(lower=.08)).clip(.25,1)*np.where(trend<1,.4,1);pd.DataFrame(ics).to_csv(out/'rank_ic.csv',index=False);pd.DataFrame(diag).to_csv(out/'jepa_diagnostics.csv',index=False);pd.DataFrame({'date':cal,'jepa_gate':gate,'rule_gate':rule,'pred_index20':gate_p,'pred_vol20':gate_vol,'actual_index20':(idx.shift(-20)/idx-1).values,'actual_vol20':(ir.rolling(20).std().shift(-20)*np.sqrt(252)).values}).to_csv(out/'gates.csv',index=False)
 pd.DataFrame({'date':cal,'original':masks['original'].sum(axis=1),'expanded':masks['expanded'].sum(axis=1)}).to_csv(out/'universe.csv',index=False);px.to_csv(out/'asset_proxies.csv');np.savez_compressed(out/'inputs.npz',dates=cal.astype(str).values,codes=np.array(codes),O=D['O'].values,C=C.values,A=A.values,eligible_original=masks['original'].values,eligible_expanded=masks['expanded'].values,rule=rule.values,jepa=gate,**{f'{k}_{h}':v for (k,h),v in scores.items()});print('data',N,len(orig),len(ext),flush=True)
if __name__=='__main__':main()
