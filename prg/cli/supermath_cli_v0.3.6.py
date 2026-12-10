#!/usr/bin/env python3
"""Supermath CLI v0.3.6."""
from __future__ import annotations
import argparse,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];RUNTIME=ROOT/'prg/supermath_runtime_v0.3.6.py';BATCH=ROOT/'prg/batch/supermath_batch_runner_v0.3.5.py';CI=ROOT/'prg/ci/supermath_ci_runner_v0.3.6.py';SCHEMA=ROOT/'prg/validation/supermath_schema_validator_v0.1.0.py';HOOK=ROOT/'prg/hooks/supermath_ai_hook_contract_v0.1.1.py'
def main(argv=None):
 p=argparse.ArgumentParser();s=p.add_subparsers(dest='command',required=True)
 for x in ('status','self-test','ci','hook-self-test'):s.add_parser(x)
 for x in ('construct','validate-problem'):
  q=s.add_parser(x);q.add_argument('--problem',required=True);q.add_argument('--out')
 for x in ('compile-tokenizer','validate-tokenizer','evaluate-tokenizer','validate-evaluation'):
  q=s.add_parser(x);q.add_argument('--request',required=True);q.add_argument('--out')
 q=s.add_parser('validate-schema');q.add_argument('--schema',required=True);q.add_argument('--instance',required=True);q.add_argument('--out')
 q=s.add_parser('batch');q.add_argument('--job',required=True);q.add_argument('--out')
 a=p.parse_args(argv)
 if a.command=='status':c=[sys.executable,str(RUNTIME),'--root',str(ROOT)]
 elif a.command=='self-test':c=[sys.executable,str(RUNTIME),'--root',str(ROOT),'--self-test']
 elif a.command=='ci':c=[sys.executable,str(CI),'--root',str(ROOT)]
 elif a.command=='hook-self-test':c=[sys.executable,str(HOOK),'--root',str(ROOT),'--self-test']
 elif a.command in ('construct','validate-problem'):c=[sys.executable,str(RUNTIME),'--root',str(ROOT),'--problem',a.problem]+(['--validate-problem'] if a.command=='validate-problem' else [])
 elif a.command in ('compile-tokenizer','validate-tokenizer'):c=[sys.executable,str(RUNTIME),'--root',str(ROOT),'--tokenizer-request',a.request]+(['--validate-tokenizer-request'] if a.command=='validate-tokenizer' else [])
 elif a.command in ('evaluate-tokenizer','validate-evaluation'):c=[sys.executable,str(RUNTIME),'--root',str(ROOT),'--evaluation-request',a.request]+(['--validate-evaluation-request'] if a.command=='validate-evaluation' else [])
 elif a.command=='validate-schema':c=[sys.executable,str(SCHEMA),'--schema',a.schema,'--instance',a.instance]
 else:c=[sys.executable,str(BATCH),'--job',a.job]
 if getattr(a,'out',None):c+=['--out',a.out]
 try:return subprocess.run(c,check=False,text=True,input='').returncode
 except subprocess.TimeoutExpired:return 124
if __name__=='__main__':raise SystemExit(main())
