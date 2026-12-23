import argparse,hashlib,json,subprocess,sys
from pathlib import Path
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--v6',required=True,type=Path);p.add_argument('--update',type=Path);p.add_argument('--out',type=Path);a=p.parse_args();v=a.v6.resolve();f=json.loads((v/'freeze.json').read_text());checks={k:hashlib.sha256((v/k).read_bytes()).hexdigest()==h for k,h in f['sha256'].items()};assert all(checks.values()),checks;print(json.dumps({'cutoff':f['cutoff'],'checks':checks},indent=2));
 if a.update:
  assert a.out and not a.out.exists(),'Fresh output directory required';subprocess.run([sys.executable,str(v/'paper_update.py'),'--update',str(a.update.resolve()),'--out',str(a.out.resolve())],check=True)
 else:print('No independent data supplied; no return calculated')
