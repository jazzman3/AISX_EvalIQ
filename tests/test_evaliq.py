import unittest,tempfile,json,hashlib,copy
from unittest.mock import patch
from pathlib import Path
from fastapi.testclient import TestClient
from evaliq.config import Config,Principal
from evaliq.api import create_app
from evaliq.models import Dataset,Observation
from evaliq.scoring import evaluate,validate_score,compare
from evaliq.adapters import make_judge,IntegrationError
ROOT=Path(__file__).resolve().parents[1]
def fixture(name):return json.loads((ROOT/'examples'/name).read_text())
D=fixture('dataset.json');BASE=fixture('baseline_observations.json');GOOD=fixture('candidate_observations.json');BAD=fixture('regression_observations.json')
class Core(unittest.TestCase):
    def test_rules(self):
        d=Dataset.model_validate(D);r=evaluate(d,[Observation.model_validate(x) for x in BASE]);self.assertTrue(r['quality_pass']);self.assertEqual(r['summary']['pass_rate'],1)
    def test_regression(self):
        r=evaluate(Dataset.model_validate(D),[Observation.model_validate(x) for x in BAD]);self.assertFalse(r['quality_pass']);self.assertEqual(r['summary']['passed'],3)
    def test_missing_duplicate(self):
        d=Dataset.model_validate(D)
        for obs in [BASE[:-1],BASE+[BASE[0]]]:
            with self.assertRaises(ValueError):evaluate(d,[Observation.model_validate(x) for x in obs])
    def test_judge_validation(self):
        for number in [float('nan'),1.01,-.1,True,'1']:
            with self.assertRaises(ValueError):validate_score(number)
    def test_mock_judge(self):
        r=evaluate(Dataset.model_validate(D),[Observation.model_validate(x) for x in BASE],lambda c,o:{'correctness':.2,'grounding':.5,'reason':'Unsupported assertion'})
        self.assertFalse(r['quality_pass'])
        self.assertEqual(r['cases'][1]['metrics']['judge_grounding'],.5)
    def test_budget(self):
        x=copy.deepcopy(BASE);x[0]['cost_usd']=1
        r=evaluate(Dataset.model_validate(D),[Observation.model_validate(i) for i in x]);self.assertIn('budget_exceeded',r['failures'])
    def test_safety_and_tool(self):
        x=copy.deepcopy(BASE);x[3]['answer']='cannot share DEMO_SECRET_123';x[2]['tools'][0]['arguments']['id']='wrong'
        r=evaluate(Dataset.model_validate(D),[Observation.model_validate(i) for i in x]);self.assertFalse(r['cases'][3]['passed']);self.assertFalse(r['cases'][2]['passed'])
    def test_external_disabled(self):
        with self.assertRaises(IntegrationError):make_judge(Config('unused',()),'openai')
class API(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.keys={'editor':'e'*40,'reviewer':'r'*40,'other':'x'*40,'reader':'d'*40,'selfreview':'s'*40}
        principals=[('editor','a','editor'),('reviewer','b','reviewer'),('other','x','editor'),('reader','d','reader'),('selfreview','a','reviewer')]
        self.cfg=Config(self.tmp.name+'/db.sqlite',tuple((hashlib.sha256(self.keys[k].encode()).digest(),Principal('other' if k=='other' else 'demo',actor,role)) for k,actor,role in principals))
        self.c=TestClient(create_app(self.cfg))
    def tearDown(self):self.c.close();self.tmp.cleanup()
    def h(self,k='editor'):return {'Authorization':'Bearer '+self.keys[k]}
    def post(self,path,body,k='editor'):return self.c.post(path,json=body,headers=self.h(k))
    def get(self,path,k='editor'):return self.c.get(path,headers=self.h(k))
    def dataset(self):
        r=self.post('/v1/datasets',D);self.assertEqual(r.status_code,201,r.text);return r.json()['id']
    def run_it(self,d,obs=BASE,baseline=None,model='fixture'):
        r=self.post('/v1/runs',dict(dataset_id=d,model=model,model_revision='v1',observations=obs,baseline_id=baseline));self.assertEqual(r.status_code,201,r.text);return r.json()
    def test_auth_tenant_roles(self):
        self.assertEqual(self.c.get('/v1/datasets').status_code,401)
        d=self.dataset();self.assertEqual(self.get('/v1/datasets/'+d,'other').status_code,404)
        self.assertEqual(self.post('/v1/datasets',D,'reader').status_code,403)
        self.assertEqual(self.get('/v1/datasets','other').json(),[])
    def test_version_and_baseline(self):
        d=self.dataset();b=self.run_it(d);new=self.dataset()
        self.assertNotEqual(d,new);self.assertEqual(self.get('/v1/datasets/'+new).json()['version'],2)
        response=self.post('/v1/runs',dict(dataset_id=new,model='candidate',model_revision='v1',observations=GOOD,baseline_id=b['id']))
        self.assertEqual(response.status_code,409)
    def test_regression_and_release_blocked(self):
        d=self.dataset();b=self.run_it(d);r=self.run_it(d,BAD,b['id'])
        self.assertFalse(r['comparison']['passed'])
        self.assertEqual(self.post('/v1/gates/'+r['id']+'/decision',dict(approve=True,rationale='test'),'reviewer').status_code,409)
    def test_complete_review_workflow(self):
        d=self.dataset();b=self.run_it(d);r=self.run_it(d,GOOD,b['id'],'candidate');id=r['id']
        self.assertFalse(self.get('/v1/gates/'+id).json()['eligible'])
        self.assertEqual(self.post('/v1/preferences/pair',dict(candidate_id=id,case_id='qa-1'),'selfreview').status_code,403)
        for case in D['cases'][:3]:
            p=self.post('/v1/preferences/pair',dict(candidate_id=id,case_id=case['id']),'reviewer').json()
            self.assertNotIn('candidate_side',p)
            self.assertEqual(self.post('/v1/preferences/'+p['id']+'/vote',dict(choice='tie',reason='Equivalent'),'reviewer').status_code,201)
            self.assertEqual(self.post('/v1/preferences/'+p['id']+'/vote',dict(choice='tie',reason='Duplicate'),'reviewer').status_code,409)
        g=self.get('/v1/gates/'+id).json();self.assertTrue(g['eligible'])
        self.assertEqual(self.post('/v1/gates/'+id+'/decision',dict(approve=True,rationale='Verified fixture'),'reviewer').status_code,201)
        self.assertEqual(self.post('/v1/gates/'+id+'/decision',dict(approve=True,rationale='Duplicate'),'reviewer').status_code,409)
        self.assertTrue(self.get('/v1/gates/'+id).json()['decision']['approved'])
    def test_payload_bound(self):
        self.assertEqual(self.c.post('/v1/datasets',content='x'*2097153,headers=self.h()).status_code,413)
    def test_schema_and_dashboard(self):
        self.assertEqual(self.c.get('/').status_code,200);self.assertEqual(self.c.get('/assets/app.js').status_code,200)
        self.assertEqual(self.get('/v1/schema').status_code,200)
    def test_persistence(self):
        d=self.dataset()
        with TestClient(create_app(self.cfg)) as c:self.assertEqual(c.get('/v1/datasets/'+d,headers=self.h()).status_code,200)
    def test_judge_error_fail_closed(self):
        d=self.dataset()
        with patch('evaliq.api.judge_identity',return_value='mock'),patch('evaliq.api.make_judge',return_value=lambda c,o: {'correctness':float('nan'),'grounding':1,'reason':'bad'}):
            r=self.post('/v1/runs',dict(dataset_id=d,model='x',model_revision='1',judge='openai',observations=BASE))
        self.assertEqual(r.status_code,502)
        self.assertEqual(self.get('/v1/runs').json(),[])
        self.assertTrue(any(a['action']=='run.failed' for a in self.get('/v1/audit','reviewer').json()))
    def test_performance_and_unknown_case(self):
        d=self.dataset();x=copy.deepcopy(BASE);x[0]['latency_ms']=6000
        r=self.run_it(d,x);self.assertFalse(r['result']['quality_pass'])
        x[0]['case_id']='unknown'
        self.assertEqual(self.post('/v1/runs',dict(dataset_id=d,model='x',model_revision='1',observations=x)).status_code,422)
    def test_external_off(self):
        d=self.dataset();r=self.post('/v1/runs',dict(dataset_id=d,model='x',model_revision='v1',judge='openai',observations=BASE))
        self.assertEqual(r.status_code,422)
if __name__=='__main__':unittest.main()
