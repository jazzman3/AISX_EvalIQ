import secrets,threading
from pathlib import Path
from fastapi import FastAPI,Depends,Header,HTTPException,Query,Request
from fastapi.responses import JSONResponse,FileResponse
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from .config import Config
from .models import Dataset,RunRequest,PairRequest,Vote,Decision
from .store import Store,Conflict,Missing,uid,now
from .scoring import evaluate,compare,digest,POLICY
from .adapters import make_judge,judge_identity,IntegrationError
STATIC=Path(__file__).parent/'static'
class BodyLimit:
    def __init__(self,app,limit=2*1024*1024):self.app=app;self.limit=limit
    async def __call__(self,scope,receive,send):
        if scope['type']!='http':return await self.app(scope,receive,send)
        chunks=[];total=0
        while True:
            msg=await receive()
            if msg['type']=='http.disconnect':return
            body=msg.get('body',b'');total+=len(body)
            if total>self.limit:return await JSONResponse({'detail':'Request too large'},status_code=413)(scope,receive,send)
            chunks.append(body)
            if not msg.get('more_body'):break
        delivered=False
        async def replay():
            nonlocal delivered
            if not delivered:
                delivered=True;return {'type':'http.request','body':b''.join(chunks),'more_body':False}
            return await receive()
        async def secured(message):
            if message['type']=='http.response.start':
                message['headers']=[*message.get('headers',[]),(b'x-content-type-options',b'nosniff'),(b'x-frame-options',b'DENY'),(b'cache-control',b'no-store'),(b'content-security-policy',b"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")]
            await send(message)
        return await self.app(scope,replay,secured)
def create_app(config=None):
    cfg=config or Config.from_env();store=Store(cfg.db); jobs=threading.BoundedSemaphore(2)
    app=FastAPI(title='AISX EvalIQ',version='1.0.0',docs_url=None,redoc_url=None,openapi_url=None)
    app.add_middleware(BodyLimit)
    @app.exception_handler(Missing)
    async def missing(req,exc):return JSONResponse({'detail':str(exc)},status_code=404)
    @app.exception_handler(Conflict)
    async def conflict(req,exc):return JSONResponse({'detail':str(exc)},status_code=409)
    @app.exception_handler(RequestValidationError)
    async def invalid(req,exc):return JSONResponse({'detail':'Invalid request','fields':[{'loc':e['loc'],'type':e['type']} for e in exc.errors()]},status_code=422)
    def principal(authorization:str|None=Header(default=None)):
        p=cfg.authenticate(authorization[7:] if authorization and authorization.startswith('Bearer ') else None)
        if p is None:raise HTTPException(401,'Authentication required')
        return p
    def editor(p=Depends(principal)):
        if p.role!='editor':raise HTTPException(403,'Editor role required')
        return p
    def reviewer(p=Depends(principal)):
        if p.role!='reviewer':raise HTTPException(403,'Reviewer role required')
        return p
    def safe_compare(c,b):
        try:return compare(c,b)
        except ValueError as e:raise HTTPException(409,str(e))
    def independent(p,c,b):
        if p.actor in {c['actor'],b['actor']}:raise HTTPException(403,'Independent reviewer required')
    def get_baseline(p,c):
        if not c.get('baseline_id'):raise HTTPException(409,'Candidate needs a compatible baseline')
        return store.get(p,'run',c['baseline_id'])
    @app.get('/')
    def index():return FileResponse(STATIC/'index.html')
    app.mount('/assets',StaticFiles(directory=STATIC),name='assets')
    @app.get('/health')
    def health():return {'status':'ok','version':'1.0.0'}
    @app.get('/ready')
    def ready():
        with store.tx() as db:db.execute('SELECT 1').fetchone()
        return {'status':'ready'}
    @app.get('/v1/me')
    def me(p=Depends(principal)):return {'tenant':p.tenant,'actor':p.actor,'role':p.role}
    @app.get('/v1/schema')
    def schema(p=Depends(principal)):return app.openapi()
    @app.get('/v1/policy')
    def policy(p=Depends(principal)):return POLICY
    @app.post('/v1/datasets',status_code=201)
    def create_dataset(body:Dataset,p=Depends(editor)):return store.dataset(p,body)
    @app.get('/v1/datasets')
    def datasets(p=Depends(principal),limit:int=Query(100,ge=1,le=200)):
        return [{k:v for k,v in x.items() if k!='dataset'}|{'cases':len(x['dataset']['cases'])} for x in store.list(p,'dataset',limit)]
    @app.get('/v1/datasets/{id}')
    def dataset(id:str,p=Depends(principal)):return store.get(p,'dataset',id)
    @app.post('/v1/runs',status_code=201)
    def create_run(body:RunRequest,p=Depends(editor)):
        d=store.get(p,'dataset',body.dataset_id)
        identity=body.judge
        try:identity=judge_identity(cfg,body.judge)
        except IntegrationError as e:raise HTTPException(422,str(e))
        if body.judge!='rules' and len(body.observations)>10:raise HTTPException(422,'External runs limited to 10 cases')
        rec={'id':uid(),'actor':p.actor,'created':now(),'dataset_id':d['id'],'dataset_digest':d['digest'],'model':body.model,'model_revision':body.model_revision,'judge_identity':identity,'policy_digest':digest(POLICY),'baseline_id':body.baseline_id,'assurance':'synthetic/rule checks only' if body.judge=='rules' else 'external judge; human verification required'}
        baseline=store.get(p,'run',body.baseline_id) if body.baseline_id else None
        if baseline:
            if any(rec[k]!=baseline[k] for k in ('dataset_id','dataset_digest','judge_identity','policy_digest')):raise HTTPException(409,'Incompatible baseline')
        if not jobs.acquire(False):raise HTTPException(429,'Evaluation worker limit reached')
        try:
            golden=Dataset.model_validate(d['dataset'])
            if len({o.case_id for o in body.observations})!=len(body.observations) or {o.case_id for o in body.observations}!={c.id for c in golden.cases}:raise HTTPException(422,'Exactly one observation per case required')
            try:rec['result']=evaluate(golden,body.observations,make_judge(cfg,body.judge))
            except Exception:
                # No partial or fabricated scores. Do not leak provider response or secrets.
                with store.tx(True) as db:store.audit(db,p,'run.failed',rec['id'])
                raise HTTPException(502,'Evaluation failed; no run scores saved')
            rec['comparison']=safe_compare(rec,baseline) if baseline else None
            return store.save(p,'run',rec)
        finally:jobs.release()
    @app.get('/v1/runs')
    def runs(p=Depends(principal),limit:int=Query(100,ge=1,le=200)):
        return [{k:v for k,v in x.items() if k!='result'}|{'summary':x['result']['summary'],'quality_pass':x['result']['quality_pass']} for x in store.list(p,'run',limit)]
    @app.get('/v1/runs/{id}')
    def run(id:str,p=Depends(principal)):return store.get(p,'run',id)
    @app.get('/v1/compare')
    def comparison(candidate_id:str,baseline_id:str,p=Depends(principal)):
        return safe_compare(store.get(p,'run',candidate_id),store.get(p,'run',baseline_id))
    @app.post('/v1/preferences/pair')
    def pair(body:PairRequest,p=Depends(reviewer)):
        c=store.get(p,'run',body.candidate_id);b=get_baseline(p,c);independent(p,c,b)
        rec=store.pair(p,c,b,body.case_id,secrets.randbelow(2))
        d=store.get(p,'dataset',c['dataset_id'])
        case=next(x for x in d['dataset']['cases'] if x['id']==body.case_id)
        return {k:rec[k] for k in ('id','case_id','A','B')}|{'prompt':case['prompt'],'reference':case['reference']}
    @app.post('/v1/preferences/{id}/vote',status_code=201)
    def vote(id:str,body:Vote,p=Depends(reviewer)):
        record=store.vote(p,id,body)
        return {'id':record['id'],'recorded':True}
    def gate(db,p,c):
        b=None
        if c.get('baseline_id'):b=store.fetch(db,p.tenant,'run',c['baseline_id'])
        tally=store.tally(db,p.tenant,c['id'])
        checks={'candidate_quality':c['result']['quality_pass'],'baseline_present':b is not None,'baseline_quality':bool(b and b['result']['quality_pass']),'no_regression':bool(c.get('comparison') and c['comparison']['passed']),'preference_coverage':tally['distinct_cases']>=POLICY['min_preference_cases'],'preference_rate':tally['preference_rate'] is not None and tally['preference_rate']>=POLICY['min_preference_rate']}
        return {'eligible':all(checks.values()),'checks':checks,'preferences':tally,'assurance':c['assurance']}
    @app.get('/v1/gates/{id}')
    def gate_status(id:str,p=Depends(principal)):
        with store.tx() as db:
            c=store.fetch(db,p.tenant,'run',id);g=gate(db,p,c)
            try:g['decision']=store.fetch(db,p.tenant,'decision',id)
            except Missing:g['decision']=None
            return g
    @app.post('/v1/gates/{id}/decision',status_code=201)
    def decide(id:str,body:Decision,p=Depends(reviewer)):
        with store.tx(True) as db:
            c=store.fetch(db,p.tenant,'run',id)
            b=store.fetch(db,p.tenant,'run',c['baseline_id']) if c.get('baseline_id') else c
            independent(p,c,b);g=gate(db,p,c)
            if body.approve and not g['eligible']:raise HTTPException(409,'Release gate is blocked')
            rec={'id':id,'reviewer':p.actor,'approved':body.approve,'rationale':body.rationale,'created':now(),'gate_snapshot':g,'scope':'evaluation approval only; not production deployment authorization'}
            store.insert(db,p,'decision',id,rec)
            return rec
    @app.get('/v1/audit')
    def audit(p=Depends(reviewer)):return store.audit_list(p)
    return app
