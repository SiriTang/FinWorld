"""Additional latent-conditional model, paired bootstrap, grounded report and V0.6 handoff."""
import argparse,json
from pathlib import Path
import numpy as np,pandas as pd,torch,joblib
import engine as e
from research import CODES,ACTIONS,H,states,verify

def latent(v6,out):
 data=e.load(v6/'frozen_etf.zip',v6/'prior_inputs.npz',v6/'stock_actions.csv',out);R=data[4];idx=R.index;r=R[CODES].to_numpy();X=e.features(R);complete=np.isfinite(states(R).to_numpy()).all(1);paths={i:np.cumprod(1+r[i+1:i+H+1],axis=0) for i in range(60,len(idx)-H) if complete[i] and np.isfinite(r[i+1:i+H+1]).all()};rows=[];torch.set_num_threads(1)
 for yr in range(2020,2027):
  pack=joblib.load(v6/'results_final'/f'params_{yr}.joblib');xx=torch.tensor(np.clip((X-pack['xm'])/pack['xs'],-8,8),dtype=torch.float32);zs=[];trainend=idx.searchsorted(str(yr)+'-01-01')-20
  for seed in [17,29,43]:
   net=e.Net(X.shape[1]);net.load_state_dict(torch.load(v6/'results_final'/f'jepa_{yr}_{seed}.pt',weights_only=True));net.eval()
   with torch.no_grad():z=net(xx).numpy()
   sd=np.maximum(z[120:trainend].std(0),1e-5);zs.append((z-z[120:trainend].mean(0))/sd)
  z=np.concatenate(zs,axis=1)
  for i in range(idx.searchsorted('2020-01-01'),len(idx),H):
   if idx[i].year!=yr or i not in paths:continue
   past=np.array([j for j in paths if j+H<=i and j%H==0]);
   if len(past)<20:continue
   nn=past[np.argsort(np.sum((z[past]-z[i])**2,axis=1))[:min(30,len(past))]]
   for a,w in ACTIONS.items():
    actual=float((paths[i][-1]-1)@w);vals=(np.array([paths[j][-1] for j in nn])-1)@w;q=float(np.quantile(vals,.05));loss=actual-q;rows.append((str(idx[i].date()),a,'jepa_conditional',len(nn),actual,q,float(vals.mean()),float(max(.05*loss,-.95*loss)),int(actual<q)))
  if yr==2026:
   i=np.flatnonzero(complete)[-1];past=np.array([j for j in paths if j+H<=i and j%H==0]);nn=past[np.argsort(np.sum((z[past]-z[i])**2,axis=1))[:30]];p=np.array([paths[j] for j in nn]);np.savez_compressed(out/'latent_paths.npz',paths=p,dates=np.array([str(idx[j].date()) for j in nn]));latest=[]
   for a,w in ACTIONS.items():
    v=(p[:,-1]-1)@w;q=np.quantile(v,.05);latest.append((a,str(idx[i].date()),len(nn),v.mean(),q,v[v<=q].mean(),np.median(v),np.quantile(v,.95)))
   pd.DataFrame(latest,columns=['action','as_of','paths','mean','q05','tail_mean','median','q95']).to_csv(out/'latent_latest.csv',index=False)
 df=pd.DataFrame(rows,columns=['date','action','method','paths','actual','q05','mean','pinball','breach']);df.to_csv(out/'latent_eval.csv',index=False);df.groupby(['action','method']).agg(n=('breach','size'),breach_rate=('breach','mean'),pinball=('pinball','mean')).reset_index().to_csv(out/'latent_metrics.csv',index=False)

def paired(out):
 d=pd.read_csv(out/'daily.csv');p=d.pivot(index='date',columns='config',values='nav').pct_change(fill_method=None).dropna();risk=d.pivot(index='date',columns='config',values='risk_weight').reindex(p.index);rng=np.random.default_rng(701);rows=[];first=len(p)//2
 comparisons=[('rl','static30'),('rl','static60'),('rl','rotation'),('core10','hybrid'),('core19','hybrid'),('core28','hybrid'),('jepa','rotation')]
 for m,b in comparisons:
  k=f'10000_{m}_0_base';base=f'10000_{b}_0_base';a=p[k].to_numpy();bb=p[base].to_numpy();scale=risk[k].iloc[:first].mean()/max(risk[base].iloc[:first].mean(),1e-8)
  for mode,diff in [('raw',a-bb),('approx_exposure_matched_second_half',(a-bb*scale)[first:])]:
   n=len(diff);ix=(rng.integers(0,n,size=(2000,int(np.ceil(n/20))))[:,:,None]+np.arange(20))%n;draw=diff[ix.reshape(2000,-1)[:,:n]].mean(1)*252;rows.append((m,b,mode,scale,float(diff.mean()*252),*np.quantile(draw,[.025,.975]),n))
 pd.DataFrame(rows,columns=['model','benchmark','mode','scale','ann_diff','ci_low','ci_high','days']).to_csv(out/'paired.csv',index=False)

def report(out):
 m=pd.read_csv(out/'metrics.csv');h=pd.read_csv(out/'holdings.csv',dtype={'code':str});d=pd.read_csv(out/'daily.csv');o=pd.read_csv(out/'orders.csv',dtype={'code':str});de=pd.read_csv(out/'decisions.csv',dtype={'code':str});g=pd.read_csv(out/'gates.csv',index_col=0);a=pd.read_csv(out/'attribution.csv');rep={}
 for key in m.config:
  mr=m[m.config==key].iloc[0];ar=a[a.config==key].iloc[0];last=d[d.config==key].iloc[-1];held=h[h.config==key];trade=o[o.config==key].tail(5);dec=de[de.config==key];dec=dec[dec.signal==dec.signal.max()];rep[key]={'as_of':last.date,'nav':float(last.nav),'cash':float(last.cash),'risk_weight':float(last.risk_weight),'receivable':float(last.receivable),'total':float(mr.total),'annual':float(mr.annual),'max_dd':float(mr.max_dd),'fees':float(mr.fees),'alpha_residual':float(ar.residual_alpha_ann),'alpha_p':float(ar.p),'holdings':json.loads(held.to_json(orient='records')),'recent_trades':json.loads(trade.to_json(orient='records')),'last_decisions':json.loads(dec.to_json(orient='records')),'market_gates':{k:float(v) for k,v in g.iloc[-1].items()},'narrative':f'截至 {last.date}，历史模拟账户净值 {last.nav:.2f} 元，现金 {last.cash:.2f} 元，权益风险资产占比 {last.risk_weight:.1%}。累计费用 {mr.fees:.2f} 元，历史最大回撤 {mr.max_dd:.2%}。因子代理回归残差年化 {ar.residual_alpha_ann:.2%}（p={ar.p:.3f}），不等同于已验证Alpha。调仓解释使用记录的目标权重和股数，不推测未记录的模型理由。'}
 (out/'reports.json').write_text(json.dumps(rep,ensure_ascii=False));return rep
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--v6',type=Path,required=True);p.add_argument('--out',type=Path,default=Path('results'));a=p.parse_args();verify(a.v6);latent(a.v6,a.out);paired(a.out);report(a.out);print('diagnostics done')
