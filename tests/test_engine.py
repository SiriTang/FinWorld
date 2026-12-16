"""Synthetic mathematical fixtures only; no financial return claims."""
import unittest
import numpy as np
import pandas as pd
from run import rp, hrp, integer_plan, hmmfilter, features

class EngineTests(unittest.TestCase):
    def test_risk_weights(self):
        cov=np.diag([.01,.04,.09])
        for fn in (rp,hrp):
            w=fn(cov); self.assertAlmostEqual(float(w.sum()),1.0); self.assertTrue((w>0).all())
        w=rp(cov); rc=w*(cov@w); np.testing.assert_allclose(rc,rc.mean(),rtol=1e-4)
    def test_integer_lots(self):
        p=np.array([5.,10.,15.]); held=np.zeros(3,dtype=int); w=np.array([.3,.3,.3]); nav=10000
        lots,status=integer_plan(p,held,w,nav,nav,.00025,.001)
        self.assertIn(status,['optimal','feasible']); self.assertTrue((lots>=0).all()); self.assertTrue((lots%100==0).all())
        gross=lots*p; cost=sum(max(5,x*.00025)+x*.001 for x in gross if x>0)
        self.assertLessEqual(gross.sum()+cost,nav*.98+1e-6)
    def test_hmm_prefix_invariant(self):
        p=(np.array([[0.,0.],[1.,1.]]),np.ones((2,2)),np.array([[.9,.1],[.1,.9]]),np.array([.5,.5]))
        x=np.array([[0.,0.],[1.,1.],[3.,3.],[-1.,-1.]])
        np.testing.assert_allclose(hmmfilter(x,p)[:2],hmmfilter(x[:2],p))
    def test_features_no_future(self):
        x=pd.DataFrame(np.arange(140).reshape(70,2)/10000)
        np.testing.assert_allclose(features(x)[:62],features(x.iloc[:62]))

if __name__=='__main__':unittest.main()
