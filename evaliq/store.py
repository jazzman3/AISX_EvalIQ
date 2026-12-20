import sqlite3,json,uuid
from pathlib import Path
from contextlib import contextmanager
from datetime import datetime,timezone
from .scoring import canonical,digest
def now():return datetime.now(timezone.utc).isoformat()
def uid():return uuid.uuid4().hex
class Conflict(Exception):pass
class Missing(Exception):pass
class Store:
    def __init__(self,path):
        self.path=path;Path(path).parent.mkdir(parents=True,exist_ok=True)
        with self.tx() as db:
            db.execute('PRAGMA journal_mode=WAL')
            db.executescript('''
            CREATE TABLE IF NOT EXISTS records(tenant TEXT NOT NULL,kind TEXT NOT NULL,id TEXT NOT NULL,created TEXT NOT NULL,body TEXT NOT NULL,PRIMARY KEY(tenant,kind,id));
            CREATE INDEX IF NOT EXISTS rec_list ON records(tenant,kind,created DESC);
            CREATE TABLE IF NOT EXISTS audits(tenant TEXT,created TEXT,actor TEXT,action TEXT,target TEXT);
            CREATE INDEX IF NOT EXISTS audit_list ON audits(tenant,created DESC);
            ''')
    @contextmanager
    def tx(self,write=False):
        db=sqlite3.connect(self.path,timeout=10)
        try:
            if write:db.execute('BEGIN IMMEDIATE')
            yield db
            db.commit()
        except:db.rollback();raise
        finally:db.close()
    def insert(self,db,p,kind,id,body):
        try:db.execute('INSERT INTO records VALUES(?,?,?,?,?)',(p.tenant,kind,id,now(),canonical(body)))
        except sqlite3.IntegrityError:raise Conflict('Already exists')
        self.audit(db,p,kind+'.created',id)
    def audit(self,db,p,action,id):
        db.execute('INSERT INTO audits VALUES(?,?,?,?,?)',(p.tenant,now(),p.actor,action,id))
    def fetch(self,db,tenant,kind,id):
        row=db.execute('SELECT body FROM records WHERE tenant=? AND kind=? AND id=?',(tenant,kind,id)).fetchone()
        if not row:raise Missing('Not found')
        return json.loads(row[0])
    def get(self,p,kind,id):
        with self.tx() as db:return self.fetch(db,p.tenant,kind,id)
    def rows(self,db,tenant,kind,limit=200):
        return [json.loads(r[0]) for r in db.execute('SELECT body FROM records WHERE tenant=? AND kind=? ORDER BY created DESC LIMIT ?',(tenant,kind,limit))]
    def list(self,p,kind,limit=100):
        with self.tx() as db:return self.rows(db,p.tenant,kind,limit)
    def dataset(self,p,dataset):
        body=dataset.model_dump()
        with self.tx(True) as db:
            versions=[json.loads(r[0]) for r in db.execute("SELECT body FROM records WHERE tenant=? AND kind='dataset'",(p.tenant,))]
            v=max([x['version'] for x in versions if x['name']==dataset.name],default=0)+1
            record={'id':uid(),'name':dataset.name,'version':v,'digest':digest(body),'dataset':body,'actor':p.actor,'created':now()}
            self.insert(db,p,'dataset',record['id'],record)
            return record
    def save(self,p,kind,body):
        with self.tx(True) as db:self.insert(db,p,kind,body['id'],body)
        return body
    def pair(self,p,candidate,baseline,case_id,swap):
        key=digest([candidate['id'],case_id,p.actor])
        with self.tx(True) as db:
            try:return self.fetch(db,p.tenant,'pair',key)
            except Missing:pass
            by=lambda run:next((x['observation'] for x in run['result']['cases'] if x['case_id']==case_id),None)
            c,b=by(candidate),by(baseline)
            if c is None or b is None:raise Missing('Case not found')
            body={'id':key,'actor':p.actor,'candidate_id':candidate['id'],'baseline_id':baseline['id'],'case_id':case_id,'candidate_side':'B' if swap else 'A','A':b['answer'] if swap else c['answer'],'B':c['answer'] if swap else b['answer']}
            self.insert(db,p,'pair',key,body)
            return body
    def vote(self,p,pairid,vote):
        with self.tx(True) as db:
            pair=self.fetch(db,p.tenant,'pair',pairid)
            if db.execute("SELECT 1 FROM records WHERE tenant=? AND kind='decision' AND id=?",(p.tenant,pair['candidate_id'])).fetchone():raise Conflict('Evaluation has a final decision')
            if pair['actor']!=p.actor:raise Missing('Not found')
            rec={'id':pairid,'actor':p.actor,'candidate_id':pair['candidate_id'],'case_id':pair['case_id'],'outcome':'tie' if vote.choice=='tie' else 'candidate' if vote.choice==pair['candidate_side'] else 'baseline','reason':vote.reason,'created':now()}
            self.insert(db,p,'vote',pairid,rec)
            return rec
    def tally(self,db,tenant,candidate_id):
        votes=[json.loads(r[0]) for r in db.execute("SELECT body FROM records WHERE tenant=? AND kind='vote'",(tenant,))]
        votes=[v for v in votes if v['candidate_id']==candidate_id]
        counts={k:sum(v['outcome']==k for v in votes) for k in ('candidate','baseline','tie')}
        return {**counts,'votes':len(votes),'distinct_cases':len({v['case_id'] for v in votes}),'preference_rate':(counts['candidate']+.5*counts['tie'])/len(votes) if votes else None}
    def audit_list(self,p):
        with self.tx() as db:return [dict(zip(('created','actor','action','target'),r)) for r in db.execute('SELECT created,actor,action,target FROM audits WHERE tenant=? ORDER BY created DESC LIMIT 100',(p.tenant,))]
