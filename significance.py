from pathlib import Path
import numpy as np,pandas as pd
p=Path(__file__).parent/'results_final';d=pd.read_csv(p/'daily.csv');x=d.pivot(index='date',columns='config',values='nav').pct_change().dropna();models=['rp','hrp','trend','vol','hmm','jepa','half','rotation','hybrid'];diff=np.column_stack([x[f'10000_{m}_0_base']-x['10000_equal_0_base'] for m in models]);n=len(diff);L=20;B=5000;rng=np.random.default_rng(42);idx=(rng.integers(0,n,size=(B,(n+L-1)//L))[:,:,None]+np.arange(L))%n;idx=idx.reshape(B,-1)[:,:n];center=diff-diff.mean(0);obs=diff.mean(0);boot=np.empty((B,len(models)))
for i in range(0,B,100):boot[i:i+100]=center[idx[i:i+100]].mean(1)
se=boot.std(0,ddof=1);t=obs/se;null=boot/se;mx=null.max(1);pval=(1+(null>=t).sum(0))/(B+1);adj=(1+(mx[:,None]>=t).sum(0))/(B+1);pd.DataFrame(dict(model=models,annual_diff=obs*252,unadjusted_p=pval,familywise_p=adj,blocks=L,replicates=B)).to_csv(p/'multiplicity.csv',index=False)
