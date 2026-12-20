import argparse,json,os,sys
from pathlib import Path
import httpx
import uvicorn
def main():
    parser=argparse.ArgumentParser(description='AISX EvalIQ API client')
    parser.add_argument('--url',default=os.getenv('EVALIQ_API_URL','http://127.0.0.1:8000'))
    sub=parser.add_subparsers(dest='command',required=True)
    sub.add_parser('serve')
    for name in ('dataset','run'):
        p=sub.add_parser(name);p.add_argument('file')
    p=sub.add_parser('gate');p.add_argument('run_id');p.add_argument('--require-approval',action='store_true')
    p=sub.add_parser('export');p.add_argument('run_id');p.add_argument('output')
    p=sub.add_parser('telemetry');p.add_argument('run_id');p.add_argument('backend',choices=['mlflow','langsmith'])
    args=parser.parse_args()
    if args.command=='serve':
        uvicorn.run('evaliq.api:create_app',factory=True,host='127.0.0.1',port=8000);return
    key=os.environ.get('EVALIQ_API_TOKEN')
    if not key:parser.error('EVALIQ_API_TOKEN required')
    with httpx.Client(base_url=args.url,headers={'Authorization':'Bearer '+key},timeout=300,follow_redirects=False,trust_env=False) as c:
        if args.command in ('dataset','run'):
            response=c.post('/v1/datasets' if args.command=='dataset' else '/v1/runs',json=json.loads(Path(args.file).read_text()))
        elif args.command=='gate':response=c.get('/v1/gates/'+args.run_id)
        else:response=c.get('/v1/runs/'+args.run_id)
        response.raise_for_status();body=response.json()
        if args.command=='export':Path(args.output).write_text(json.dumps(body,indent=2));return
        if args.command=='telemetry':
            from .adapters import publish_metrics
            print(publish_metrics(body,args.backend));return
        print(json.dumps(body,indent=2))
        if args.command=='gate' and (not body['eligible'] or args.require_approval and not (body['decision'] and body['decision']['approved'])):sys.exit(2)
        if args.command=='run' and not body['result']['quality_pass']:sys.exit(2)
