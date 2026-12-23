"""Isolated synthetic fixtures ONLY for software invariants, never research results."""
import sys,unittest,tempfile,zipfile,json,datetime as dt,sqlite3
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]));from store import ingest,connect,CN,normalize;from quotes import ingest_quotes
class TestWarehouse(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.p=Path(self.tmp.name);self.db=self.p/'test.sqlite'
  self.days=[(dt.datetime.now(CN).date()-dt.timedelta(days=n)).isoformat() for n in (5,4,3)]
  self.header='date,open,high,low,close\n';self.base=self.archive('base',self.header+f'{self.days[0]},1,1.1,.9,1\n');ingest(self.db,self.base)
 def tearDown(self):self.tmp.cleanup()
 def archive(self,name,content):
  p=self.p/(name+'.zip');
  with zipfile.ZipFile(p,'w') as z:z.writestr('manifest.json',json.dumps({'watchlist':{'510300':'test'},'test_fixture':True}));z.writestr('raw/510300.csv',content)
  return p
 def count(self):
  c=connect(self.db);n=c.execute('select count(*) from bars').fetchone()[0];c.close();return n
 def test_duplicate_archive(self):self.assertEqual(ingest(self.db,self.base)['inserted'],0);self.assertEqual(self.count(),1)
 def test_append_idempotent(self):
  p=self.archive('append',self.header+f'{self.days[1]},1,1.1,.9,1.05\n');self.assertEqual(ingest(self.db,p,'update')['inserted'],1);self.assertEqual(ingest(self.db,p,'update')['inserted'],0);self.assertEqual(self.count(),2)
 def test_revision_rollback(self):
  p=self.archive('rev',self.header+f'{self.days[0]},1.01,1.1,.9,1\n{self.days[1]},1,1.1,.9,1\n');
  with self.assertRaises(ValueError):ingest(self.db,p,'update')
  self.assertEqual(self.count(),1)
 def test_jump_rollback(self):
  p=self.archive('jump',self.header+f'{self.days[1]},.5,.6,.4,.5\n');
  with self.assertRaises(ValueError):ingest(self.db,p,'update')
  self.assertEqual(self.count(),1)
 def test_invalid_bar(self):
  p=self.archive('invalid',self.header+f'{self.days[1]},1,.8,.9,1\n');
  with self.assertRaises(ValueError):ingest(self.db,p,'update')
  self.assertEqual(self.count(),1)
 def test_current_session(self):
  p=self.archive('today',self.header+f'{dt.datetime.now(CN).date()},1,1.1,.9,1\n');
  with self.assertRaises(ValueError):ingest(self.db,p,'update')
  self.assertEqual(self.count(),1)
 def test_quote_separation(self):
  p=self.p/'quote.zip';capture=dt.datetime.now(CN).isoformat();
  with zipfile.ZipFile(p,'w') as z:z.writestr('manifest.json',json.dumps({'watchlist':{'510300':'test'},'type':'quote_snapshot','captured_at':capture,'test_fixture':True}));z.writestr('quotes/etf.csv','代码,最新价,涨跌幅\n510300,1.05,0.1\n')
  self.assertEqual(ingest_quotes(self.db,p)['inserted'],1);self.assertEqual(ingest_quotes(self.db,p)['inserted'],0);self.assertEqual(self.count(),1)
if __name__=='__main__':unittest.main()
