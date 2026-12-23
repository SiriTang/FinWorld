"""Synthetic fixtures only for invariants; actual snapshot integration checks when present."""
import sys,unittest,tempfile,json,threading,urllib.request,urllib.error,shutil
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np,pandas as pd
import research12 as r
from server import make_handler
from http.server import ThreadingHTTPServer
from store import connect
class Audit(unittest.TestCase):
    def test_prefix_invariance(self):
        dates=pd.bdate_range('2020-01-01',periods=100);x=pd.DataFrame(np.exp(np.cumsum(np.random.default_rng(3).normal(0,.01,(100,22)),axis=0)),columns=r.CODES,index=dates)
        y=x.copy();y.iloc[70:]*=10
        np.testing.assert_array_equal(r.features(x)[:70],r.features(y)[:70])
        np.testing.assert_array_equal(r.features(x)[:70],r.features(x.iloc[:70]))
    def test_purge(self):
        idx=pd.bdate_range('2020-01-01','2026-12-31');tr,te=r.split(idx,2025,21,np.ones(len(idx),bool))
        self.assertLess(tr[-1]+21,te[0]);self.assertLess(idx[te[-1]+21],pd.Timestamp('2026-01-01'))
    def test_future_sum_alignment(self):
        x=pd.Series([np.nan,.1,.2,.3,.4])
        self.assertAlmostEqual(r.future_sum(x,2).iloc[1],.5);self.assertTrue(pd.isna(r.future_sum(x,2).iloc[-1]))
    def test_rankic(self):
        np.testing.assert_allclose(r.rankic(np.array([[1.,2,3],[3.,2,1]]),np.array([[1.,2,3],[1.,2,3]])),[1,-1])
    def test_holm(self):np.testing.assert_allclose(r.holm([.01,.04,.03]),[.03,.06,.06])
    def test_encoder_seed(self):
        rng=np.random.default_rng(4);x=rng.normal(size=(170,11));y=rng.normal(size=(170,15));tr=np.arange(130)
        z1,a=r.fit_encoder(x,y,tr,17);z2,b=r.fit_encoder(x,y,tr,17)
        self.assertEqual(z1.shape,(170,8));np.testing.assert_allclose(z1,z2);self.assertGreater(a['train_effective_rank'],1)
    def test_encoder_train_only(self):
        rng=np.random.default_rng(4);x=rng.normal(size=(170,11));y=rng.normal(size=(170,15));tr=np.arange(130)
        z1,a=r.fit_encoder(x,y,tr,17);y[130:]+=1000;x[130:]*=10;z2,b=r.fit_encoder(x,y,tr,17)
        np.testing.assert_allclose(z1[:130],z2[:130])
    def test_no_realtime(self):
        for q in ['现在510300价格','此刻510300价格','当前510300行情','510300现价','最新510300价格']:
            with self.assertRaises(r.agent.ResearchError):r.agent.route(q,{},10000)
    def test_local_http_missing(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);c=connect(p/'test.sqlite');c.close();(p/'web').mkdir();shutil.copyfile(r.ROOT/'web/intelligence.html',p/'web/intelligence.html')
            srv=ThreadingHTTPServer(('127.0.0.1',0),make_handler(p/'test.sqlite',p/'state.db',p));th=threading.Thread(target=srv.serve_forever,daemon=True);th.start()
            try:
                u=f'http://127.0.0.1:{srv.server_port}';self.assertIn(b'Research Intelligence',urllib.request.urlopen(u+'/intelligence').read())
                self.assertFalse(json.load(urllib.request.urlopen(u+'/api/v1/intelligence'))['available'])
                with self.assertRaises(urllib.error.HTTPError) as e:urllib.request.urlopen(urllib.request.Request(u+'/api/v1/intelligence',headers={'Origin':'https://example.invalid'}))
                self.assertEqual(e.exception.code,403)
            finally:srv.shutdown();srv.server_close();th.join()
@unittest.skipUnless((r.ROOT/'warehouse.sqlite').exists() and (r.ROOT/'research_runs/v12/results.json').exists(),'private run required')
class Actual(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.d=json.loads((r.ROOT/'research_runs/v12/results.json').read_text())
    def test_database(self):self.assertEqual(r.sha(r.ROOT/'warehouse.sqlite'),self.d['audit']['snapshot_sha256'])
    def test_freeze(self):self.assertTrue(r.frozen(r.ROOT)['verified']);self.assertIsNone(self.d['audit']['frozen_forward_return'])
    def test_folds(self):
        for f in self.d['world']['folds']+self.d['alpha']['folds']:self.assertLess(f['train_label_end'],f['test_first'])
    def test_retrieval(self):
        for a in self.d['world']['retrieval_latent']+self.d['world']['retrieval_raw']:self.assertLess(a['last_neighbor_outcome'],a['query'])
        for a in self.d['latest_analogs']['neighbors']:self.assertLess(a['end'],self.d['latest_analogs']['query'])
    def test_agent(self):self.assertEqual(self.d['agent']['external_llm_calls'],0);self.assertEqual(self.d['agent']['passed'],self.d['agent']['total'])
    def test_null(self):self.assertEqual(self.d['alpha']['random_null']['n'],100)
if __name__=='__main__':unittest.main()
