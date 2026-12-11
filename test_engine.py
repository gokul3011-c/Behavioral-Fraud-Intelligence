import unittest
import tempfile, os
import engine as e

class FraudEngineTests(unittest.TestCase):
    def test_scenario_scores_are_bounded(self):
        for name,t in e.SCENARIOS.items():
            if name=='Custom': continue
            r=e.score(t)
            self.assertGreaterEqual(r['risk'],0); self.assertLessEqual(r['risk'],100)
    def test_takeover_is_higher_than_normal(self):
        self.assertGreater(e.score(e.SCENARIOS['Potential account takeover'])['risk'],e.score(e.SCENARIOS['Normal purchase'])['risk'])
    def test_invalid_amount_rejected(self):
        t=dict(e.SCENARIOS['Normal purchase']); t['amount']=-1
        with self.assertRaises(ValueError): e.score(t)
    def test_evaluation_has_metrics(self):
        result=e.evaluation()
        for key in ['precision','recall','f1','average_precision','confusion']: self.assertIn(key,result)
    def test_burst_analysis_supports_different_amounts(self):
        tx=[{'minute':i*7,'amount':a,'beneficiary':f'R{i%5:03}'} for i,a in enumerate([1700,2300,4500,1250,8000,3700,6500])]
        result=e.analyze_burst(tx,3,6000)
        self.assertEqual(result['count'],7)
        self.assertEqual(result['total'],27950)
        self.assertEqual(result['unique_beneficiaries'],5)
        self.assertEqual(result['severity'],'Review')

    def test_burst_rejects_invalid_amount(self):
        with self.assertRaises(ValueError): e.analyze_burst([{'amount':-1,'beneficiary':'R001'}],3,6000)

    def test_investigation_has_steps(self):
        t=e.SCENARIOS['Potential account takeover']; report=e.investigate(t,e.score(t))
        self.assertIn('network_lookup',report['tools']); self.assertTrue(report['steps'])


class RegressionTests(unittest.TestCase):
    def test_reported_takeover(self):
        t=dict(e.SCENARIOS['Normal purchase'],amount=75000,frequency=8,device='D999',country='US',ip='209.0.113.50',recipient='R999',hour=3)
        r=e.score(t); self.assertEqual(r['level'],'Critical'); self.assertGreaterEqual(r['risk'],95)
    def test_frequency(self):
        self.assertGreaterEqual(e.score(dict(e.SCENARIOS['Normal purchase'],amount=1700,frequency=23))['risk'],70)
    def test_normal(self):
        self.assertEqual(e.score(e.SCENARIOS['Normal purchase'])['level'],'Low')
    def test_large(self):
        self.assertGreaterEqual(e.score(dict(e.SCENARIOS['Normal purchase'],amount=1500000))['risk'],70)
    def test_burst(self):
        r=e.analyze_burst([dict(amount=1700+i,minute=i,beneficiary='R001') for i in range(23)],3,6000)
        self.assertEqual(r['risk_floor'],80)
    def test_case_lifecycle(self):
        old=e.DB
        with tempfile.TemporaryDirectory() as d:
            try:
                e.DB=os.path.join(d,'test.db'); cid=e.submit(e.SCENARIOS['Normal purchase']); e.review(cid,'Dismissed','test'); self.assertEqual(e.cases()[0]['status'],'Dismissed'); self.assertEqual(len(e.audit()),1)
            finally: e.DB=old
if __name__=='__main__': unittest.main()
