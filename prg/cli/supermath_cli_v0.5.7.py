#!/usr/bin/env python3
"""Supermath CLI v0.5.7."""
from __future__ import annotations
import argparse,json,subprocess,sys,importlib.util
from pathlib import Path
PROCESS_TIMEOUT_SECONDS=120
ROOT=Path(__file__).resolve().parents[2];RUNTIME=ROOT/'prg/supermath_runtime_v0.5.7.py';BATCH=ROOT/'prg/batch/supermath_batch_runner_v0.3.9.py';CI=ROOT/'prg/ci/supermath_ci_runner_v0.5.7.py';SCHEMA=ROOT/'prg/validation/supermath_schema_validator_v0.1.2.py';HOOK=ROOT/'prg/hooks/supermath_ai_hook_contract_v0.1.4.py'
def main(argv=None):
 p=argparse.ArgumentParser();s=p.add_subparsers(dest='command',required=True)
 for x in ('status','self-test','ci','hook-self-test'):s.add_parser(x)
 s.add_parser('serial',help='Sequential UTF-8 JSON-lines stdin/stdout; see STD-SUPERMATH-SERIAL-001 v0.1.0')
 for x in ('construct','validate-problem'):
  q=s.add_parser(x);q.add_argument('--problem',required=True);q.add_argument('--out')
 for x in ('compile-tokenizer','validate-tokenizer','evaluate-tokenizer','validate-evaluation'):
  q=s.add_parser(x);q.add_argument('--request',required=True);q.add_argument('--out')
 q=s.add_parser('scaled-search');q.add_argument('--request',required=True);q.add_argument('--out')
 q=s.add_parser('adaptive-search');q.add_argument('--request',required=True);q.add_argument('--out')
 q=s.add_parser('validate-schema');q.add_argument('--schema',required=True);q.add_argument('--instance',required=True);q.add_argument('--out')
 q=s.add_parser('batch');q.add_argument('--job',required=True);q.add_argument('--out')
 a=p.parse_args(argv)
 if a.command=='serial':
  sys.dont_write_bytecode=True
  spec=importlib.util.spec_from_file_location('supermath_serial',ROOT/'prg/cli/supermath_serial_v0.1.0.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
  return module.serve(sys.stdin.buffer,sys.stdout.buffer,ROOT)
 if a.command=='status':c=[sys.executable,str(RUNTIME),'--root',str(ROOT)]
 elif a.command=='self-test':c=[sys.executable,str(RUNTIME),'--root',str(ROOT),'--self-test']
 elif a.command=='ci':c=[sys.executable,str(CI),'--root',str(ROOT)]
 elif a.command=='hook-self-test':c=[sys.executable,str(HOOK),'--root',str(ROOT),'--self-test']
 elif a.command in ('construct','validate-problem'):c=[sys.executable,str(RUNTIME),'--root',str(ROOT),'--problem',a.problem]+(['--validate-problem'] if a.command=='validate-problem' else [])
 elif a.command in ('compile-tokenizer','validate-tokenizer'):c=[sys.executable,str(RUNTIME),'--root',str(ROOT),'--tokenizer-request',a.request]+(['--validate-tokenizer-request'] if a.command=='validate-tokenizer' else [])
 elif a.command in ('evaluate-tokenizer','validate-evaluation'):c=[sys.executable,str(RUNTIME),'--root',str(ROOT),'--evaluation-request',a.request]+(['--validate-evaluation-request'] if a.command=='validate-evaluation' else [])
 elif a.command=='scaled-search':c=[sys.executable,str(RUNTIME),'--root',str(ROOT),'--scaled-request',a.request]
 elif a.command=='adaptive-search':c=[sys.executable,str(RUNTIME),'--root',str(ROOT),'--adaptive-request',a.request]
 elif a.command=='validate-schema':c=[sys.executable,str(SCHEMA),'--schema',a.schema,'--instance',a.instance]
 else:c=[sys.executable,str(BATCH),'--job',a.job]
 if getattr(a,'out',None):c+=['--out',a.out]
 return run_command(c)
def run_command(c,timeout=PROCESS_TIMEOUT_SECONDS,emit=True):
 try:
  r=subprocess.run(c,check=False,text=True,input='',capture_output=True,timeout=timeout)
  if emit and r.stdout:print(r.stdout,end='')
  if emit and r.stderr:print(r.stderr,end='',file=sys.stderr)
  return {'returncode':r.returncode,'stdout':r.stdout,'stderr':r.stderr,'timed_out':False} if not emit else r.returncode
 except subprocess.TimeoutExpired:
  payload={'cli_id':'supermath_cli','cli_version':'0.5.7','validation_status':'FAIL','failure_code':'ERR_CLI_TIMEOUT','timeout_seconds':timeout}
  if emit:print(json.dumps(payload,sort_keys=True));return 124
  return {'returncode':124,'stdout':json.dumps(payload,sort_keys=True)+'\n','stderr':'','timed_out':True}
if __name__=='__main__':raise SystemExit(main())
