"""Synthetic fixtures ONLY in temporary dirs; not market evidence."""
import datetime as dt, io, json, shutil, tempfile, threading, unittest, urllib.request, urllib.error, zipfile
from pathlib import Path
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pandas as pd
import daily11 as d
from store import connect
from server import make_handler
from http.server import ThreadingHTTPServer

class FixtureProvider:
    __version__='TEST-FIXTURE-NOT-MARKET'
    def tool_trade_date_hist_sina(self):return pd.DataFrame({'trade_date':['2026-12-15','2026-12-16','2026-12-17','2026-12-18','2026-12-21','2026-12-22','2026-12-23']})
    def fund_etf_hist_sina(self,symbol):return pd.DataFrame({'date':['2026-12-16','2026-12-17','2026-12-18'],'open':[1.,1.,1.],'high':[1.1]*3,'low':[.9]*3,'close':[1.,1.,1.],'volume':[100]*3})
    def fund_etf_dividend_sina(self,symbol):return pd.DataFrame({'日期':['2026-12-01'],'分红':[.01]})
class Daily(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.db=self.root/'fixture.sqlite'
        c=connect(self.db)
        with c:
            c.executemany('INSERT INTO bars VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',[('ETF',code,'raw','2026-12-15',1,1.1,.9,1,100,100,'TEST','TEST') for code in d.CODES])
        c.close()
        self.clock=patch('daily11.today',return_value=dt.date(2026,12,23));self.clock.start()
        # capture date in manifest is fixed test date, not a market observation
        self.cap=patch('daily11.now',return_value='2026-12-23T10:00:00+08:00');self.cap.start()
        with patch('builtins.print'):self.z=d.collect(self.root,end='2026-12-18',provider=FixtureProvider(),pause=0)
    def tearDown(self):self.cap.stop();self.clock.stop();self.tmp.cleanup()
    def rewrite(self,change,rehash=True):
        with zipfile.ZipFile(self.z) as z:files={n:z.read(n) for n in z.namelist()}
        m=json.loads(files.pop('manifest.json'));change(files,m)
        if rehash:
            m['records']=[r for r in m['records'] if r.get('status')!='ok' or r.get('file') in files]
            for r in m['records']:
                if r.get('status')=='ok':r['sha256']=d.sha_bytes(files[r['file']])
        target=self.root/'modified.zip'
        with zipfile.ZipFile(target,'w') as z:
            for n,b in files.items():z.writestr(n,b)
            z.writestr('manifest.json',json.dumps(m))
        return target
    def count(self):
        with d.ro(self.db) as c:return c.execute('SELECT count(*) FROM bars').fetchone()[0]
    def test_valid(self):self.assertEqual(d.validate(self.z)['sessions'],['2026-12-16','2026-12-17','2026-12-18'])
    def test_missing_code(self):
        z=self.rewrite(lambda f,m:f.pop('raw/'+d.CODES[0]+'.csv'))
        with self.assertRaises(ValueError):d.validate(z)
    def test_calendar_missing(self):
        z=self.rewrite(lambda f,m:f.pop('calendar.csv'))
        with self.assertRaises(ValueError):d.validate(z)
    def test_hash(self):
        z=self.rewrite(lambda f,m:f.__setitem__('raw/'+d.CODES[0]+'.csv',b'changed'),False)
        with self.assertRaisesRegex(ValueError,'hash'):d.validate(z)
    def test_gap(self):
        def edit(f,m):
            k='raw/'+d.CODES[0]+'.csv';a=pd.read_csv(io.BytesIO(f[k]));f[k]=a.iloc[:2].to_csv(index=False).encode()
        with self.assertRaisesRegex(ValueError,'sessions'):d.validate(self.rewrite(edit))
    def test_future_range(self):
        with self.assertRaises(ValueError):d.validate(self.rewrite(lambda f,m:m.update(end='2026-12-23')))
    def test_unexpected_member(self):
        with self.assertRaises(ValueError):d.validate(self.rewrite(lambda f,m:f.update({'../secret':b'bad'})))
    def test_duplicates(self):
        def edit(f,m):
            k='raw/'+d.CODES[0]+'.csv';a=pd.read_csv(io.BytesIO(f[k]));f[k]=pd.concat([a,a.iloc[:1]]).to_csv(index=False).encode()
        with self.assertRaisesRegex(ValueError,'duplicate'):d.validate(self.rewrite(edit))
    def test_atomic_insert_and_repeat(self):
        v=d.validate(self.z);r=d.import_verified(self.db,self.z,v)
        self.assertEqual(r['inserted'],66);self.assertEqual(self.count(),88)
        self.assertEqual(d.import_verified(self.db,self.z)['status'],'duplicate_archive');self.assertEqual(self.count(),88)
    def test_jump_rollback(self):
        def edit(f,m):
            k='raw/'+d.CODES[-1]+'.csv';a=pd.read_csv(io.BytesIO(f[k]));a[['open','high','low','close']]=a[['open','high','low','close']]*2;f[k]=a.to_csv(index=False).encode()
        with self.assertRaisesRegex(ValueError,'jump'):d.import_verified(self.db,self.rewrite(edit))
        self.assertEqual(self.count(),22)
    def test_revision_rollback(self):
        d.import_verified(self.db,self.z)
        def edit(f,m):
            k='raw/'+d.CODES[-1]+'.csv';a=pd.read_csv(io.BytesIO(f[k]));a.loc[0,'close']=1.01;f[k]=a.to_csv(index=False).encode()
        with self.assertRaisesRegex(ValueError,'conflict'):d.import_verified(self.db,self.rewrite(edit))
        self.assertEqual(self.count(),88)
    def test_audit_staleness(self):
        a=d.audit(self.db);self.assertEqual(a['latest_coverage'],22);self.assertIn('STALE_ETF_AGE',[x['code'] for x in a['alerts']])
    def test_failed_run_no_prices(self):
        with patch('daily11.collect',side_effect=ImportError('fixture failure')):
            r=d.run_daily(self.db,self.root,collect_live=True)
        self.assertEqual(r['update']['status'],'failed');self.assertEqual(self.count(),22);self.assertEqual(r['paper']['status'],'blocked');self.assertIn('收益不可用',d.report(r));self.assertEqual(d.latest(self.root/'daily_runs')['run_id'],r['run_id'])
    def test_paper_error_does_not_erase_import(self):
        with patch('daily11.try_paper',side_effect=RuntimeError('TEST')):
            r=d.run_daily(self.db,self.root,archive=self.z)
        self.assertEqual(r['update']['inserted'],66);self.assertEqual(r['paper']['status'],'blocked')
    def test_second_run_preserved(self):
        a=d.run_daily(self.db,self.root);b=d.run_daily(self.db,self.root)
        self.assertNotEqual(a['run_id'],b['run_id']);self.assertTrue((self.root/'daily_runs'/a['run_id']/'report.md').is_file())
    def test_gate_no_freeze(self):self.assertEqual(d.paper_gate(self.root,self.z,d.validate(self.z))['status'],'blocked')
    def review(self,v):
        p=self.root/'review.json';d.json_write(p,{'archive_sha256':v['archive_sha256'],'through':v['expected_latest'],'reviewed_by':'TEST','reviewed_at':'2026-12-23','funds':{c:{'status':'no_new_actions','evidence':['https://example.invalid/test-only']} for c in d.CODES}});return p
    def test_gate_manual(self):
        with patch('daily11.frozen',return_value={'available':True,'verified':True}):self.assertEqual(d.paper_gate(self.root,self.z,d.validate(self.z))['status'],'manual_review_required')
    def test_gate_hash(self):
        v=d.validate(self.z);p=self.review(v);v['archive_sha256']='wrong'
        with patch('daily11.frozen',return_value={'available':True,'verified':True}):self.assertEqual(d.paper_gate(self.root,self.z,v,p)['status'],'blocked')
    def test_gate_explicit(self):
        v=d.validate(self.z);p=self.review(v)
        with patch('daily11.frozen',return_value={'available':True,'verified':True}):
            self.assertEqual(d.try_paper(self.root,self.z,v,p,self.root,False)['status'],'reviewed_not_run')
    def test_gate_distribution(self):
        def edit(f,m):f['dividend_cumulative/'+d.CODES[0]+'.csv']='日期,分红\n2026-12-17,0.01\n'.encode()
        z=self.rewrite(edit);v=d.validate(z);p=self.review(v)
        with patch('daily11.frozen',return_value={'available':True,'verified':True}):self.assertEqual(d.paper_gate(self.root,z,v,p)['status'],'blocked')
    def test_paper_output_guard(self):
        pd.DataFrame([{'config':'10000_equal_0_base','date':'2026-12-17','nav':10000,'cash':10000}]).to_csv(self.root/'daily.csv',index=False)
        with self.assertRaises(ValueError):d.validate_paper_output(self.root,['2026-12-17'],['equal'])
    def test_http(self):
        (self.root/'web').mkdir();shutil.copyfile(d.ROOT/'web/daily.html',self.root/'web/daily.html')
        r=d.run_daily(self.db,self.root)
        srv=ThreadingHTTPServer(('127.0.0.1',0),make_handler(self.db,self.root/'state.sqlite',self.root));t=threading.Thread(target=srv.serve_forever,daemon=True);t.start()
        try:
            base=f'http://127.0.0.1:{srv.server_port}'
            with urllib.request.urlopen(base+'/daily') as f:self.assertIn('每日投研'.encode(),f.read())
            with urllib.request.urlopen(base+'/api/v1/daily') as f:self.assertEqual(json.load(f)['result']['run_id'],r['run_id'])
            with urllib.request.urlopen(base+'/api/v1/daily/report') as f:self.assertIn(b'FinWorld V1.1',f.read())
            with self.assertRaises(urllib.error.HTTPError) as e:urllib.request.urlopen(urllib.request.Request(base+'/api/v1/daily',headers={'Origin':'https://example.invalid'}))
            self.assertEqual(e.exception.code,403)
        finally:srv.shutdown();srv.server_close();t.join()
if __name__=='__main__':unittest.main()
