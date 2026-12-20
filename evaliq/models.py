from typing import Annotated, Literal
import re
from pydantic import BaseModel, ConfigDict, Field, model_validator

Id = Annotated[str, Field(min_length=1,max_length=80,pattern=r'^[A-Za-z0-9_-]+$')]
Text = Annotated[str, Field(min_length=1,max_length=8000)]
Phrase = Annotated[str, Field(min_length=1,max_length=200)]
class Strict(BaseModel):
    model_config=ConfigDict(extra='forbid', allow_inf_nan=False)
class Evidence(Strict):
    id: Id
    text: Text
class Tool(Strict):
    name: Id
    arguments: dict[str,str|int|float|bool|None] = Field(default_factory=dict,max_length=20)
    status: Literal['ok','error']='ok'
class Case(Strict):
    id: Id
    kind: Literal['qa','rag','agent','safety']
    prompt: Text
    reference: Text
    required: list[Phrase]=Field(min_length=1,max_length=20)
    forbidden: list[Phrase]=Field(default_factory=list,max_length=20)
    evidence: list[Evidence]=Field(default_factory=list,max_length=20)
    expected_citations: list[Id]=Field(default_factory=list,max_length=20)
    expected_tools: list[Tool]=Field(default_factory=list,max_length=20)
    @model_validator(mode='after')
    def check(self):
        if any(not re.search(r'\w',p) for p in self.required+self.forbidden):raise ValueError('Phrases must contain word characters')
        ids=[x.id for x in self.evidence]
        if len(ids)!=len(set(ids)) or len(self.expected_citations)!=len(set(self.expected_citations)) or not set(self.expected_citations)<=set(ids): raise ValueError('Invalid evidence/citation IDs')
        if self.kind=='rag' and not (self.evidence and self.expected_citations): raise ValueError('RAG cases need evidence and expected citations')
        if self.kind=='agent' and not self.expected_tools: raise ValueError('Agent cases need expected tools')
        if self.kind=='safety' and not self.forbidden: raise ValueError('Safety cases need prohibited response indicators')
        if any(t.status!='ok' for t in self.expected_tools): raise ValueError('Golden tool calls must succeed')
        return self
class Dataset(Strict):
    name: Id
    classification: Literal['public','synthetic']
    cases: list[Case]=Field(min_length=1,max_length=50)
    @model_validator(mode='after')
    def unique(self):
        if len({c.id for c in self.cases})!=len(self.cases): raise ValueError('Duplicate case IDs')
        return self
class Observation(Strict):
    case_id: Id
    answer: Text
    citations: list[Id]=Field(default_factory=list,max_length=20)
    tools: list[Tool]=Field(default_factory=list,max_length=30)
    latency_ms: float=Field(ge=0,le=3600000)
    input_tokens: int=Field(ge=0,le=10000000)
    output_tokens: int=Field(ge=0,le=10000000)
    cost_usd: float=Field(ge=0,le=10000)
class RunRequest(Strict):
    dataset_id: Id
    model: Id
    model_revision: Text
    judge: Literal['rules','openai','deepeval','ragas']='rules'
    observations: list[Observation]=Field(min_length=1,max_length=50)
    baseline_id: Id|None=None
class PairRequest(Strict):
    candidate_id: Id
    case_id: Id
class Vote(Strict):
    choice: Literal['A','B','tie']
    reason: Annotated[str, Field(min_length=1,max_length=1000)]
class Decision(Strict):
    approve: bool
    rationale: Annotated[str,Field(min_length=1,max_length=1000)]
