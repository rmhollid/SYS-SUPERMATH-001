#!/usr/bin/env python3
"""CLI/serial mathematical result and exit-status coherence regression."""
import json, subprocess, sys, tempfile
from pathlib import Path
sys.dont_write_bytecode=True
CASES={
 'construct':('fixtures/construction/tokenizer_problem_v0.1.0.json','--problem'),
 'validate_problem':('fixtures/construction/tokenizer_problem_v0.1.0.json','--problem'),
 'compile_tokenizer':('fixtures/tokenizer/tokenizer_math_request_v0.1.0.json','--request'),
 'validate_tokenizer':('fixtures/tokenizer/tokenizer_math_request_v0.1.0.json','--request'),
 'evaluate_tokenizer':('fixtures/tokenizer_eval/tokenizer_corpus_evaluation_request_v0.1.0.json','--request'),
 'validate_evaluation':('fixtures/tokenizer_eval/tokenizer_corpus_evaluation_request_v0.1.0.json','--request'),
 'adaptive_search':('fixtures/construction/adaptive_search_request_v0.1.0.json','--request'),
 'scaled_search':('fixtures/construction/scaled_search_request_v0.1.0.json','--request')}
def run(root,version):
 root=Path(root).resolve(); entry=json.loads((root/f'indexes/RUNTIME_ENTRYPOINT_MAP_v{version}.json').read_text())['entrypoints']; cli=[sys.executable,str(root/entry['cli']['path'])]; checks=[]
 def ck(name,ok,**kw):checks.append(dict(name=name,passed=bool(ok),**kw))
 def call(args,raw=b''):
  return subprocess.run(cli+args,cwd=root,input=raw,capture_output=True,timeout=30)
 requests=[]
 for op,(rel,flag) in CASES.items():
  requests.append(dict(format='supermath-serial-request/v1',request_id=op,operation=op,payload=json.loads((root/rel).read_text())))
  requests.append(dict(format='supermath-serial-request/v1',request_id=op+'-invalid',operation=op,payload={}))
 serial=call(['serial'],b''.join(json.dumps(r).encode()+b'\n' for r in requests)); replies=[json.loads(x) for x in serial.stdout.splitlines()]; ck('serial_complete_session',serial.returncode==0 and not serial.stderr and len(replies)==len(requests) and all(a['request_id']==b['request_id'] for a,b in zip(requests,replies)),returncode=serial.returncode)
 lookup={x['request_id']:x for x in replies}
 with tempfile.TemporaryDirectory() as td:
  bad=Path(td)/'invalid.json';bad.write_text('{}'); output=Path(td)/'result.json'
  for op,(rel,flag) in CASES.items():
   p=call([op.replace('_','-'),flag,str(root/rel),'--out',str(output)]); obj=json.loads(p.stdout); raw=lookup[op]; math=obj['problem'] if op=='validate_problem' else {k:v for k,v in obj.items() if k!='runtime_audit_hash_sha256'}
   ck('valid_cli_serial_parity',p.returncode==0 and not p.stderr and raw['validation_status']=='PASS' and math==raw['result'] and json.loads(output.read_text())==obj,operation=op,cli_returncode=p.returncode,serial_status=raw['validation_status'],result_equal=math==raw['result'])
   p=call([op.replace('_','-'),flag,str(bad)]); obj=json.loads(p.stdout); raw=lookup[op+'-invalid'];ck('invalid_cli_serial_parity',p.returncode==2 and not p.stderr and obj.get('validation_status')=='FAIL' and raw['validation_status']=='FAIL' and raw['result'] is None,operation=op,cli_returncode=p.returncode,serial_status=raw['validation_status'])
 return dict(validation_status='PASS' if all(c['passed'] for c in checks) else 'FAIL',check_count=len(checks),passed_count=sum(c['passed'] for c in checks),checks=checks)
if __name__=='__main__':
 r=run(Path(sys.argv[1]),sys.argv[2]);print(json.dumps(r,indent=2,sort_keys=True));raise SystemExit(r['validation_status']!='PASS')
