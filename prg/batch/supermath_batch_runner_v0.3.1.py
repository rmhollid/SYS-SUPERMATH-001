#!/usr/bin/env python3
"""Supermath bounded batch runner v0.3.1."""
from __future__ import annotations
import argparse, hashlib, importlib.util, json
from pathlib import Path
RUNNER_ID='supermath_batch_runner'; RUNNER_VERSION='0.3.1'
def stable_hash(o): return hashlib.sha256(json.dumps(o,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()
def engine(root):
 p=root/'prg/engines/cpog_construction/supermath_construction_engine_v0.1.0.py'; s=importlib.util.spec_from_file_location('sce',p); m=importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
def run_job(job,root):
 failures=[]; results=[]
 if not isinstance(job,dict) or not job.get('job_id'): failures.append('ERR_JOB_ID_MISSING')
 tasks=job.get('tasks',[]) if isinstance(job,dict) else []
 if not isinstance(tasks,list): failures.append('ERR_TASKS_NOT_LIST'); tasks=[]
 eng=engine(root)
 for i,t in enumerate(tasks):
  if not isinstance(t,dict) or not t.get('task_id'): failures.append(f'ERR_TASK_{i}_ID_MISSING'); continue
  if t.get('protected_action') and not t.get('math_gov_token_ref'): failures.append(f'ERR_TASK_{i}_GOV_TOKEN_MISSING'); continue
  op=t.get('operation','dry_run')
  if op=='construct':
   try: results.append({'task_id':t['task_id'],'operation':op,'result':eng.construct_candidates(t.get('problem'))})
   except Exception as exc: failures.append(f'ERR_TASK_{i}_CONSTRUCTION:{exc}')
  elif op=='dry_run': results.append({'task_id':t['task_id'],'operation':op,'status':'DRY_RUN_ONLY'})
  else: failures.append(f'ERR_TASK_{i}_UNSUPPORTED_OPERATION')
 out={'runner_id':RUNNER_ID,'runner_version':RUNNER_VERSION,'job_id':job.get('job_id') if isinstance(job,dict) else None,'task_count':len(tasks),'proposal_execution_permitted':True,'protected_action_execution':False,'validation_status':'FAIL' if failures else 'PASS','failure_records':failures,'results':results,'claim_boundary':'Only proposal construction and dry-run tasks execute; protected promotion remains external.'}; out['audit_hash_sha256']=stable_hash(out); return out
def main(argv=None):
 ap=argparse.ArgumentParser(); ap.add_argument('--job'); ap.add_argument('--out'); ap.add_argument('--self-test',action='store_true'); a=ap.parse_args(argv); root=Path(__file__).resolve().parents[2]
 if a.self_test and not a.job: job={'job_id':'SELFTEST-BATCH-031','tasks':[{'task_id':'T1','operation':'dry_run','protected_action':False}]}
 elif a.job: job=json.loads(Path(a.job).read_text(encoding='utf-8'))
 else: raise SystemExit('--job or --self-test required')
 out=run_job(job,root);
 if a.self_test: out['self_test_status']=out['validation_status']; out['audit_hash_sha256']=stable_hash({k:v for k,v in out.items() if k!='audit_hash_sha256'})
 data=json.dumps(out,indent=2,sort_keys=True,ensure_ascii=False)+'\n';
 if a.out: Path(a.out).write_text(data,encoding='utf-8')
 print(data,end=''); return 0 if out['validation_status']=='PASS' else 2
if __name__=='__main__': raise SystemExit(main())
