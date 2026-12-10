#!/usr/bin/env python3
"""Supermath bounded batch runner v0.3.2."""
from __future__ import annotations
import argparse
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
sys.dont_write_bytecode = True
RUNNER_ID='supermath_batch_runner'
RUNNER_VERSION='0.3.2'

def stable_hash(o):
    return hashlib.sha256(json.dumps(o,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()

def load(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module

def run_job(job,root):
    failures=[]
    results=[]
    if not isinstance(job,dict) or not job.get('job_id'):
        failures.append('ERR_JOB_ID_MISSING')
    tasks=job.get('tasks',[]) if isinstance(job,dict) else []
    if not isinstance(tasks,list):
        failures.append('ERR_TASKS_NOT_LIST'); tasks=[]
    construction=load(root/'prg/engines/cpog_construction/supermath_construction_engine_v0.1.0.py','construction')
    tokenizer=load(root/'prg/engines/tokenizer_math/tokenizer_math_compiler_v0.1.0.py','tokenizer_math')
    for i,t in enumerate(tasks):
        if not isinstance(t,dict) or not t.get('task_id'):
            failures.append(f'ERR_TASK_{i}_ID_MISSING'); continue
        if t.get('protected_action') or t.get('training_execution') or t.get('external_execution'):
            failures.append(f'ERR_TASK_{i}_PROTECTED_ACTION'); continue
        op=t.get('operation','dry_run')
        try:
            if op=='construct':
                result=construction.construct_candidates(t.get('problem'))
            elif op=='compile_tokenizer':
                result=tokenizer.compile_blueprints(t.get('request'),root)
            elif op=='dry_run':
                result={'status':'DRY_RUN_ONLY'}
            else:
                failures.append(f'ERR_TASK_{i}_UNSUPPORTED_OPERATION'); continue
            results.append({'task_id':t['task_id'],'operation':op,'result':result})
        except Exception as exc:
            failures.append(f'ERR_TASK_{i}_{op.upper()}:{exc}')
    out={'runner_id':RUNNER_ID,'runner_version':RUNNER_VERSION,'job_id':job.get('job_id') if isinstance(job,dict) else None,'task_count':len(tasks),'proposal_execution_permitted':True,'training_execution':False,'protected_action_execution':False,'validation_status':'FAIL' if failures else 'PASS','failure_records':failures,'results':results,'claim_boundary':'Only proposal construction, tokenizer blueprint compilation, and dry-run tasks execute.'}
    out['audit_hash_sha256']=stable_hash(out)
    return out

def main(argv=None):
    ap=argparse.ArgumentParser(); ap.add_argument('--job'); ap.add_argument('--out'); ap.add_argument('--self-test',action='store_true'); a=ap.parse_args(argv)
    root=Path(__file__).resolve().parents[2]
    if a.self_test and not a.job:
        request=json.loads((root/'fixtures/tokenizer/tokenizer_math_request_v0.1.0.json').read_text(encoding='utf-8'))
        job={'job_id':'SELFTEST-BATCH-032','tasks':[{'task_id':'T1','operation':'dry_run'},{'task_id':'T2','operation':'compile_tokenizer','request':request}]}
    elif a.job:
        job=json.loads(Path(a.job).read_text(encoding='utf-8'))
    else:
        raise SystemExit('--job or --self-test required')
    out=run_job(job,root)
    if a.self_test:
        out['self_test_status']=out['validation_status'] if len(out.get('results',[]))==2 else 'FAIL'
        out['audit_hash_sha256']=stable_hash({k:v for k,v in out.items() if k!='audit_hash_sha256'})
    data=json.dumps(out,indent=2,sort_keys=True,ensure_ascii=False)+'\n'
    if a.out: Path(a.out).write_text(data,encoding='utf-8')
    print(data,end='')
    return 0 if out['validation_status']=='PASS' and (not a.self_test or out.get('self_test_status')=='PASS') else 2

if __name__=='__main__':
    raise SystemExit(main())
