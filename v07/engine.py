import argparse,zipfile,json,glob,os,hashlib,math
from pathlib import Path
import numpy as np,pandas as pd
from scipy.optimize import milp,Bounds,LinearConstraint
from scipy.cluster.hierarchy import linkage,leaves_list
from scipy.spatial.distance import squareform
from scipy.special import logsumexp
from sklearn.linear_model import Ridge
import torch
from torch import nn
import joblib
ROOT=Path(__file__).resolve().parent
SPLITS={('511220','2023-01-16'):10,('512100','2022-09-05'):.36555,('512800','2025-07-07'):2,('512010','2021-06-28'):4,('512480','2021-03-29'):2,('512480','2026-07-03'):2,('512690','2021-05-17'):2,('515220','2024-04-12'):2,('159928','2021-06-25'):4,('159995','2026-07-07'):2}
GROUPS=[['510300','510500','510050','159915','512100'],['518880','159934'],['511010','511260','511220'],['510880','515180'],['512880','512800','512010','512480','512690','515220','512400','159928','159995','512660']]
CUTOFF='2026-12-16'
def load(etf,prior,actions,out):
 z=zipfile.ZipFile(etf); manifest=json.loads(z.read('manifest.json')); codes=list(manifest['watchlist']);raw={c:pd.read_csv(z.open('raw/'+c+'.csv'),parse_dates=['date']).set_index('date').sort_index() for c in codes};idx=raw['510300'].index; C=pd.DataFrame({c:d.close for c,d in raw.items()},index=idx);O=pd.DataFrame({c:d.open for c,d in raw.items()},index=idx);A=pd.DataFrame({c:d.amount for c,d in raw.items()},index=idx);F=C.copy()*0+1;D=C.copy()*0;D=D.fillna(0);F=F.fillna(1);ev=[]
 detail=pd.read_csv(z.open('dividends/all_funds.csv'),dtype={'基金代码':str});detail={(r['基金代码'],str(r['除息日期'])):r for _,r in detail.iterrows()}
 for (c,dt),f in SPLITS.items():
  if pd.Timestamp(dt) in idx:F.loc[dt,c]=f
 for c in codes:
  fn=f'dividend_cumulative/{c}.csv'
  if fn not in z.namelist():continue
  v=pd.read_csv(z.open(fn),parse_dates=['日期']).sort_values('日期');amt=v['累计分红'].diff();
  if len(v):amt.iloc[0]=v['累计分红'].iloc[0]
  for dt,a in zip(v['日期'],amt):
   if dt not in idx or dt<raw[c].index.min() or not a>0:continue
   rec=detail.get((c,str(dt.date()))); exact=rec is not None and abs(float(rec['分红'])-a)<1e-6; j=idx.searchsorted(pd.Timestamp(rec['分红发放日'])) if exact else idx.get_loc(dt)+5;j=max(j,idx.get_loc(dt));D.loc[dt,c]+=a;ev.append((c,dt,a,j,exact))
 prev=C.ffill().shift(); R=(C+D)*F/prev-1; gap=(O*F+D*F)/prev-1; audit=pd.DataFrame({'code':codes,'raw_rows':[len(raw[c]) for c in codes],'large_raw_gaps':((O/prev-1).abs()>.2).sum().values,'large_repaired_gaps':(gap.abs()>.2).sum().values,'first':C.apply(lambda x:x.first_valid_index()).values,'last':C.apply(lambda x:x.last_valid_index()).values});audit.to_csv(out/'data_audit.csv',index=False);pd.DataFrame(ev,columns=['code','ex_date','amount','pay_index','exact']).to_csv(out/'etf_actions.csv',index=False);pd.DataFrame([(c,dt,f) for (c,dt),f in SPLITS.items()],columns=['code','effective_date','ratio']).to_csv(out/'splits.csv',index=False)
 # no forward fill for return signals; missing explicitly represented
 tr=(1+R.fillna(0)).cumprod().where(C.notna()); eligible=C.notna()&(C.rolling(61).count()==61)&(A.rolling(20,min_periods=15).median()>1e6)
 p=np.load(prior,allow_pickle=True);assert list(pd.DatetimeIndex(p['dates']))==list(idx[:len(p['dates'])]);sc=list(p['codes']);orig=p['eligible_original'].any(axis=0);sc=[c for c,b in zip(sc,orig) if b];sel=np.flatnonzero(orig);stockO=pd.DataFrame(p['O'][:,sel],index=pd.DatetimeIndex(p['dates']),columns=sc).reindex(idx);stockC=pd.DataFrame(p['C'][:,sel],index=pd.DatetimeIndex(p['dates']),columns=sc).reindex(idx);score=pd.DataFrame(p['original_20'][:,sel],index=pd.DatetimeIndex(p['dates']),columns=sc).reindex(idx);stockelig=pd.DataFrame(p['eligible_original'][:,sel],index=pd.DatetimeIndex(p['dates']),columns=sc).reindex(idx,fill_value=False)
 ac=pd.read_csv(actions,dtype={'code':str});return idx,codes,C,O,R,F,D,ev,tr,eligible,sc,stockC,stockO,score,stockelig,ac
class Net(nn.Module):
 def __init__(self,d):
  super().__init__();self.enc=nn.Sequential(nn.Linear(d,64),nn.LayerNorm(64),nn.GELU(),nn.Linear(64,8));self.pred=nn.Sequential(nn.Linear(8,32),nn.GELU(),nn.Linear(32,8))
 def forward(self,x):return self.enc(x)
def hmmfit(x):
 # diagonal Gaussian HMM, EM on past only
 q=np.quantile(x[:,1],.6);lab=x[:,1]>q;mu=np.stack([x[~lab].mean(0),x[lab].mean(0)]);var=np.stack([x[~lab].var(0),x[lab].var(0)])+.1;T=np.array([[.96,.04],[.06,.94]]);pi=np.array([.5,.5]);
 for it in range(12):
  L=-.5*((x[:,None,:]-mu)**2/var+np.log(2*np.pi*var)).sum(2);E=np.exp(L-L.max(1,keepdims=True));f=np.empty_like(E);b=np.ones_like(E);scale=np.empty(len(x));f[0]=pi*E[0];scale[0]=f[0].sum();f[0]/=scale[0]
  for i in range(1,len(x)):f[i]=(f[i-1]@T)*E[i];scale[i]=f[i].sum();f[i]/=scale[i]
  for i in range(len(x)-2,-1,-1):b[i]=T@(E[i+1]*b[i+1])/scale[i+1]
  g=f*b;g/=g.sum(1,keepdims=True);xi=f[:-1,:,None]*T[None,:,:]*(E[1:]*b[1:])[:,None,:]/scale[1:,None,None];T=xi.sum(0)+.01;T/=T.sum(1,keepdims=True);pi=g[0];mu=g.T@x/g.sum(0)[:,None];var=np.maximum((g[:,:,None]*(x[:,None,:]-mu)**2).sum(0)/g.sum(0)[:,None],.02)
 return mu,var,T,pi
def hmmfilter(x,params):
 mu,var,T,pi=params;L=-.5*((x[:,None,:]-mu)**2/var+np.log(2*np.pi*var)).sum(2);E=np.exp(L-L.max(1,keepdims=True));p=pi;out=[]
 for e in E:p=(p@T)*e;p/=p.sum();out.append(p[np.argmax(mu[:,1])])
 return np.array(out)
def features(R):
 # each date uses trailing ETF returns, volatility, momentum, missing flags
 z=pd.concat([R.rolling(5,min_periods=5).sum(),R.rolling(20,min_periods=15).sum(),R.rolling(20,min_periods=15).std(),R.rolling(60,min_periods=45).sum()],axis=1).to_numpy();return np.hstack([np.nan_to_num(z),np.isnan(z).astype(float)])
def train(idx,R,out,paper=False):
 torch.set_num_threads(1);X=features(R);Y=R['510300'].rolling(20).sum().shift(-20).to_numpy();h=pd.DataFrame({'r':R['510300'].rolling(5).sum(),'v':R['510300'].rolling(20).std()}).fillna(0).to_numpy();g=pd.DataFrame(index=idx,columns=['trend','vol','hmm','jepa'],dtype=float);g['trend']=np.where((1+R['510300'].fillna(0)).rolling(120).apply(np.prod,raw=True)>1,1,.4);g['vol']=np.clip(.15/(R['510300'].rolling(60).std()*np.sqrt(252)),.3,1); diag=[];preds=[]
 for yr in ([2026] if paper else range(2020,2027)):
  t=np.flatnonzero(idx.year==yr); start=np.searchsorted(idx,pd.Timestamp(f'{yr}-01-01'));end=start-20; ids=np.arange(120,end); split=int(len(ids)*.8);trainid=ids[:split-20];valid=ids[split:];test=t[t+20<len(idx)];
  if paper:
   pack=joblib.load(out/'frozen_params.joblib');hm=pack['hmm'];hs=pack['hs'];xm=pack['xm'];xs=pack['xs'];xx=np.clip((X-xm)/xs,-8,8);g['hmm']=1-.65*hmmfilter((h-hs[0])/hs[1],hm);ps=[]
   for seed in [17,29,43]:
    net=Net(X.shape[1]);net.load_state_dict(torch.load(out/f'jepa_2026_{seed}.pt',weights_only=True));net.eval();probe,scale=pack['probes'][seed];
    with torch.no_grad():z=net(torch.tensor(xx,dtype=torch.float32)).numpy()
    ps.append(np.clip(.65+.35*probe.predict(z)/scale,.3,1))
   g['jepa']=np.mean(ps,axis=0);break
  xm=X[trainid].mean(0);xs=np.maximum(X[trainid].std(0),1e-5);xx=np.clip((X-xm)/xs,-8,8);xt=torch.tensor(xx,dtype=torch.float32);hs=(h[ids].mean(0),np.maximum(h[ids].std(0),1e-6));hm=hmmfit((h[ids]-hs[0])/hs[1]);g.loc[idx[t],'hmm']=1-.65*hmmfilter((h[:t[-1]+1]-hs[0])/hs[1],hm)[t];pack={'hmm':hm,'hs':hs,'xm':xm,'xs':xs,'probes':{}};ps=[]
  for seed in [17,29,43]:
   torch.manual_seed(seed);rng=np.random.default_rng(seed);net=Net(X.shape[1]);opt=torch.optim.AdamW(net.parameters(),lr=.001);best=float('inf');state=None
   for epoch in range(12):
    for b in np.array_split(rng.permutation(trainid),max(1,len(trainid)//128)):
     z=net(xt[b]);future=net(xt[b+20]);pred=net.pred(z);v=torch.cat([z,future]);std=(v.var(0,unbiased=False)+1e-4).sqrt();cv=(v-v.mean(0)).T@(v-v.mean(0))/max(len(v)-1,1);loss=(pred-future).square().mean()+.8*torch.relu(1-std).mean()+.04*(cv-torch.diag(torch.diag(cv))).square().mean();opt.zero_grad();loss.backward();opt.step()
    with torch.no_grad():
     vz=net(xt[valid]);vf=net(xt[valid+20]);vl=((net.pred(vz)-vf)**2).mean().item()+.8*torch.relu(1-(vz.var(0)+1e-4).sqrt()).mean().item()
    if vl<best:best=vl;state={k:v.detach().clone() for k,v in net.state_dict().items()};be=epoch+1
   net.load_state_dict(state);torch.save(state,out/f'jepa_{yr}_{seed}.pt');
   with torch.no_grad():z=net(xt).numpy();pr=net.pred(torch.tensor(z)).numpy()
   scalez=np.maximum(z[trainid].std(0),1e-5);mse=np.mean(((pr[test]-z[test+20])/scalez)**2);persist=np.mean(((z[test]-z[test+20])/scalez)**2);s=np.linalg.svd(z[trainid]-z[trainid].mean(0),compute_uv=False);s=s/s.sum();rank=np.exp(-(s*np.log(s+1e-12)).sum());probe=Ridge(alpha=50).fit(z[ids],Y[ids]);pry=probe.predict(z);scale=max(np.std(pry[ids]),.005);ps.append(np.clip(.65+.35*pry[t]/scale,.3,1));pack['probes'][seed]=(probe,scale);diag.append((yr,seed,be,mse,persist,rank,np.corrcoef(pry[test],Y[test])[0,1]));preds.extend((str(idx[i].date()),seed,pry[i],Y[i]) for i in test)
  g.loc[idx[t],'jepa']=np.mean(ps,axis=0);joblib.dump(pack,out/f'params_{yr}.joblib');
  if yr==2026:joblib.dump(pack,out/'frozen_params.joblib')
  print('trained',yr,flush=True)
 if not paper:pd.DataFrame(diag,columns=['year','seed','best_epoch','mse','persist','rank','return_corr']).to_csv(out/'jepa.csv',index=False);pd.DataFrame(preds,columns=['date','seed','prediction','actual']).to_csv(out/'jepa_predictions.csv',index=False)
 return g.fillna(.65)
def rp(cov):
 w=np.ones(len(cov))/len(cov);v=np.maximum(np.diag(cov),1e-8);x=1/np.sqrt(v)
 for _ in range(60):
  for i in range(len(x)):
   b=cov[i]@x-cov[i,i]*x[i];x[i]=2/(np.sqrt(b*b+4*v[i])+b)
 return x/x.sum()
def hrp(cov):
 n=len(cov)
 if n==1:return np.ones(1)
 sd=np.sqrt(np.diag(cov));corr=np.clip(cov/np.outer(sd,sd),-1,1);d=np.sqrt(np.maximum(0,(1-corr)/2));np.fill_diagonal(d,0);order=list(leaves_list(linkage(squareform(d,checks=False),method='single')));w=np.ones(n);clusters=[order]
 def cv(c):
  v=cov[np.ix_(c,c)];x=1/np.diag(v);x/=x.sum();return x@v@x
 while clusters:
  new=[]
  for cl in clusters:
   if len(cl)<2:continue
   a,b=cl[:len(cl)//2],cl[len(cl)//2:];al=cv(b)/(cv(a)+cv(b));w[a]*=al;w[b]*=1-al;new.extend([a,b])
  clusters=new
 return w/w.sum()
# MILP final integer lot counts x, deviation d, absolute turnover u, transaction flag b, fee f. cash budget and per-asset caps.
def integer_plan(price,held,w,nav,available,comm,slip,minimum=5):
 n=len(price);lot=100*price;target=w*nav;old=held//100;odd=held%100;# keep odd remainder for planned positive positions, otherwise liquidate at execution; conservative budget subtract odd mark
 limit=np.minimum(np.floor((nav*.42)/lot),np.floor(nav/lot));limit=np.where(w>0,limit,0);limit=np.maximum(limit,0);M=np.maximum(limit,old)+1;N=5*n;c=np.r_[np.zeros(n),np.ones(n)/nav,np.full(n,.001)/nav,np.full(n,0.),np.full(n,2.)/nav];lo=np.zeros(N);hi=np.r_[limit,np.full(n,np.inf),M*lot,np.ones(n),np.full(n,np.inf)];rows=[];ubs=[]
 def add(vals,b):
  row=np.zeros(N)
  for j,v in vals.items():row[j]=v
  rows.append(row);ubs.append(b)
 for j in range(n):
  add({j:lot[j],n+j:-1},target[j]);add({j:-lot[j],n+j:-1},-target[j]);add({j:lot[j],2*n+j:-1},old[j]*lot[j]);add({j:-lot[j],2*n+j:-1},-old[j]*lot[j]);add({2*n+j:1,3*n+j:-M[j]*lot[j]},0);add({3*n+j:minimum,4*n+j:-1},0);add({2*n+j:comm,4*n+j:-1},0)
 # investable cash + currently held assets, less cash reserve & expected slippage
 add({**{j:lot[j] for j in range(n)},**{2*n+j:slip for j in range(n)},**{4*n+j:1 for j in range(n)}},max(0,min(available,nav*.98)-odd@price))
 res=milp(c,integrality=np.r_[np.ones(n),np.zeros(2*n),np.ones(n),np.zeros(n)],bounds=Bounds(lo,hi),constraints=LinearConstraint(np.array(rows),-np.inf,np.array(ubs)),options={'time_limit':.12,'mip_rel_gap':.005});
 if res.x is None:return np.floor(target/lot).astype(int)*100,'fallback'
 return np.rint(res.x[:n]).astype(int)*100,('optimal' if res.status==0 else 'feasible')
def simulate(data,g,out,paper=False,configs=None):
 idx,codes,C,O,R,F,D,ev,tr,eligible,sc,stockC,stockO,score,stockelig,ac=data;allc=codes+sc;n=len(codes);m=len(allc);T=len(idx);mark=pd.concat([C,stockC],axis=1).ffill().fillna(0).to_numpy();op=pd.concat([O,stockO],axis=1).to_numpy();ff=F.to_numpy();dd=D.to_numpy();r=R.to_numpy();elig=eligible.to_numpy();mom=(tr/tr.shift(60)-1).to_numpy();sv=score.to_numpy();se=stockelig.to_numpy();gr=[[codes.index(c) for c in a] for a in GROUPS];start=idx.searchsorted(pd.Timestamp(CUTOFF),side='right') if paper else idx.searchsorted('2020-01-01');date=lambda i:str(idx[i].date());events={};acts={k:{} for k in ['record','ex','pay','listing']}
 for c,dt,a,j,exact in ev:events.setdefault(idx.get_loc(dt),[]).append((codes.index(c),a,j))
 for k,row in enumerate(ac.itertuples(index=False)):
  if row.code not in sc:continue
  j=n+sc.index(row.code)
  for e in acts:acts[e].setdefault(idx.searchsorted(pd.Timestamp(getattr(row,e))),[]).append((k,j,row))
 cfg=[(cap,model,0,'base') for cap in [5000,10000,30000,50000] for model in ['equal_floor','equal','rp','hrp','trend','vol','hmm','jepa','half','rotation','hybrid']];cfg += [(10000,model,off,cost) for model in ['equal','rp','hrp','trend','vol','hmm','jepa','half','rotation','hybrid'] for off,cost in [(10,'base'),(0,'stress')]]
 if paper:cfg=[(10000,model,0,'base') for model in ['equal','rp','hrp','trend','vol','hmm','jepa','half','rotation']]
 if configs is not None:cfg=configs
 metrics=[];daily=[];orders=[];optlog=[];decisions=[];holdings=[];gates=g.to_numpy();gn=list(g.columns);risksets=set(gr[0]+gr[3]+gr[4]);
 for cap,model,offset,costmode in cfg:
  key=f'{cap}_{model}_{offset}_{costmode}';cash=float(cap);units=np.zeros(m,dtype=int);bonus=np.zeros(m,dtype=int);due={};ent={};targets=None;sig=None;fees=0.;divs=0.;navs=[];exps=[];cs=[];bond=[];turnover=0.;comm=.00025 if costmode=='base' else .0005;slip=.001 if costmode=='base' else .003;nt=0
  for i in range(start,T):
   if np.any(ff[i]!=1):
    units[:n]=np.floor(units[:n]*ff[i]+1e-8).astype(int)
    if targets is not None:targets[:n]=np.floor(targets[:n]*ff[i]/100).astype(int)*100
   ref=mark[i-1].copy();ref[:n]=ref[:n]/ff[i]-dd[i]
   for j,a,pay in events.get(i,[]):
    v=units[j]*a;due[pay]=due.get(pay,0)+v;divs+=v
   for k,j,row in acts['ex'].get(i,[]):
    q=ent.get(k,0);b=int(np.floor(q*row.ratio+1e-9));bonus[j]+=b;v=q*row.div;pay=idx.searchsorted(pd.Timestamp(row.pay));due[pay]=due.get(pay,0)+v;divs+=v;ref[j]=max((ref[j]-row.div)/(1+row.ratio),.001)
    if targets is not None:targets[j]=int(targets[j]*(1+row.ratio)//100)*100
   for k,j,row in acts['listing'].get(i,[]):
    b=int(np.floor(ent.get(k,0)*row.ratio+1e-9));bonus[j]-=b;units[j]+=b
   cash+=due.pop(i,0.)
   if targets is not None:
    gap=np.divide(op[i],ref,out=np.ones(m),where=ref>0)-1;valid=np.isfinite(op[i])&(op[i]>0)&(ref>0)&(abs(gap)<np.r_[np.full(n,.095),np.full(m-n,.048)]);sellset=set()
    for j in np.flatnonzero((units+bonus>targets)&valid):
     q=min(units[j],max(0,units[j]+bonus[j]-targets[j]));q=q if targets[j]==0 else q//100*100
     if q<=0:continue
     price=op[i,j]*(1-slip);gross=q*price;fee=max(5,comm*gross)+(gross*(.001 if idx[i]<pd.Timestamp('2023-08-28') else .0005) if j>=n else 0)
     if gross<=fee:continue
     cash+=gross-fee;units[j]-=q;fees+=fee+q*op[i,j]*slip;turnover+=gross;nt+=1;sellset.add(j);orders.append((key,date(sig),date(i),allc[j],'sell',q,price,fee,cash))
    for j in np.argsort(-(targets*ref)):
     if not valid[j] or j in sellset:continue
     q=max(0,targets[j]-units[j]-bonus[j])//100*100;price=op[i,j]*(1+slip);q=min(q,int(max(0,cash-5)//(price*100))*100)
     while q>0 and q*price+max(5,comm*q*price)>cash+1e-8:q-=100
     if q<=0:continue
     gross=q*price;fee=max(5,comm*gross);cash-=gross+fee;units[j]+=q;fees+=fee+q*op[i,j]*slip;turnover+=gross;nt+=1;orders.append((key,date(sig),date(i),allc[j],'buy',q,price,fee,cash))
    targets=None
   for k,j,row in acts['record'].get(i,[]):ent[k]=int(units[j]+bonus[j])
   val=(units+bonus)*mark[i];nav=cash+val.sum()+sum(due.values());risk=val[list(risksets)].sum()+val[n:].sum();exps.append(risk/nav);cs.append(cash/nav);bond.append(val[gr[2]].sum()/nav);navs.append(nav);daily.append((key,date(i),nav,cash,sum(due.values()),risk/nav,val[n:].sum()/nav));assert cash>=-1e-6 and (units>=0).all() and (bonus>=0).all()
   if i==T-1:
    holdings.extend((key,date(i),allc[j],int(units[j]),int(bonus[j]),float(mark[i,j]),float(val[j]),float(val[j]/nav)) for j in np.flatnonzero(units+bonus))
   if i==T-1 or i<start+offset or (i-start-offset)%20:continue
   w=np.zeros(m);chosen=[];sig=i
   for gi,ks in enumerate(gr):
    avail=[j for j in ks if elig[i,j] and mark[i,j]*100+5<=nav*.42]
    if not avail:continue
    if gi==4 and model not in ['equal','equal_floor','rp','hrp']:
     j=max(avail,key=lambda j:np.nan_to_num(mom[i,j],nan=-10)+(.1 if units[j]>0 else 0))
    else:j=avail[0]
    chosen.append((gi,j));w[j]=.19
   if model in ['rp','hrp'] and chosen:
    js=[j for gi,j in chosen];rr=r[max(0,i-125):i+1,js];cov=np.atleast_2d(np.cov(np.nan_to_num(rr),rowvar=False));cov=.9*cov+.1*np.diag(np.diag(cov))+np.eye(len(js))*1e-7;ww=rp(cov) if model=='rp' else hrp(cov);w[js]=np.minimum(ww*.95,.40)
   if model in ['trend','vol','hmm','jepa','half','rl','static30','static60','static100']:
    scale={'half':.5,'static30':.3,'static60':.6,'static100':1.}.get(model)
    if scale is None:scale=gates[i,gn.index(model)]
    for j in risksets:w[j]*=scale
   if model in ['hybrid','core10','core19','core28']:
    for j in gr[4]:w[j]=0
    budget={'hybrid':.19,'core10':.10,'core19':.19,'core28':.28}[model]
    if model!='hybrid':
     weights={'core10':[.25,.20,.25,.15],'core19':[.22,.18,.20,.16],'core28':[.22,.15,.15,.15]}[model]
     for gi,j in chosen:
      if gi<4:w[j]=weights[gi]
     for j in risksets:w[j]*=gates[i,gn.index('trend')]
     budget*=gates[i,gn.index('trend')]
    cand=np.flatnonzero(se[i]&np.isfinite(sv[i])&(mark[i,n:]*100+5<=nav*budget))
    if len(cand):
     j=cand[np.argmax(sv[i,cand]+np.where(units[n+cand]>0,.005,0))];w[n+j]=budget
   js=np.flatnonzero(((w>0)|(units+bonus>0))&(mark[i]>0));targets=np.zeros(m,dtype=int)
   if len(js):
    if model=='equal_floor':targets[js]=np.floor(nav*w[js]/(100*mark[i,js])).astype(int)*100;status='floor'
    else:targets[js],status=integer_plan(mark[i,js],(units+bonus)[js],w[js],nav,cash+val.sum(),comm,slip)
    targets=np.where((targets>0)&(abs(targets-units-bonus)*mark[i]<max(250,nav*.02)),units+bonus,targets);optlog.append((key,date(i),status));decisions.extend((key,date(i),allc[j],float(w[j]),int(units[j]+bonus[j]),int(targets[j]),float(mark[i,j]),status) for j in js)
  v=np.asarray(navs);rr=v[1:]/v[:-1]-1;metrics.append(dict(config=key,capital=cap,model=model,offset=offset,cost=costmode,total=v[-1]/cap-1,annual=(v[-1]/cap)**(252/len(v))-1,max_dd=(v/np.maximum.accumulate(np.r_[cap,v])[1:]-1).min(),vol=rr.std()*np.sqrt(252) if len(rr) else 0,sharpe=rr.mean()/rr.std()*np.sqrt(252) if len(rr) and rr.std()>0 else 0,fees=fees,dividends=divs,trades=nt,turnover=turnover,mean_risk=np.mean(exps),mean_cash=np.mean(cs),mean_bond=np.mean(bond)));print(key,round(metrics[-1]['total'],4),flush=True)
 pd.DataFrame(metrics).to_csv(out/'metrics.csv',index=False);pd.DataFrame(daily,columns=['config','date','nav','cash','receivable','risk_weight','stock_weight']).to_csv(out/'daily.csv',index=False);pd.DataFrame(orders,columns=['config','signal','date','code','side','units','price','fee','cash']).to_csv(out/'orders.csv',index=False);pd.DataFrame(optlog,columns=['config','date','status']).to_csv(out/'optimizer.csv',index=False);pd.DataFrame(decisions,columns=['config','signal','code','target_weight','held_units','target_units','signal_close','solver']).to_csv(out/'decisions.csv',index=False);pd.DataFrame(holdings,columns=['config','date','code','units','pending_bonus','mark','value','weight']).to_csv(out/'holdings.csv',index=False)
def bootstrap(out):
 d=pd.read_csv(out/'daily.csv');p=d.pivot(index='date',columns='config',values='nav').pct_change().dropna();rng=np.random.default_rng(20261216);n=len(p);B=2000;L=20;ix=(rng.integers(0,n,size=(B,int(np.ceil(n/L))))[:,:,None]+np.arange(L))%n;ix=ix.reshape(B,-1)[:,:n];rows=[];risk=d.pivot(index='date',columns='config',values='risk_weight').reindex(p.index);first=n//2
 for model in ['rp','hrp','trend','vol','hmm','jepa','half','rotation','hybrid']:
  benchmark='rotation' if model in ['trend','vol','hmm','jepa','half'] else 'equal';base=p[f'10000_{benchmark}_0_base'];key=f'10000_{model}_0_base';a=p[key];scale=risk[key].iloc[:first].mean()/max(risk[f'10000_{benchmark}_0_base'].iloc[:first].mean(),1e-8);diff=(a-base*scale).iloc[first:].to_numpy();nn=len(diff);i2=(rng.integers(0,nn,size=(B,int(np.ceil(nn/L))))[:,:,None]+np.arange(L))%nn;i2=i2.reshape(B,-1)[:,:nn];bs=diff[i2].mean(1)*252;raw=(a-base).to_numpy();br=raw[ix].mean(1)*252;rows.append(dict(model=model,benchmark=benchmark,scale=scale,matched_ann=diff.mean()*252,matched_lo=np.quantile(bs,.025),matched_hi=np.quantile(bs,.975),raw_ann=raw.mean()*252,raw_lo=np.quantile(br,.025),raw_hi=np.quantile(br,.975),block=L,replicates=B))
 pd.DataFrame(rows).to_csv(out/'bootstrap.csv',index=False)
def main():
 p=argparse.ArgumentParser();p.add_argument('--etf',required=True);p.add_argument('--prior',default=str(ROOT/'prior_inputs.npz'));p.add_argument('--actions',default=str(ROOT/'stock_actions.csv'));p.add_argument('--out',default=str(ROOT/'results'));p.add_argument('--paper',action='store_true');p.add_argument('--reuse',action='store_true');a=p.parse_args();out=Path(a.out);out.mkdir(parents=True,exist_ok=True);data=load(a.etf,a.prior,a.actions,out);idx=data[0];R=data[4]
 if a.paper and not (idx>pd.Timestamp(CUTOFF)).any():print('No independent post-cutoff data');return
 if a.reuse:g=pd.read_csv(out/'gates.csv',index_col=0,parse_dates=True)
 else:g=train(idx,R,out,a.paper);g.to_csv(out/'gates.csv')
 simulate(data,g,out,a.paper)
 if not a.paper:bootstrap(out)
if __name__=='__main__':main()
