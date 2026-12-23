"""V1.3: historical cross-asset predictive embeddings and decision-value study.
No market downloads, generated quotes, broker orders or LLM calls.
"""
from __future__ import annotations
import argparse, itertools, json, math, os, sqlite3, time
from pathlib import Path
from contextlib import closing
os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
os.environ.setdefault('OMP_NUM_THREADS','1')
import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import linkage, leaves_list
from scipy.spatial.distance import squareform
from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA
from sklearn.linear_model import Ridge
from threadpoolctl import threadpool_limits
from research12 import Encoder, effrank, INDUSTRIES, CODES
from platform10 import frozen, filehash, ROOT
from daily11 import json_write
END='2026-12-15'
YEARS=(2022,2023,2024,2025,2026)
HORIZONS=(5,20,60)
SEEDS=(17,29,43)
ETF=['510300','518880','511010','510880','512880']
FUTURES=['AU0','AG0','CU0','AL0','RB0','I0','M0','C0','SC0','IF0','IC0','T0']
NETWORK=['E:'+x for x in ETF]+['S:breadth','F:CU0','F:RB0','F:M0','F:SC0','G:Au99.99','B:wealth']
MODELS=['mean','ridge','jepa_etf','jepa_single','jepa_no_graph','jepa_graph']
STRATEGIES=['equal','risk_parity','hrp','trend','historical_scenario','ridge_action','world_action']
CAPITALS=(5000,10000,30000,50000)
COSTS={'base':(.0003,.001),'stress':(.001,.003)}
# 20% increments; max single ETF 60%; explicit cash; identical fixed menu all action models.
ACTIONS=np.array([v for v in itertools.product(range(4),repeat=5) if sum(v)<=5],float)/5
ACTIONS=ACTIONS[np.lexsort(ACTIONS.T[::-1])]
def day(d):return str(pd.Timestamp(d).date())
def connect(db):return sqlite3.connect(Path(db).resolve().as_uri()+'?mode=ro',uri=True)
def read(db):
    with closing(connect(db)) as c:
        counts=[dict(zip(['kind','variant','symbols','rows','start','end'],r)) for r in c.execute('select kind,variant,count(distinct symbol),count(*),min(date),max(date) from bars where date<=? group by 1,2',(END,))]
        def load(kind):
            return pd.read_sql_query("select date,symbol,open,close from bars where kind=? and variant='raw' and date<=? order by date,symbol",c,params=[kind,END])
        e=load('ETF'); f=load('futures_continuous'); i=load('industry_index'); g=load('metal_spot'); s=load('stock')
        b=pd.read_sql_query("select date,value from series where kind='bond_index' and symbol='chinabond_wealth' and date<=? order by date",c,params=[END])
    if any(x.empty for x in (e,f,i,g,s,b)):raise ValueError('all five private asset classes required; do not substitute data')
    cal=pd.DatetimeIndex(e.loc[e.symbol=='510300','date'])
    if not cal.is_monotonic_increasing or cal.has_duplicates:raise ValueError('invalid observed calendar')
    def panel(df,field,codes,prefix):
        p=df.pivot(index='date',columns='symbol',values=field);p.index=pd.to_datetime(p.index)
        p=p.reindex(index=cal,columns=codes)
        if (p<=0).any().any():raise ValueError('nonpositive raw observation')
        p.columns=[prefix+x for x in codes];return p
    # All observed raw stocks in archive (includes historical delisted); adjacent sessions only.
    sp=panel(s,'close',sorted(s.symbol.unique()),'S:')
    sr=np.log(sp).diff();n=sr.notna().sum(axis=1)
    stock=sr.clip(-.15,.15).median(axis=1).where(n>=30).rename('S:breadth')
    ep=panel(e,'close',CODES,'E:');op=panel(e,'open',ETF,'');cl=ep[['E:'+x for x in ETF]].copy();cl.columns=ETF
    fp=panel(f,'close',sorted(f.symbol.unique()),'F:');ip=panel(i,'close',INDUSTRIES,'I:')
    gp=panel(g,'close',['Au99.99'],'G:')
    bp=b.set_index(pd.to_datetime(b.date)).value.reindex(cal).rename('B:wealth')
    # Futures, metal, bond publication timestamps not verified: one observed equity-session lag.
    # No forward/back-fill; missing and roll jumps stay observable as uncertainty.
    rx=pd.concat([np.log(ep).diff(),stock,np.log(fp).diff().shift(1),np.log(ip).diff(),np.log(gp).diff().shift(1),np.log(bp).diff().shift(1)],axis=1)
    raw_context=rx.copy();rx=rx.clip(-.15,.15)
    meta={'calendar_sessions':len(cal),'start':day(cal[0]),'end':day(cal[-1]),'counts':counts,'stock_symbols':sp.shape[1],
          'stock_adjacent_observations':int(sr.notna().sum().sum()),'context_nodes':list(rx.columns),'futures_nodes':len(fp.columns),
          'bond_rows':len(b),'metal_rows':len(g),'stock_min_daily_observations':30,'missing_fraction':float(rx.isna().mean().mean()),
          'clipped_feature_obs':int((raw_context.abs()>.15).sum().sum()),'source':'user supplied SQLite snapshot; raw close/open, historical stock coverage retrospective; no verified total returns or point-in-time membership'}
    return rx,op,cl,n,meta
def corr_window(a):
    """Pairwise observed correlation, minimum 30 paired sessions, zeros only for unavailable edges."""
    ok=np.isfinite(a).astype(float);x=np.nan_to_num(a,nan=0.)
    n=ok.T@ok; sx=x.T@ok; sy=sx.T; ss=(x*x).T@ok
    nn=np.maximum(n,1); cv=x.T@x-sx*sy/nn
    vx=np.maximum(ss-sx*sx/nn,0);vy=vx.T;den=np.sqrt(vx*vy)
    out=np.divide(cv,den,out=np.zeros_like(cv),where=(den>1e-12)&(n>=30))
    np.fill_diagonal(out,0);return np.clip(out,-1,1),n
def build_features(r):
    a=[];names=[]
    for h in HORIZONS:
        # minimum 80% actual observations; missing flags and coverage, no future-dependent fill
        m=math.ceil(h*.8); roll=r.rolling(h,min_periods=m)
        for k,v in [('sum',roll.sum()),('vol',roll.std()),('coverage',r.notna().rolling(h,min_periods=1).mean())]:
            a.append(v.to_numpy());names.extend([(h,k,c) for c in r.columns])
    vals=np.concatenate(a,axis=1);x=np.concatenate([np.nan_to_num(vals,nan=0.),np.isnan(vals).astype(float)],axis=1)
    return x,names
def graph_features(r):
    a=r[NETWORK].to_numpy();m=len(NETWORK);out=np.zeros((len(r),m*(m-1)//2+2*m));tri=np.triu_indices(m,1)
    last=None; matrices=[]
    for t in range(len(r)):
        c,n=corr_window(a[max(0,t-59):t+1]);v=np.nan_to_num(a[max(0,t-4):t+1],nan=0.).sum(0)
        # Shrink towards zero for sparse edges. Signed diffusion and sum absolute connections.
        c=c*n/(n+20);d=np.abs(c).sum(1)
        out[t]=np.r_[c[tri],np.divide(c@v,d,out=np.zeros(m),where=d>0),d]
        if t%20==0 or t==len(r)-1:matrices.append({'date':day(r.index[t]),'matrix':c.tolist(),'pair_counts':n.astype(int).tolist()})
    return out,matrices
def targets(op,r):
    targets={}; latent={}
    for h in HORIZONS:
        # Signal at t close; entry at t+1 open, exit at t+h+1 open, h daily intervals.
        ret=op.shift(-(h+1))/op.shift(-1)-1
        vol=np.log(op).diff().rolling(h,min_periods=h).std().shift(-(h+1))*np.sqrt(252)
        targets[h]=np.c_[ret.to_numpy(),vol.to_numpy()]
        # Joint future state comprises the ETF execution outcomes plus nontradeable cross-asset future observed returns.
        aux=r[['S:breadth','F:CU0','F:RB0','F:M0','F:SC0','G:Au99.99','B:wealth']].rolling(h,min_periods=math.ceil(.8*h)).sum().shift(-h)
        latent[h]=np.c_[targets[h],aux.to_numpy()]
    return targets,latent
def fold_indices(idx,year,eligible):
    ids=np.arange(len(idx));first=idx.searchsorted(pd.Timestamp(f'{year}-01-01'));end=idx.searchsorted(pd.Timestamp(f'{year+1}-01-01'))
    # Exactly 180 available decision dates before boundary for calibration (max horizon + 1 purged).
    cut=first-61-180
    core=ids[(ids>=idx.searchsorted(pd.Timestamp('2019-01-01')))&(ids+61<cut)&eligible]
    cal=ids[(ids>=cut)&(ids+61<first)&eligible]; test=ids[(ids>=first)&(ids<end)]
    if len(core)<180 or len(cal)<100 or len(test)==0:raise ValueError('insufficient training/calibration')
    assert core[-1]+61<cal[0] and cal[-1]+61<test[0]
    return core,cal,test
def x_scale(x,tr):
    s=StandardScaler().fit(x[tr]);return np.clip(s.transform(x),-8,8)
def latent_targets(t,tr,hs):
    yy=[]
    for h in hs:
        a=t[h].copy();a=a[tr];means=np.nanmean(a,axis=0);means=np.nan_to_num(means,nan=0.)
        a=np.where(np.isfinite(a),a,means)
        z=StandardScaler().fit_transform(a);p=PCA(n_components=4,random_state=17);yy.append(p.fit_transform(z))
    return np.concatenate(yy,axis=1)
def fit_fold(x,lt,y,tr,ca,te,model,year):
    xx=x_scale(x,tr);truth=np.concatenate([y[h] for h in HORIZONS],axis=1)
    sy=StandardScaler().fit(truth[tr]);ys=sy.transform(truth[tr])
    test=np.r_[ca,te];diagnostics=[]
    if model=='mean':pred=np.broadcast_to(truth[tr].mean(0),(len(test),truth.shape[1])).copy()
    elif model=='ridge':pred=sy.inverse_transform(Ridge(alpha=100.).fit(xx[tr],ys).predict(xx[test]))
    else:
        target=latent_targets(lt,tr,(20,) if model=='jepa_single' else HORIZONS)
        preds=[]
        for seed in SEEDS:
            enc=Encoder(xx.shape[1],target.shape[1],seed).fit(xx[tr],target,epochs=25)
            z=enc.enc(xx);probe=Ridge(alpha=20.).fit(z[tr],ys)
            preds.append(sy.inverse_transform(probe.predict(z[test])))
            diagnostics.append({'year':year,'model':model,'seed':seed,'effective_rank':effrank(z[tr]),'latent_std_min':float(z[tr].std(0).min())})
        pred=np.mean(preds,axis=0)
    # volatility physically nonnegative; return bounds defined ahead of experiment for numerical stability
    for j in range(3):
        pred[:,j*10:j*10+5]=np.clip(pred[:,j*10:j*10+5],-.5,.5)
        pred[:,j*10+5:j*10+10]=np.clip(pred[:,j*10+5:j*10+10],0,2.)
    return pred[:len(ca)],pred[len(ca):],diagnostics
def action_scenarios(pred, residual):
    """Price taker. An action changes portfolio exposure, never the market path."""
    p=np.asarray(pred,float);r=np.asarray(residual,float)
    if p.shape!=(5,) or r.ndim!=2 or r.shape[1]!=5 or not np.isfinite(r).all() or not np.isfinite(p).all():raise ValueError('invalid scenario inputs')
    return np.clip(p+r,-.95,3.)
def action_stats(scenarios,weights):
    w=np.asarray(weights,float)
    if w.shape!=(5,) or not np.isfinite(w).all() or min(w)<0 or w.sum()>1+1e-10:raise ValueError('long-only weights sum <= 1')
    z=np.asarray(scenarios)@w;k=max(1,math.ceil(.05*len(z)));tail=np.sort(z)[:k]
    return {'mean':float(z.mean()),'cvar_loss':float(-tail.mean()),'p05':float(np.quantile(z,.05)),'p95':float(np.quantile(z,.95)),'loss_probability':float((z<0).mean()),'scenario_count':len(z)}
def choose_action(scenarios,prior):
    z=scenarios@ACTIONS.T; k=max(1,math.ceil(.05*len(z)))
    lower=np.partition(z,k-1,axis=0)[:k].mean(0)
    # Fixed risk penalty, fixed approximate turnover friction, cash earns zero.
    score=z.mean(0)+.5*lower-.002*np.abs(ACTIONS-prior).sum(1)
    return ACTIONS[int(np.argmax(score))]
def risk_weights(cov):
    vol=np.sqrt(np.maximum(np.diag(cov),1e-10));w=1/vol;w/=w.sum()
    # Cyclic coordinate descent for equal unnormalized risk contributions.
    x=w.copy()
    for _ in range(100):
        for i in range(len(x)):
            a=cov[i,i];b=cov[i]@x-a*x[i];x[i]=(-b+np.sqrt(b*b+4*a/len(x)))/(2*a)
    return x/x.sum()
def hrp(cov):
    v=np.sqrt(np.diag(cov));c=np.clip(cov/np.outer(v,v),-1,1);dist=np.sqrt(np.maximum((1-c)/2,0));np.fill_diagonal(dist,0)
    order=list(leaves_list(linkage(squareform(dist,checks=False),method='single')));w=np.ones(len(v));groups=[order]
    def variance(ids):
        a=cov[np.ix_(ids,ids)];z=1/np.diag(a);z/=z.sum();return z@a@z
    while groups:
        new=[]
        for g in groups:
            if len(g)<=1:continue
            a,b=g[:len(g)//2],g[len(g)//2:];q=variance(b)/(variance(a)+variance(b));w[a]*=q;w[b]*=1-q;new.extend([a,b])
        groups=new
    return w/w.sum()
def fee_cash(old,new,price,cash,cost):
    comm,slip=cost;delta=(new-old)*price;absval=np.abs(delta);fee=np.maximum(5,comm*absval)*(absval>0)
    friction=fee.sum()+slip*absval.sum()
    return float(cash-delta.sum()-friction),float(friction),float(absval.sum())
def integer_trade(old,price,cash,target,cost,lot=100):
    """Direct integer-lot coordinate search, feasible from existing positions. Not global MIP."""
    old=np.array(old,int);p=np.array(price,float);w=np.asarray(target,float)
    if len(old)!=len(p) or len(p)!=len(w) or np.any(old<0) or np.any(old%lot) or np.any(p<=0) or not np.isfinite(p).all() or cash<0 or np.any(w<0) or w.sum()>1+1e-9:raise ValueError('invalid lot inputs')
    nav=cash+old@p; desired=nav*w
    # Start from old holdings. Sell toward target (only if net affordable), then buy best one-lot improvements.
    # Evaluate fee on net per-symbol order, not on each optimizer step.
    q=old.copy()
    def objective(z):
        av=z*p;cr,fee,_=fee_cash(old,z,p,cash,cost)
        return float(((av-desired)**2).sum()/nav**2+((cr-nav*(1-w.sum()))/nav)**2+.002*fee/nav)
    for i in range(len(q)):
        ideal=int(np.floor(desired[i]/(p[i]*lot)+.5))*lot
        if ideal<q[i]:
            z=q.copy();z[i]=ideal
            if fee_cash(old,z,p,cash,cost)[0]>=-1e-8 and objective(z)<objective(q):q=z
    for step in range(10000):
        best=objective(q);nextq=None
        for i in range(len(q)):
            for delta in (-lot,lot):
                z=q.copy();z[i]+=delta
                if z[i]<0 or fee_cash(old,z,p,cash,cost)[0]<-1e-8:continue
                val=objective(z)
                if val<best-1e-12:best=val;nextq=z
        if nextq is None:break
        q=nextq
    else:raise RuntimeError('lot search limit')
    c,f,t=fee_cash(old,q,p,cash,cost)
    if c< -1e-7:raise ValueError('cash violation')
    return q,max(c,0.),f,t
def perf(nav,turn,fees,orders,start):
    a=np.asarray(nav,float);r=a[1:]/a[:-1]-1;dd=a/np.maximum.accumulate(a)-1
    ann=(a[-1]/a[0])**(252/len(r))-1;vol=r.std(ddof=1)*np.sqrt(252);down=np.sqrt(np.mean(np.minimum(r,0)**2))*np.sqrt(252)
    k=max(1,math.ceil(.05*len(r)))
    return {'return':float(a[-1]/a[0]-1),'annualized_return':float(ann),'max_drawdown':float(dd.min()),'annualized_vol':float(vol),'sharpe':float(r.mean()*252/vol) if vol>1e-12 else None,'sortino':float(r.mean()*252/down) if down>1e-12 else None,'daily_cvar_loss':float(-np.sort(r)[:k].mean()),'turnover':float(turn),'fees':float(fees),'orders':int(orders),'final_nav':float(a[-1]),'sessions':len(r)}
def backtest(op,cl,decisions,forecasts,capital,cost,strategy):
    px=op.to_numpy();prevclose=cl.to_numpy()
    cash=float(capital);q=np.zeros(5,int);nav=[cash];dates=[day(op.index[decisions[0]])];ledger=[];fee=turn=0.;orders=0
    for t in decisions:
        entry=t+1;end=t+21;p=px[entry];pre=cash+q@p
        # Decision uses closing weights at t, not the next day's opening price.
        decision_nav=cash+q@prevclose[t];prior=q*prevclose[t]/decision_nav
        r=np.log(prevclose[t-60:t+1][1:]/prevclose[t-60:t+1][:-1]);cov=np.cov(r,rowvar=False);cov=.9*cov+.1*np.diag(np.diag(cov))+np.eye(5)*1e-8
        if strategy=='equal':w=np.full(5,.2)
        elif strategy=='risk_parity':w=risk_weights(cov)
        elif strategy=='hrp':w=hrp(cov)
        elif strategy=='trend':w=.2*(prevclose[t]>prevclose[t-60])
        else:
            if strategy=='historical_scenario':
                # All historical 20-day windows ending at/before t (no current/future label).
                hist=px[max(0,t-252):t+1];sc=hist[20:]/hist[:-20]-1
            else:sc=forecasts[t]['ridge' if strategy=='ridge_action' else 'jepa_graph']
            w=choose_action(sc,prior)
        # Same ex-ante individual target cap across all models; excess retained as cash.
        w=np.minimum(w,.6)
        old=q.copy();q,cash,f,tr=integer_trade(q,p,cash,w,cost);fee+=f;turn+=tr/pre;orders+=np.count_nonzero(q-old)
        assert cash>=0 and (q>=0).all() and (q%100==0).all()
        # Append open marks after entry until next rebalance open; entry transaction cost included.
        for d in range(entry,end):
            nav.append(float(cash+q@px[d]));dates.append(day(op.index[d]))
        ledger.append({'decision':day(op.index[t]),'entry':day(op.index[entry]),'exit':day(op.index[end]),'target':w.tolist(),'units':q.tolist(),'cash':cash,'cost':f,'pre_nav':float(pre),'end_mark':float(cash+q@px[end])})
    end=decisions[-1]+21;old=q.copy();pre=cash+q@px[end];cash,f,tr=fee_cash(old,np.zeros(5,int),px[end],cash,cost);fee+=f;turn+=tr/pre;orders+=np.count_nonzero(old)
    nav.append(cash);dates.append(day(op.index[end]))
    return perf(nav,turn,fee,orders,capital),np.array(nav),dates,ledger
def bootstrap_diff(a,b,seed=17):
    r=a[1:]/a[:-1]-1-(b[1:]/b[:-1]-1);rng=np.random.default_rng(seed);n=len(r);block=20
    starts=rng.integers(0,n,size=(1000,math.ceil(n/block)))
    idx=(starts[:,:,None]+np.arange(block))%n;means=r[idx.reshape(1000,-1)[:,:n]].mean(1)*252
    return {'annualized_mean_daily_diff':float(r.mean()*252),'ci95':[float(x) for x in np.quantile(means,[.025,.975])],'block':20,'n':n,'resamples':1000,'note':'paired circular block bootstrap; exploratory, not independent or multiple-testing adjusted'}
def run(db,out,root=ROOT):
    start=time.time();before=filehash(Path(db));freeze=frozen(root)
    if not freeze.get('verified'):raise ValueError('original private V0.6 checks required; do not fabricate')
    r,op,cl,n,meta=read(db);x,names=build_features(r);g,matrices=graph_features(r)
    y,lt=targets(op,r);idx=r.index;eligible=np.isfinite(np.concatenate([y[h] for h in HORIZONS],axis=1)).all(1)
    cols=len(names)
    def select(pred):
        ix=[i for i,v in enumerate(names) if pred(v)];return x[:,ix+[i+cols for i in ix]]
    # ETF-only and single-scale ablations; no graph is full multi-asset multi-scale.
    xs={'mean':x,'ridge':np.c_[x,g],'jepa_graph':np.c_[x,g],'jepa_no_graph':x,'jepa_etf':select(lambda v:v[2].startswith('E:')),'jepa_single':select(lambda v:v[0]==20)}
    forecasts={};predictions=[];diag=[];folds=[];calibration=[]
    for yr in YEARS:
        tr,ca,te=fold_indices(idx,yr,eligible)
        folds.append({'year':yr,'train_n':len(tr),'calibration_n':len(ca),'test_n':len(te),'train_max_label':day(idx[tr[-1]+61]),'calibration_first':day(idx[ca[0]]),'calibration_max_label':day(idx[ca[-1]+61]),'test_first':day(idx[te[0]])})
        for m in MODELS:
            pc,pt,d=fit_fold(xs[m],lt,y,tr,ca,te,m,yr);diag+=d
            for j,h in enumerate(HORIZONS):
                actual=y[h][te];p=pt[:,j*10:j*10+10];ok=np.isfinite(actual).all(1)
                for k,t in enumerate(te[ok]):
                    for z,sym in enumerate(ETF):predictions.append({'date':day(idx[t]),'year':yr,'model':m,'horizon':h,'asset':sym,'actual':actual[ok][k,z],'prediction':p[ok][k,z],'actual_vol':actual[ok][k,z+5],'pred_vol':p[ok][k,z+5]})
            if m in ('ridge','jepa_graph'):
                residual=y[20][ca,:5]-pc[:,10:15]
                calibration.append({'year':yr,'model':m,'n':len(ca),'mae':float(np.abs(residual).mean())})
                for k,t in enumerate(te):
                    forecasts.setdefault(int(t),{})[m]=action_scenarios(pt[k,10:15],residual)
        print('fold',yr,'train',len(tr),'calibration',len(ca),'test',len(te),flush=True)
    out=Path(out);out.mkdir(parents=True,exist_ok=True);p=pd.DataFrame(predictions)
    # OOS labels may cross year boundary but never DB cutoff; actual daily outcomes only.
    p['abs_error']=(p.actual-p.prediction).abs();p['vol_error']=(p.actual_vol-p.pred_vol).abs()
    p['direction']=(np.sign(p.actual)==np.sign(p.prediction)).astype(float)
    summary=p.groupby(['model','horizon']).agg(n=('date','size'),mae=('abs_error','mean'),vol_mae=('vol_error','mean'),direction=('direction','mean')).reset_index()
    year=p.groupby(['year','model','horizon']).agg(n=('date','size'),mae=('abs_error','mean'),vol_mae=('vol_error','mean')).reset_index()
    first=int(idx.searchsorted(pd.Timestamp('2022-01-01')));decisions=list(range(first,len(idx)-21,20))
    assert all(t in forecasts and len(forecasts[t])==2 for t in decisions)
    if not np.isfinite(op.iloc[first+1:decisions[-1]+22].to_numpy()).all():raise ValueError('missing execution price; no ex post fill')
    if np.nanmax(np.abs(op.iloc[1:].to_numpy()/cl.iloc[:-1].to_numpy()-1)[first:])>.15:raise ValueError('unverified >15% overnight opening jump')
    metrics=[];curves={};ledgers=[];boot=[]
    for capital,costname in itertools.product(CAPITALS,COSTS):
        series={}
        for strategy in STRATEGIES:
            met,curve,dates,ledger=backtest(op,cl,decisions,forecasts,capital,COSTS[costname],strategy)
            metrics.append({'capital':capital,'cost':costname,'strategy':strategy,**met})
            for item in ledger:ledgers.append({'capital':capital,'cost':costname,'strategy':strategy,**item})
            series[strategy]=curve
            if capital==10000 and costname=='base':curves[strategy]={'dates':dates,'nav':curve.tolist()}
        for benchmark in ('equal','risk_parity','hrp','trend','historical_scenario','ridge_action'):
            boot.append({'capital':capital,'cost':costname,'benchmark':benchmark,**bootstrap_diff(series['world_action'],series[benchmark])})
        print('allocation',capital,costname,flush=True)
    latest_t=max(forecasts);scenario=forecasts[latest_t]['jepa_graph'];latest={'as_of':day(idx[latest_t]),'assets':ETF,'scenarios':scenario.tolist(),'equal':action_stats(scenario,np.full(5,.2)),'cash':action_stats(scenario,np.zeros(5))}
    audit={'snapshot_sha256':before,'db_unchanged':filehash(Path(db))==before,'freeze_verified':frozen(root).get('verified')==True,'freeze_post_cutoff_days':freeze['post_cutoff_days'],'freeze_forward_return':freeze['post_cutoff_return'],'external_api_calls':0,'independent_forward':False}
    if not audit['db_unchanged'] or not audit['freeze_verified']:raise RuntimeError('integrity violation')
    result={'version':'1.3','scope':'retrospective raw-price open-execution proxies; not live or forward proof','data':meta,'folds':folds,'models':summary.to_dict('records'),'annual':year.to_dict('records'),'seeds':diag,'calibration':calibration,'network':{'nodes':NETWORK,'latest':matrices[-1],'history':matrices},'allocation':metrics,'bootstrap':boot,'curves':curves,'scenario':latest,'schedule':{'decisions':len(decisions),'first':day(idx[decisions[0]]),'last_exit':day(idx[decisions[-1]+21]),'holding_sessions':20,'lot':100,'min_commission':5,'costs':COSTS},'audit':audit,'runtime_seconds':round(time.time()-start,2)}
    p.to_csv(out/'predictions.csv',index=False);pd.DataFrame(ledgers).to_csv(out/'allocation_ledger.csv',index=False);pd.DataFrame(metrics).to_csv(out/'allocation_metrics.csv',index=False);pd.DataFrame(diag).to_csv(out/'seed_diagnostics.csv',index=False);pd.DataFrame(boot).to_csv(out/'bootstrap.csv',index=False)
    json_write(out/'results.json',result);return result
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--db',default=str(ROOT/'warehouse.sqlite'));parser.add_argument('--out',default=str(ROOT/'research_runs/v13'));a=parser.parse_args()
    with threadpool_limits(limits=1):r=run(a.db,a.out)
    print(json.dumps({'data':r['data'],'schedule':r['schedule'],'models':r['models'],'audit':r['audit'],'runtime_seconds':r['runtime_seconds']},ensure_ascii=False,indent=2))
