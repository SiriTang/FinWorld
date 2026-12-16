"""Preserve and invoke the exact V0.6 prospective protocol. No retraining."""
from pathlib import Path
import argparse,json,subprocess,sys,hashlib
from research import verify

def main():
 p=argparse.ArgumentParser();p.add_argument('--v6',type=Path,required=True);p.add_argument('--update',type=Path);p.add_argument('--out',type=Path);a=p.parse_args();v=a.v6.resolve();freeze,checks=verify(v);print(json.dumps({'cutoff':freeze['cutoff'],'checks':checks},indent=2))
 if a.update is None:print('No new data supplied; no independent return computed.');return
 if a.out is None: p.error('--out must name a fresh snapshot directory')
 subprocess.run([sys.executable,str(v/'paper_update.py'),'--update',str(a.update.resolve()),'--out',str(a.out.resolve())],check=True)
 if a.out.is_dir():
  files={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in a.out.iterdir() if f.is_file()}
  (a.out/'snapshot_manifest.json').write_text(json.dumps({'freeze_cutoff':freeze['cutoff'],'source_update_sha256':hashlib.sha256(a.update.read_bytes()).hexdigest(),'outputs':files,'note':'V0.6 replay; actual simulated fills in orders.csv, no complete non-trade target log.'},indent=2))
if __name__=='__main__':main()
