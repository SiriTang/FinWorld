"""Windows collection -> local import. Failed batches leave previous bars unchanged."""
import argparse,subprocess,sys
from pathlib import Path
from store import ingest
from quotes import ingest_quotes
ROOT=Path(__file__).resolve().parent
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--quotes-only',action='store_true');p.add_argument('--daily-only',action='store_true');a=p.parse_args();out=ROOT/'downloads';out.mkdir(exist_ok=True);before=set(out.glob('*.zip'));cmd=[sys.executable,str(ROOT/'collector'/'update.py'),'--out',str(out)];cmd+=['--quotes-only'] if a.quotes_only else ['--daily-only'] if a.daily_only else [];subprocess.run(cmd,check=True);db=ROOT/'warehouse.sqlite';assert db.exists(),'Import baseline data first'
 failed=False
 for f in sorted(set(out.glob('*.zip'))-before):
  try:print(f.name,ingest_quotes(db,f) if f.name.startswith('FinWorld_QUOTES') else ingest(db,f,'update'))
  except Exception as e:failed=True;print('NOT IMPORTED:',f.name,str(e),file=sys.stderr)
 if failed:sys.exit(1)
