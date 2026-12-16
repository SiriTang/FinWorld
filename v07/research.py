"""FinWorld V0.7: action-conditioned historical analogs and offline Q-learning."""
from pathlib import Path
import argparse,json,hashlib
import numpy as np,pandas as pd
import statsmodels.api as sm
import engine as e
ROOT=Path(__file__).resolve().parent
CODES=['510300','518880','511220','510880','510500']; LABELS=['宽基','黄金','债券','红利','中盘']
ACTIONS={'defensive':[.12,.22,.30,.12,.06],'balanced':[.19,.19,.19,.19,.19],'offensive':[.30,.10,.10,.20,.25]};H=20

def verify(v6):
 f=json.loads((v6/'freeze.json').read_text()); checks={k:hashlib.sha256((v6/k).read_bytes()).hexdigest()==v for k,v in f['sha256'].items()};assert all(checks.values()),checks;return f,checks

def states(R):
 x=pd.DataFrame(index=R.index);m=R['510300'];x['trend']=(1+m).rolling(60).apply(np.prod,raw=True)-1;x['short']=(1+m).rolling(20).apply(np.prod,raw=True)-1;x['vol']=m.rolling(60).std()*np.sqrt(252);x['gold']=(1+R['518880']).rolling(60).apply(np.prod,raw=True)-1;x['bond']=(1+R['511220']).rolling(60).apply(np.prod,raw=True)-1;return x

def world(R,out):
 r=R[CODES].to_numpy();X=states(R).to_numpy();idx=R.index;complete=np.isfinite(X).all(1);paths={i:np.cumprod(1+r[i+1:i+H+1],axis=0) for i in range(60,len(idx)-H) if complete[i] and np.isfinite(r[i+1:i+H+1]).all()};rows=[];evalrows=[]
 def get(i):
  past=np.array([j for j in paths if j+H<=i and j%H==0]);
  if len(past)<20 or not complete[i]:return None
  scale=np.maximum(X[past].std(0),1e-6);dist=np.sum(((X[past]-X[i])/scale)**2,axis=1);nn=past[np.argsort(dist)[:min(30,len(past))]];return past,nn
 def pnl(ps,w):return (ps-1)@w
 for i in range(idx.searchsorted('2020-01-01'),len(idx),H):
  p=get(i)
  if p is None or i not in paths:continue
  past,nn=p
  for a,w in ACTIONS.items():
   w=np.array(w);actual=float(pnl(paths[i][-1],w))
   for method,ids in [('conditional',nn),('unconditional',past)]:
    vals=pnl(np.array([paths[j][-1] for j in ids]),w);q=float(np.quantile(vals,.05));loss=actual-q;evalrows.append((str(idx[i].date()),a,method,len(ids),actual,q,float(np.mean(vals)),float(max(.05*loss,-.95*loss)),int(actual<q)))
 i=np.flatnonzero(complete)[-1];past,nn=get(i);latestpaths=np.array([paths[j] for j in nn]);
 for a,w in ACTIONS.items():
  vals=pnl(latestpaths[:,-1],np.array(w));rows.append((a,str(idx[i].date()),len(nn),vals.mean(),np.quantile(vals,.05),vals[vals<=np.quantile(vals,.05)].mean(),np.quantile(vals,.5),np.quantile(vals,.95)))
 pd.DataFrame(rows,columns=['action','as_of','paths','mean','q05','tail_mean','median','q95']).to_csv(out/'world_latest.csv',index=False)
 df=pd.DataFrame(evalrows,columns=['date','action','method','paths','actual','q05','mean','pinball','breach']);df.to_csv(out/'world_eval.csv',index=False);df.groupby(['action','method']).agg(n=('breach','size'),breach_rate=('breach','mean'),pinball=('pinball','mean')).reset_index().to_csv(out/'world_metrics.csv',index=False)
 np.savez_compressed(out/'conditional_paths.npz',paths=latestpaths,dates=np.array([str(idx[j].date()) for j in nn]));return latestpaths

def rl(R,out):
 # Fitted tabular Q iteration, 20-session transitions; prices exogenous, cost and downside penalty.
 idx=R.index;X=states(R);r=R[CODES].to_numpy();a=np.array([.3,.6,1.]);w=np.array([np.array([.19*k,.19,.19,.19*k,.19*k]) for k in a]);
 def regime(i):
  v=X.iloc[i];return int(v.trend>0)*2+int(v.vol>.25)
 valid=lambda i:i>=60 and i+H<len(idx) and np.isfinite(X.iloc[[i,i+H]].to_numpy()).all() and np.isfinite(r[i+1:i+H+1]).all()
 g=pd.Series(.6,index=idx);logs=[];pol=[];prev=1
 for yr in range(2020,2027):
  start=idx.searchsorted(str(yr)+'-01-01');end=idx.searchsorted(str(yr+1)+'-01-01');trans=[i for i in range(60,start-H,H) if valid(i)];Q=np.zeros((4,3,3));counts=np.zeros(4,int);samples=[]
  for i in trans:
   path=np.cumprod(1+r[i+1:i+H+1],axis=0);p=(path-1)@w.T;draw=(1+p)/np.maximum.accumulate(np.vstack([np.ones(3),1+p]),axis=0)[1:]-1;s=regime(i);ns=regime(i+H);counts[s]+=1
   for old in range(3):
    for act in range(3):
     turnover=np.abs(w[act]-w[old]).sum();cost=.00125*turnover+.0005*np.count_nonzero(w[act]!=w[old]);rew=p[-1,act]-cost+.35*draw[:,act].min();samples.append((s,old,act,ns,rew))
  for iteration in range(50):
   total=np.zeros_like(Q);n=np.zeros_like(Q)
   for s,old,act,ns,rew in samples:total[s,old,act]+=rew+.9*Q[ns,act].max();n[s,old,act]+=1
   Q=np.divide(total,n,out=np.zeros_like(Q),where=n>0);Q[counts==0,:,1]=.00001
  for s in range(4):
   for old in range(3):pol.append((yr,s,float(a[old]),float(a[Q[s,old].argmax()]),int(counts[s])))
  global_start=idx.searchsorted('2020-01-01')
  for i in range(start,end):
   if (i-global_start)%20==0 and np.isfinite(X.iloc[i]).all():
    s=regime(i);act=int(Q[s,prev].argmax());logs.append((str(idx[i].date()),yr,s,float(a[prev]),float(a[act])));prev=act
   g.iloc[i]=a[prev]
 pd.DataFrame(logs,columns=['date','year','state','previous_gate','gate']).to_csv(out/'rl_signals.csv',index=False);pd.DataFrame(pol,columns=['year','state','previous_gate','action','training_blocks']).to_csv(out/'rl_policy.csv',index=False);return g

def scenarios(R,out):
 periods=[('2018 equity drawdown','2018-01-02','2018-12-31'),('2020 COVID shock','2020-01-20','2020-03-23'),('2022 equity shock','2022-01-04','2022-04-26'),('2024 equity volatility','2024-01-02','2024-02-05')];rows=[]
 for name,start,end in periods:
  rr=R.loc[start:end,CODES].dropna();assert len(rr)>0
  p=(1+rr).cumprod().to_numpy()-1
  for k,w in ACTIONS.items():
   v=1+p@w;dd=(v/np.maximum.accumulate(np.r_[1,v])[1:]-1).min();rows.append((name,'historical_replay',str(rr.index[0].date()),str(rr.index[-1].date()),k,v[-1]-1,dd,len(rr)))
 pd.DataFrame(rows,columns=['scenario','kind','start','end','action','return','drawdown','sessions']).to_csv(out/'replays.csv',index=False)
 shocks={'权益下跌20%＋黄金上涨10%':[-.20,.10,0,-.15,-.25],'利率上行100bp（债券假设久期4）':[0,0,-.04,0,0],'黄金下跌15%':[0,-.15,0,0,0],'股债金同步下跌':[-.20,-.15,-.05,-.18,-.25]};outrows=[]
 cov=R[CODES].dropna().tail(126).cov().to_numpy();sd=np.sqrt(np.diag(cov));stress=np.outer(sd,sd)*(.8*np.ones((5,5))+.2*np.eye(5));
 for a,w in ACTIONS.items():
  w=np.array(w)
  for k,v in shocks.items():outrows.append((k,a,float(w@v)))
 pd.DataFrame(outrows,columns=['scenario','action','hypothetical_return']).to_csv(out/'shocks.csv',index=False);pd.DataFrame([(a,np.sqrt(w@cov@w*252),np.sqrt(w@stress@w*252)) for a,w in ((a,np.array(w)) for a,w in ACTIONS.items())],columns=['action','historical_vol','hypothetical_corr80_vol']).to_csv(out/'correlation_stress.csv',index=False)
 (out/'scenario_spec.json').write_text(json.dumps({'codes':CODES,'labels':LABELS,'actions':ACTIONS,'shocks':shocks,'cov':cov.tolist(),'stress_cov':stress.tolist()},ensure_ascii=False))

def attribution(R,out):
 f=pd.DataFrame({'market':R['510300'],'size_proxy':R['510500']-R['510300'],'dividend_proxy':R['510880']-R['510300'],'industry_proxy':R[e.GROUPS[4]].mean(axis=1)-R['510300'],'gold':R['518880'],'bond':R['511220']});d=pd.read_csv(out/'daily.csv',parse_dates=['date']);p=d.pivot(index='date',columns='config',values='nav').pct_change(fill_method=None);rows=[];coeff=[]
 for k in p:
  df=pd.concat([p[k].rename('ret'),f],axis=1).dropna();fit=sm.OLS(df.ret,sm.add_constant(df[f.columns])).fit(cov_type='HAC',cov_kwds={'maxlags':20});alpha=fit.params['const']*252;ci=fit.conf_int().loc['const']*252;rows.append((k,len(df),alpha,ci.iloc[0],ci.iloc[1],fit.pvalues['const'],fit.rsquared,df.ret.mean()*252));
  for col in f:coeff.append((k,col,fit.params[col],fit.params[col]*df[col].mean()*252))
 pd.DataFrame(rows,columns=['config','days','residual_alpha_ann','ci_low','ci_high','p','r2','arithmetic_return_ann']).to_csv(out/'attribution.csv',index=False);pd.DataFrame(coeff,columns=['config','factor','beta','contribution_ann']).to_csv(out/'factor_contributions.csv',index=False)

def audit(out):
 d=pd.read_csv(out/'daily.csv');o=pd.read_csv(out/'orders.csv',dtype={'code':str});opt=pd.read_csv(out/'optimizer.csv');a={'configs':d.config.nunique(),'daily_rows':len(d),'orders':len(o),'min_cash':float(d.cash.min()),'odd_buys':int((o.loc[o.side=='buy','units']%100!=0).sum()),'nonprior_signals':int((o.signal>=o.date).sum()),'same_day_both':int((o.groupby(['config','date','code']).side.nunique()>1).sum()),'solver':opt.status.value_counts().to_dict()};assert a['min_cash']>=-1e-6 and not any(a[k] for k in ['odd_buys','nonprior_signals','same_day_both']);(out/'audit.json').write_text(json.dumps(a,indent=2));return a

def main():
 p=argparse.ArgumentParser();p.add_argument('--v6',type=Path,required=True);p.add_argument('--out',type=Path,default=ROOT/'results');a=p.parse_args();out=a.out;out.mkdir(parents=True,exist_ok=True);f,checks=verify(a.v6);(out/'forward_status.json').write_text(json.dumps({'freeze':f,'checks':checks,'new_data_supplied':False,'days':0,'return':None},indent=2));data=e.load(a.v6/'frozen_etf.zip',a.v6/'prior_inputs.npz',a.v6/'stock_actions.csv',out);R=data[4];world(R,out);scenarios(R,out);g=pd.read_csv(a.v6/'results_final/gates.csv',index_col=0,parse_dates=True).reindex(R.index);g['rl']=rl(R,out);g.to_csv(out/'gates.csv');print('world, RL done',flush=True)
 configs=[(cap,m,0,'base') for cap in [5000,10000,30000,50000] for m in ['rotation','trend','jepa','half','hybrid','rl','static30','static60','static100','core10','core19','core28']]+[(10000,m,0,'stress') for m in ['rl','core10','core19','core28','rotation']];e.simulate(data,g,out,configs=configs);attribution(R,out);print(audit(out),flush=True)
if __name__=='__main__':main()
