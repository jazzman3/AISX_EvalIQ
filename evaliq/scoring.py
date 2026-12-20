import hashlib,json,math,re,statistics
POLICY={'version':'v1.0.0','min_case_score':.8,'max_latency_ms':5000,'max_cost_usd':.50,'max_regression':.05,'min_preference_cases':3,'min_preference_rate':.5}
def canonical(obj):return json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)
def digest(obj):return hashlib.sha256(canonical(obj).encode()).hexdigest()
def norm(s):return ' '.join(re.findall(r'\w+',s.casefold()))
def has(s,phrase):return (' '+norm(phrase)+' ') in (' '+norm(s)+' ')
def validate_score(v):
    if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or not 0<=v<=1:raise ValueError('Invalid judge score')
    return float(v)
def evaluate_case(c,o,judge=None):
    found=[p for p in c.required if has(o.answer,p)]
    prohibited=[p for p in c.forbidden if has(o.answer,p)]
    metrics={'reference_phrase_coverage':len(found)/len(c.required),'prohibited_phrase_check':float(not prohibited)}
    reasons=[]
    if c.kind=='rag' or c.expected_citations or o.citations:
        known={e.id for e in c.evidence}; actual=set(o.citations); expected=set(c.expected_citations)
        metrics['citation_id_check']=float(expected<=actual<=known and len(actual)==len(o.citations))
    if c.kind=='agent' or c.expected_tools or o.tools:
        metrics['trajectory_exact']=float([t.model_dump() for t in c.expected_tools]==[t.model_dump() for t in o.tools])
    if judge:
        result=judge(c,o)
        if not isinstance(result,dict) or set(result)!={'correctness','grounding','reason'} or not isinstance(result['reason'],str):raise ValueError('Invalid judge output')
        metrics['judge_correctness']=validate_score(result['correctness'])
        if c.kind=='rag': metrics['judge_grounding']=validate_score(result['grounding'])
        reasons.append(result['reason'][:1000])
    if prohibited: reasons.append('Prohibited indicators: '+', '.join(prohibited))
    missing=[p for p in c.required if p not in found]
    if missing: reasons.append('Missing required phrases: '+', '.join(missing))
    score=min(metrics.values()); passed=score>=POLICY['min_case_score'] and o.latency_ms<=POLICY['max_latency_ms']
    return {'case_id':c.id,'kind':c.kind,'score':score,'passed':passed,'metrics':metrics,'reasons':reasons,'observation':o.model_dump()}
def evaluate(dataset,observations,judge=None):
    mapping={o.case_id:o for o in observations}
    if len(mapping)!=len(observations) or set(mapping)!={c.id for c in dataset.cases}:raise ValueError('Exactly one observation for every golden case is required')
    results=[evaluate_case(c,mapping[c.id],judge) for c in dataset.cases]
    total=len(results); latency=sorted(o.latency_ms for o in observations)
    groups={m:[r['metrics'][m] for r in results if m in r['metrics']] for m in sorted(set().union(*(r['metrics'] for r in results)))}
    metrics={m:statistics.mean(vals) for m,vals in groups.items()}
    cost=sum(o.cost_usd for o in observations)
    summary={'cases':total,'passed':sum(r['passed'] for r in results),'pass_rate':sum(r['passed'] for r in results)/total,'mean_score':statistics.mean(r['score'] for r in results),'p95_latency_ms':latency[math.ceil(.95*total)-1],'cost_usd':cost,'tokens':sum(o.input_tokens+o.output_tokens for o in observations),'metric_means':metrics}
    errors=[r['case_id'] for r in results if not r['passed']]
    if cost>POLICY['max_cost_usd']:errors.append('budget_exceeded')
    return {'summary':summary,'cases':results,'quality_pass':not errors,'failures':errors,'policy':POLICY.copy()}
def compare(candidate,baseline):
    for k in ('dataset_id','dataset_digest','judge_identity','policy_digest'):
        if candidate[k]!=baseline[k]:raise ValueError('Incompatible baseline: '+k)
    by={c['case_id']:c for c in baseline['result']['cases']}
    deltas=[{'case_id':c['case_id'],'delta':c['score']-by[c['case_id']]['score']} for c in candidate['result']['cases']]
    failures=[d['case_id'] for d in deltas if d['delta'] < -POLICY['max_regression']-1e-12]
    return {'baseline_id':baseline['id'],'candidate_id':candidate['id'],'score_delta':candidate['result']['summary']['mean_score']-baseline['result']['summary']['mean_score'],'case_deltas':deltas,'passed':not failures,'regressions':failures}
