"""Synthetic fixtures only for invariants, private DB only for experiment acceptance."""
import sys,unittest,tempfile,json,threading,urllib.request,urllib.error,shutil
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np,pandas as pd
import research13 as r
from server import make_handler
from http.server import ThreadingHTTPServer
from store import connect
class Audit13(unittest.TestCase):
    def test_features_prefix(self):
        rng=np.random.default_rng(17);f=pd.DataFrame(rng.normal(0,.01,(120,len(r.NETWORK))),columns=r.NETWORK,index=pd.bdate_range('2020-01-01',periods=120))
        f.iloc[12,3]=np.nan
        x,n=r.build_features(f);g,_=r.graph_features(f);alter=f.copy();alter.iloc[90:]*=100
        np.testing.assert_allclose(x[:90],r.build_features(alter)[0][:90]);np.testing.assert_allclose(g[:90],r.graph_features(alter)[0][:90])
        np.testing.assert_allclose(x[:90],r.build_features(f.iloc[:90])[0]);np.testing.assert_allclose(g[:90],r.graph_features(f.iloc[:90])[0])
    def test_pairwise_corr(self):
        a=np.random.default_rng(17).normal(size=(60,3));a[:31,1]=np.nan
        c,n=r.corr_window(a);self.assertEqual(n[0,1],29);self.assertEqual(c[0,1],0);self.assertAlmostEqual(c[0,2],np.corrcoef(a[:,0],a[:,2])[0,1])
    def test_targets_next_open(self):
        idx=pd.bdate_range('2020-01-01',periods=80);p=pd.DataFrame(np.tile(np.arange(1,81)[:,None],(1,5)),index=idx,columns=r.ETF)
        f=pd.DataFrame(np.zeros((80,len(r.NETWORK))),columns=r.NETWORK,index=idx)
        y,_=r.targets(p,f)
        self.assertAlmostEqual(y[5][0,0],7/2-1);self.assertAlmostEqual(y[60][0,0],62/2-1);self.assertTrue(np.isnan(y[60][-1,0]))
    def test_split_purge(self):
        idx=pd.bdate_range('2019-01-01','2026-12-31');tr,ca,te=r.fold_indices(idx,2025,np.ones(len(idx),bool))
        self.assertLess(tr[-1]+61,ca[0]);self.assertLess(ca[-1]+61,te[0])
    def test_train_transform(self):
        x=np.random.default_rng(17).normal(size=(100,7));tr=np.arange(65);p=r.x_scale(x,tr);x[65:]*=1000;np.testing.assert_allclose(p[:65],r.x_scale(x,tr)[:65])
    def test_scenario_action(self):
        a=np.array([[-.2,.1,0.,0.,0.],[.1,-.1,0.,0.,0.]]);s=r.action_scenarios(np.zeros(5),a)
        self.assertEqual(r.action_stats(s,np.zeros(5))['mean'],0.);self.assertAlmostEqual(r.action_stats(s,np.array([1.,0,0,0,0]))['cvar_loss'],.2)
        with self.assertRaises(ValueError):r.action_stats(s,np.ones(5))
        w=r.choose_action(s,np.zeros(5));self.assertLessEqual(w.sum(),1);self.assertLessEqual(w.max(),.6)
    def test_risk_weights(self):
        cov=np.diag([.04,.01,.0025,.09,.03]);w=r.risk_weights(cov);np.testing.assert_allclose(w*(cov@w),np.repeat((w*(cov@w)).mean(),5),rtol=1e-6);self.assertAlmostEqual(r.hrp(cov).sum(),1)
    def test_integer_and_cost(self):
        p=np.array([4.,7.,130.,3.5,1.]);old=np.zeros(5,int);c=5000.
        q,cash,f,tr=r.integer_trade(old,p,c,np.full(5,.2),r.COSTS['base'])
        self.assertTrue((q%100==0).all());self.assertTrue((q>=0).all());self.assertEqual(q[2],0);self.assertGreaterEqual(cash,0);self.assertAlmostEqual(c,q@p+cash+f)
        self.assertEqual(r.fee_cash(q,q,p,cash,r.COSTS['base']),(cash,0.,0.))
        self.assertAlmostEqual(r.fee_cash(old,np.array([100,0,0,0,0]),p,c,r.COSTS['base'])[1],5.4)
    def test_backtest_decision_open_invariance(self):
        idx=pd.bdate_range('2020-01-01',periods=102)
        p=pd.DataFrame(3.+np.cumsum(np.random.default_rng(17).normal(0,.01,(102,5)),axis=0),columns=r.ETF,index=idx)
        sc=np.random.default_rng(3).normal(.02,.03,(180,5));fc={60:{'jepa_graph':sc},80:{'jepa_graph':sc}}
        m,nav,dates,l=r.backtest(p,p,[60,80],fc,10000,r.COSTS['base'],'world_action')
        q=p.copy();q.iloc[61]*=1.32
        _,_,_,k=r.backtest(q,p,[60,80],fc,10000,r.COSTS['base'],'world_action')
        self.assertEqual(l[0]['target'],k[0]['target']);self.assertEqual(len(nav),42);self.assertEqual(len(dates),42)
    def test_http_missing(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);c=connect(p/'test.sqlite');c.close();(p/'web').mkdir();shutil.copyfile(r.ROOT/'web/world.html',p/'web/world.html')
            srv=ThreadingHTTPServer(('127.0.0.1',0),make_handler(p/'test.sqlite',p/'state.db',p));th=threading.Thread(target=srv.serve_forever,daemon=True);th.start()
            try:
                u=f'http://127.0.0.1:{srv.server_port}';self.assertIn(b'Financial World Model 3.0',urllib.request.urlopen(u+'/world').read())
                self.assertFalse(json.load(urllib.request.urlopen(u+'/api/v1/world'))['available'])
                with self.assertRaises(urllib.error.HTTPError) as e:urllib.request.urlopen(urllib.request.Request(u+'/api/v1/world',headers={'Origin':'https://example.invalid'}))
                self.assertEqual(e.exception.code,403)
            finally:srv.shutdown();srv.server_close();th.join()
@unittest.skipUnless((r.ROOT/'warehouse.sqlite').exists() and (r.ROOT/'research_runs/v13/results.json').exists(),'private run required')
class Actual13(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d=json.loads((r.ROOT/'research_runs/v13/results.json').read_text());cls.l=pd.read_csv(r.ROOT/'research_runs/v13/allocation_ledger.csv')
    def test_integrity(self):
        self.assertEqual(r.filehash(r.ROOT/'warehouse.sqlite'),self.d['audit']['snapshot_sha256']);self.assertTrue(r.frozen()['verified']);self.assertEqual(self.d['audit']['external_api_calls'],0);self.assertIsNone(self.d['audit']['freeze_forward_return'])
    def test_fold_bounds(self):
        for f in self.d['folds']:
            self.assertLess(f['train_max_label'],f['calibration_first']);self.assertLess(f['calibration_max_label'],f['test_first'])
    def test_coverage(self):
        self.assertEqual(len(self.d['allocation']),len(r.CAPITALS)*len(r.COSTS)*len(r.STRATEGIES));self.assertEqual(len(self.d['seeds']),5*4*3);self.assertEqual(len(self.d['models']),len(r.MODELS)*3)
        for h in r.HORIZONS:self.assertEqual(len(set(x['n'] for x in self.d['models'] if x['horizon']==h)),1)
    def test_ledger_checks(self):
        import ast
        for line in self.l.itertuples():
            self.assertLess(line.decision,line.entry);self.assertLess(line.entry,line.exit);self.assertGreaterEqual(line.cash,0)
            self.assertTrue(all(x>=0 and x%100==0 for x in ast.literal_eval(line.units)))
            w=ast.literal_eval(line.target);self.assertLessEqual(sum(w),1+1e-9);self.assertLessEqual(max(w),.6+1e-9)
        self.assertEqual(len(self.l),self.d['schedule']['decisions']*len(self.d['allocation']))
if __name__=='__main__':unittest.main()
