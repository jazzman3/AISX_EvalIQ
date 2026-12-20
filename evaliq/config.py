import os,json,hmac,hashlib
from dataclasses import dataclass
@dataclass(frozen=True)
class Principal:
    tenant:str
    actor:str
    role:str
@dataclass(frozen=True)
class Config:
    db: str
    tokens: tuple
    external: bool=False
    judge_model: str=''
    judge_url: str=''
    judge_key: str=''
    @classmethod
    def from_env(cls):
        raw=json.loads(os.environ.get('EVALIQ_TOKENS','{}'))
        if not raw or not isinstance(raw,dict): raise ValueError('Configure EVALIQ_TOKENS')
        tokens=[]
        for token,v in raw.items():
            if len(token)<32 or not isinstance(v,dict) or set(v)!={'tenant','actor','role'} or v['role'] not in {'editor','reader','reviewer'} or any(not isinstance(v[k],str) or not v[k] or len(v[k])>80 for k in ('tenant','actor')): raise ValueError('Invalid token mapping')
            tokens.append((hashlib.sha256(token.encode()).digest(),Principal(**v)))
        return cls(os.getenv('EVALIQ_DB','state/evaliq.db'),tuple(tokens),os.getenv('EVALIQ_EXTERNAL')=='1',os.getenv('EVALIQ_JUDGE_MODEL',''),os.getenv('EVALIQ_JUDGE_URL',''),os.getenv('EVALIQ_JUDGE_KEY',''))
    def authenticate(self,token):
        if not token or len(token)>512:return None
        hashed=hashlib.sha256(token.encode()).digest()
        return next((p for digest,p in self.tokens if hmac.compare_digest(digest,hashed)),None)
