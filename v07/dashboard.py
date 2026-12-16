"""Build offline private dashboard and summary-only public GitHub Pages version."""
import json,argparse
from pathlib import Path
import numpy as np,pandas as pd
ROOT=Path(__file__).resolve().parent

def records(path):return json.loads(pd.read_csv(path).to_json(orient='records'))
def build(out, dest, public=False):
 files=['metrics','attribution','factor_contributions','paired','world_latest','world_metrics','latent_latest','latent_metrics','replays','shocks','correlation_stress','rl_policy','rl_signals','data_audit'];data={k:records(out/(k+'.csv')) for k in files};data['audit']=json.loads((out/'audit.json').read_text());data['forward']=json.loads((out/'forward_status.json').read_text());data['spec']=json.loads((out/'scenario_spec.json').read_text());data['public']=public
 d=pd.read_csv(out/'daily.csv',parse_dates=['date']);d=d.sort_values('date');d['month']=d.date.dt.to_period('M');d=d.groupby(['config','month'],as_index=False).tail(1);data['nav']={k:[[str(t.date()),round(float(v),2)] for t,v in zip(g.date,g.nav)] for k,g in d.groupby('config')};
 if not public:
  data['reports']=json.loads((out/'reports.json').read_text());data['paths']={k:np.load(out/f'{k}_paths.npz')['paths'][:,-1,:].round(8).tolist() for k in ['conditional','latent']}
 else:data['reports']={};data['paths']={}
 html=(ROOT/'terminal_template.html').read_text().replace('/*__DATA__*/',json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('</','<\\/'));dest.parent.mkdir(parents=True,exist_ok=True);dest.write_text(html,encoding='utf-8')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=ROOT/'results');p.add_argument('--dest',type=Path,default=ROOT/'dashboard.html');p.add_argument('--public',action='store_true');a=p.parse_args();build(a.out,a.dest,a.public)
