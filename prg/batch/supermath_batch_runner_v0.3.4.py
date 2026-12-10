#!/usr/bin/env python3
"""Strict bounded Supermath batch runner v0.3.4."""
from __future__ import annotations
import argparse,hashlib,importlib.util,json,sys
from pathlib import Path
sys.dont_write_bytecode=True
RUNNER_ID='supermath_batch_runner';RUNNER_VERSION='0.3.4';TOP={'job_id','job_version','tasks'};TASK={'task_id','operation','problem','request','protected_action','external_execution','production_promotion','model_training_execution'}
def stable(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()
def load(p,n):s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);assert s.loader;s.loader.exec_module(m);return m
def boolean(v,f):
 if not isinstance(v,bool):raise ValueError(f'{f} must be JSON Boolean')
 return v
def run_job(job,root):
 if not isinstance(job,dict) or set(job)-TOP:raise ValueError('batch job has unsupported fields')
 if not isinstance(job.get('job_id'),str) or not job['job_id']:raise ValueError('job_id required')
 if job.get('job_version')!='1':raise ValueError('job_version must equal 1')
 tasks=job.get('tasks');
 if not isinstance(tasks,list) or not 1<=len(tasks)<=32:raise ValueError('tasks must contain 1..32 records')
 c=load(root/'prg/engines/cpog_construction/supermath_construction_engine_v0.2.0.py','c');t=load(root/'prg/engines/tokenizer_math/tokenizer_math_compiler_v0.1.1.py','t');e=load(root/'prg/engines/tokenizer_eval/tokenizer_corpus_evaluator_v0.1.1.py','e');results=[]
 for i,x in enumerate(tasks):
  if not isinstance(x,dict) or set(x)-TASK:raise ValueError(f'task {i} has unsupported fields')
  if not isinstance(x.get('task_id'),str) or not x['task_id']:raise ValueError(f'task {i} task_id required')
  for k in ('protected_action','external_execution','production_promotion','model_training_execution'):
   if boolean(x.get(k,False),f'task {i}.{k}'):raise ValueError(f'task {i} prohibited action {k}')
  op=x.get('operation')
  if op=='construct':r=c.construct_candidates(x.get('problem'))
  elif op=='compile_tokenizer':r=t.compile_blueprints(x.get('request'),root)
  elif op=='evaluate_tokenizer':r=e.evaluate(x.get('request'),root)
  elif op=='dry_run':r={'status':'DRY_RUN_ONLY'}
  else:raise ValueError(f'task {i} unsupported operation')
  results.append({'task_id':x['task_id'],'operation':op,'result':r})
 out={'runner_id':RUNNER_ID,'runner_version':RUNNER_VERSION,'job_id':job['job_id'],'task_count':len(tasks),'proposal_execution_permitted':True,'bounded_corpus_evaluation_permitted':True,'production_promotion':False,'model_training_execution':False,'protected_action_execution':False,'validation_status':'PASS','failure_records':[],'results':results,'claim_boundary':'Only local proposal construction, blueprint compilation, bounded embedded-corpus evaluation, and dry-run tasks execute.'};out['audit_hash_sha256']=stable(out);return out
def sample(root):return {'job_id':'SELFTEST-BATCH-034','job_version':'1','tasks':[{'task_id':'T1','operation':'dry_run'},{'task_id':'T2','operation':'compile_tokenizer','request':json.loads((root/'fixtures/tokenizer/tokenizer_math_request_v0.1.0.json').read_text())},{'task_id':'T3','operation':'evaluate_tokenizer','request':json.loads((root/'fixtures/tokenizer_eval/tokenizer_corpus_evaluation_request_v0.1.0.json').read_text())}]}
def main(argv=None):
 p=argparse.ArgumentParser();p.add_argument('--job');p.add_argument('--out');p.add_argument('--self-test',action='store_true');a=p.parse_args(argv);root=Path(__file__).resolve().parents[2]
 try:
  job=sample(root) if a.self_test and not a.job else json.loads(Path(a.job).read_text());out=run_job(job,root)
  if a.self_test:
   out['self_test_status']='PASS' if len(out['results'])==3 else 'FAIL';out['audit_hash_sha256']=stable({k:v for k,v in out.items() if k!='audit_hash_sha256'})
 except Exception as e:out={'runner_id':RUNNER_ID,'runner_version':RUNNER_VERSION,'validation_status':'FAIL','failure_records':[str(e)]};out['audit_hash_sha256']=stable(out)
 data=json.dumps(out,indent=2,sort_keys=True,ensure_ascii=False)+'\n';print(data,end='')
 if a.out:Path(a.out).parent.mkdir(parents=True,exist_ok=True);Path(a.out).write_text(data)
 return 0 if out.get('validation_status')=='PASS' and (not a.self_test or out.get('self_test_status')=='PASS') else 2
if __name__=='__main__':raise SystemExit(main())
