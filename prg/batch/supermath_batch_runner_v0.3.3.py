#!/usr/bin/env python3
"""Supermath bounded batch runner v0.3.3."""
from __future__ import annotations
import argparse
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
sys.dont_write_bytecode=True
RUNNER_ID='supermath_batch_runner'; RUNNER_VERSION='0.3.3'

def stable_hash(value): return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()
def load(path,name):
    spec=importlib.util.spec_from_file_location(name,path); module=importlib.util.module_from_spec(spec); assert spec.loader is not None; spec.loader.exec_module(module); return module

def run_job(job,root):
    failures=[]; results=[]
    if not isinstance(job,dict) or not job.get('job_id'): failures.append('ERR_JOB_ID_MISSING')
    tasks=job.get('tasks',[]) if isinstance(job,dict) else []
    if not isinstance(tasks,list): failures.append('ERR_TASKS_NOT_LIST'); tasks=[]
    construction=load(root/'prg/engines/cpog_construction/supermath_construction_engine_v0.1.0.py','construction')
    tokenizer=load(root/'prg/engines/tokenizer_math/tokenizer_math_compiler_v0.1.0.py','tokenizer_math')
    evaluator=load(root/'prg/engines/tokenizer_eval/tokenizer_corpus_evaluator_v0.1.0.py','tokenizer_eval')
    for index,task in enumerate(tasks):
        if not isinstance(task,dict) or not task.get('task_id'): failures.append(f'ERR_TASK_{index}_ID_MISSING'); continue
        if task.get('protected_action') or task.get('external_execution') or task.get('production_promotion') or task.get('model_training_execution'):
            failures.append(f'ERR_TASK_{index}_PROTECTED_ACTION'); continue
        operation=task.get('operation','dry_run')
        try:
            if operation=='construct': result=construction.construct_candidates(task.get('problem'))
            elif operation=='compile_tokenizer': result=tokenizer.compile_blueprints(task.get('request'),root)
            elif operation=='evaluate_tokenizer': result=evaluator.evaluate(task.get('request'),root)
            elif operation=='dry_run': result={'status':'DRY_RUN_ONLY'}
            else: failures.append(f'ERR_TASK_{index}_UNSUPPORTED_OPERATION'); continue
            results.append({'task_id':task['task_id'],'operation':operation,'result':result})
        except Exception as exc:
            failures.append(f'ERR_TASK_{index}_{operation.upper()}:{exc}')
    out={'runner_id':RUNNER_ID,'runner_version':RUNNER_VERSION,'job_id':job.get('job_id') if isinstance(job,dict) else None,'task_count':len(tasks),'proposal_execution_permitted':True,'bounded_corpus_evaluation_permitted':True,'production_promotion':False,'model_training_execution':False,'protected_action_execution':False,'validation_status':'FAIL' if failures else 'PASS','failure_records':failures,'results':results,'claim_boundary':'Only proposal construction, blueprint compilation, bounded embedded-corpus evaluation, and dry-run tasks execute.'}
    out['audit_hash_sha256']=stable_hash(out); return out

def main(argv=None):
    parser=argparse.ArgumentParser(); parser.add_argument('--job'); parser.add_argument('--out'); parser.add_argument('--self-test',action='store_true'); args=parser.parse_args(argv)
    root=Path(__file__).resolve().parents[2]
    if args.self_test and not args.job:
        tokenizer_request=json.loads((root/'fixtures/tokenizer/tokenizer_math_request_v0.1.0.json').read_text(encoding='utf-8'))
        evaluation_request=json.loads((root/'fixtures/tokenizer_eval/tokenizer_corpus_evaluation_request_v0.1.0.json').read_text(encoding='utf-8'))
        job={'job_id':'SELFTEST-BATCH-033','tasks':[{'task_id':'T1','operation':'dry_run'},{'task_id':'T2','operation':'compile_tokenizer','request':tokenizer_request},{'task_id':'T3','operation':'evaluate_tokenizer','request':evaluation_request}]}
    elif args.job: job=json.loads(Path(args.job).read_text(encoding='utf-8'))
    else: raise SystemExit('--job or --self-test required')
    out=run_job(job,root)
    if args.self_test:
        out['self_test_status']=out['validation_status'] if len(out.get('results',[]))==3 else 'FAIL'; out['audit_hash_sha256']=stable_hash({key:value for key,value in out.items() if key!='audit_hash_sha256'})
    data=json.dumps(out,indent=2,sort_keys=True,ensure_ascii=False)+'\n'
    if args.out: Path(args.out).parent.mkdir(parents=True,exist_ok=True); Path(args.out).write_text(data,encoding='utf-8')
    print(data,end=''); return 0 if out['validation_status']=='PASS' and (not args.self_test or out.get('self_test_status')=='PASS') else 2

if __name__=='__main__':
    raise SystemExit(main())
