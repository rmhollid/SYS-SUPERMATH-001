#!/usr/bin/env python3
"""Supermath CLI v0.3.0."""
from __future__ import annotations
import argparse
import subprocess
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
RUNTIME=ROOT/'prg/supermath_runtime_v0.3.2.py'
BATCH=ROOT/'prg/batch/supermath_batch_runner_v0.3.2.py'

def main(argv=None):
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest='command',required=True)
    sub.add_parser('status')
    sub.add_parser('self-test')
    c=sub.add_parser('construct'); c.add_argument('--problem',required=True); c.add_argument('--out')
    v=sub.add_parser('validate-problem'); v.add_argument('--problem',required=True); v.add_argument('--out')
    t=sub.add_parser('compile-tokenizer'); t.add_argument('--request',required=True); t.add_argument('--out')
    tv=sub.add_parser('validate-tokenizer'); tv.add_argument('--request',required=True); tv.add_argument('--out')
    b=sub.add_parser('batch'); b.add_argument('--job',required=True); b.add_argument('--out')
    a=p.parse_args(argv)
    if a.command=='status':
        cmd=[sys.executable,str(RUNTIME),'--root',str(ROOT)]
    elif a.command=='self-test':
        cmd=[sys.executable,str(RUNTIME),'--root',str(ROOT),'--self-test']
    elif a.command in {'construct','validate-problem'}:
        cmd=[sys.executable,str(RUNTIME),'--root',str(ROOT),'--problem',a.problem]
        if a.command=='validate-problem': cmd.append('--validate-problem')
        if a.out: cmd += ['--out',a.out]
    elif a.command in {'compile-tokenizer','validate-tokenizer'}:
        cmd=[sys.executable,str(RUNTIME),'--root',str(ROOT),'--tokenizer-request',a.request]
        if a.command=='validate-tokenizer': cmd.append('--validate-tokenizer-request')
        if a.out: cmd += ['--out',a.out]
    else:
        cmd=[sys.executable,str(BATCH),'--job',a.job]
        if a.out: cmd += ['--out',a.out]
    return subprocess.run(cmd,check=False).returncode

if __name__=='__main__':
    raise SystemExit(main())
