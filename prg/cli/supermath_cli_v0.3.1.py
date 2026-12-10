#!/usr/bin/env python3
"""Supermath CLI v0.3.1."""
from __future__ import annotations
import argparse
import subprocess
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
RUNTIME=ROOT/'prg/supermath_runtime_v0.3.3.py'
BATCH=ROOT/'prg/batch/supermath_batch_runner_v0.3.3.py'

def main(argv=None):
    parser=argparse.ArgumentParser(); sub=parser.add_subparsers(dest='command',required=True)
    sub.add_parser('status'); sub.add_parser('self-test')
    construct=sub.add_parser('construct'); construct.add_argument('--problem',required=True); construct.add_argument('--out')
    validate=sub.add_parser('validate-problem'); validate.add_argument('--problem',required=True); validate.add_argument('--out')
    compile_tok=sub.add_parser('compile-tokenizer'); compile_tok.add_argument('--request',required=True); compile_tok.add_argument('--out')
    validate_tok=sub.add_parser('validate-tokenizer'); validate_tok.add_argument('--request',required=True); validate_tok.add_argument('--out')
    evaluate=sub.add_parser('evaluate-tokenizer'); evaluate.add_argument('--request',required=True); evaluate.add_argument('--out')
    validate_eval=sub.add_parser('validate-evaluation'); validate_eval.add_argument('--request',required=True); validate_eval.add_argument('--out')
    batch=sub.add_parser('batch'); batch.add_argument('--job',required=True); batch.add_argument('--out')
    args=parser.parse_args(argv)
    if args.command=='status': command=[sys.executable,str(RUNTIME),'--root',str(ROOT)]
    elif args.command=='self-test': command=[sys.executable,str(RUNTIME),'--root',str(ROOT),'--self-test']
    elif args.command in {'construct','validate-problem'}:
        command=[sys.executable,str(RUNTIME),'--root',str(ROOT),'--problem',args.problem]
        if args.command=='validate-problem': command.append('--validate-problem')
        if args.out: command += ['--out',args.out]
    elif args.command in {'compile-tokenizer','validate-tokenizer'}:
        command=[sys.executable,str(RUNTIME),'--root',str(ROOT),'--tokenizer-request',args.request]
        if args.command=='validate-tokenizer': command.append('--validate-tokenizer-request')
        if args.out: command += ['--out',args.out]
    elif args.command in {'evaluate-tokenizer','validate-evaluation'}:
        command=[sys.executable,str(RUNTIME),'--root',str(ROOT),'--evaluation-request',args.request]
        if args.command=='validate-evaluation': command.append('--validate-evaluation-request')
        if args.out: command += ['--out',args.out]
    else:
        command=[sys.executable,str(BATCH),'--job',args.job]
        if args.out: command += ['--out',args.out]
    return subprocess.run(command,check=False).returncode

if __name__=='__main__':
    raise SystemExit(main())
