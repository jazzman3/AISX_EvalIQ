"""Run an end-to-end synthetic benchmark against the authorized local/API service."""
import json,os
from pathlib import Path
import httpx
ROOT=Path(__file__).parent
def load(name):return json.loads((ROOT/name).read_text())
url=os.getenv('EVALIQ_API_URL','http://127.0.0.1:8000')
editor=os.environ['EVALIQ_API_TOKEN']
with httpx.Client(base_url=url,headers={'Authorization':'Bearer '+editor},timeout=30,trust_env=False) as c:
    def post(path,body):
        r=c.post(path,json=body);r.raise_for_status();return r.json()
    d=post('/v1/datasets',load('dataset.json'))
    args={'dataset_id':d['id'],'model':'fixture-baseline','model_revision':'synthetic-v1','judge':'rules','observations':load('baseline_observations.json')}
    base=post('/v1/runs',args)
    good=post('/v1/runs',{**args,'model':'fixture-candidate','model_revision':'synthetic-v2','baseline_id':base['id'],'observations':load('candidate_observations.json')})
    bad=post('/v1/runs',{**args,'model':'fixture-regression','model_revision':'synthetic-bad','baseline_id':base['id'],'observations':load('regression_observations.json')})
    print(json.dumps({k:{'id':r['id'],'summary':r['result']['summary'],'quality_pass':r['result']['quality_pass'],'comparison':r['comparison']} for k,r in [('baseline',base),('candidate',good),('regression',bad)]},indent=2))
    assert base['result']['quality_pass'] and good['result']['quality_pass'] and not bad['result']['quality_pass']
