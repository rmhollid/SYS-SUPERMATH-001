#!/usr/bin/env python3
"""Fresh-extraction CI for STD-SUPERMATH-001 v0.3.2."""
from __future__ import annotations
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
PACKAGE_ID='STD-SUPERMATH-001'
PACKAGE_VERSION='0.3.2'
RUNNER_ID='supermath_ci_runner'
RUNNER_VERSION='0.3.2'

def hbytes(b): return hashlib.sha256(b).hexdigest()
def stable(o): return hbytes(json.dumps(o,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode())
def check(name,passed,**detail): return {'check_id':name,'status':'PASS' if passed else 'FAIL',**detail}
def runpy(root,rel,args):
    p=subprocess.run([sys.executable,str(root/rel),*args],cwd=root,text=True,capture_output=True)
    parsed=None
    try: parsed=json.loads(p.stdout)
    except Exception: pass
    return check('CI-RUN:'+rel+' '+' '.join(args),p.returncode==0,exit_code=p.returncode,stdout_json=parsed,stderr=p.stderr)

def run(root):
    checks=[]
    required=[
        'spec/STD-SUPERMATH-001_v0.3.2.txt','spec/runtime/SUPERMATH_CONSTRUCTION_ENGINE_v0.1.0.txt','spec/runtime/SUPERMATH_TOKENIZER_MATH_COMPILER_v0.1.0.txt',
        'prg/engines/cpog_construction/supermath_construction_engine_v0.1.0.py','prg/engines/tokenizer_math/tokenizer_math_compiler_v0.1.0.py',
        'prg/supermath_runtime_v0.3.2.py','prg/cli/supermath_cli_v0.3.0.py','prg/batch/supermath_batch_runner_v0.3.2.py',
        'schemas/tokenizer/TokenizerMathRequest.schema.json','schemas/tokenizer/TokenizerMathBlueprintSet.schema.json',
        'fixtures/tokenizer/tokenizer_math_request_v0.1.0.json','examples/tokenizer/tokenizer_math_blueprint_set_v0.1.0.json',
        'reports/validation/SUPERMATH_TOKENIZER_MATH_COMPILER_SELF_TEST_v0.3.2.json',
        'indexes/ARTIFACT_INDEX_v0.3.2.json','indexes/RUNTIME_ENTRYPOINT_MAP_v0.3.2.json','manifest/MANIFEST.json','manifest/MANIFEST.sha256','manifest/MANIFEST_FILE_HASHES_v0.3.2.sha256',
    ]
    missing=[x for x in required if not (root/x).is_file()]
    checks.append(check('CI-REQUIRED-ARTIFACTS',not missing,missing=missing))
    bad=[]
    for p in (root/'schemas').rglob('*.json'):
        try:
            o=json.loads(p.read_text(encoding='utf-8')); ok=isinstance(o,dict) and o.get('type') in {'object','array'}
        except Exception: ok=False
        if not ok: bad.append(str(p.relative_to(root)))
    checks.append(check('CI-SCHEMAS-PARSE',not bad,offenders=bad))
    specs=[]; badspec=[]
    for p in (root/'spec').rglob('*.txt'):
        t=p.read_text(encoding='utf-8'); n=sum(1 for i in range(1,16) if f'# {i}.' in t); specs.append({'path':str(p.relative_to(root)),'sections':n})
        if n!=15: badspec.append(str(p.relative_to(root)))
    checks.append(check('CI-STSF-15-SECTIONS',not badspec,documents=specs,offenders=badspec))
    cache=[str(p.relative_to(root)) for p in root.rglob('*') if p.name=='__pycache__' or p.suffix=='.pyc']
    checks.append(check('CI-NO-CACHE',not cache,offenders=cache))
    entry=json.loads((root/'indexes/RUNTIME_ENTRYPOINT_MAP_v0.3.2.json').read_text())
    missing_entry=[v for v in entry['entrypoints'].values() if not (root/v).is_file()]
    checks.append(check('CI-ENTRYPOINTS',not missing_entry,missing=missing_entry))
    ai=json.loads((root/'indexes/ARTIFACT_INDEX_v0.3.2.json').read_text())
    actual=sorted(str(p.relative_to(root)) for p in root.rglob('*') if p.is_file())
    checks.append(check('CI-ARTIFACT-INDEX',ai.get('artifacts')==actual and ai.get('artifact_count')==len(actual),index_count=ai.get('artifact_count'),actual_count=len(actual)))
    manifest=json.loads((root/'manifest/MANIFEST.json').read_text())
    exclusions=set(manifest.get('hash_exclusions',[])); expected=sorted(x for x in actual if x not in exclusions); listed=[x['path'] for x in manifest.get('artifacts',[])]; hash_bad=[]
    for rec in manifest.get('artifacts',[]):
        p=root/rec['path']
        if not p.is_file() or hbytes(p.read_bytes())!=rec['sha256']: hash_bad.append(rec['path'])
    checks.append(check('CI-MANIFEST-PAYLOAD',listed==expected and not hash_bad,expected_count=len(expected),listed_count=len(listed),hash_mismatches=hash_bad,exclusions=sorted(exclusions)))
    line=(root/'manifest/MANIFEST.sha256').read_text().strip().split(); mh=hbytes((root/'manifest/MANIFEST.json').read_bytes())
    checks.append(check('CI-MANIFEST-OBJECT',len(line)>=2 and line[0]==mh and line[-1]=='MANIFEST.json',observed=line[0] if line else None,expected=mh))
    fh={ln.split(None,1)[1].strip():ln.split(None,1)[0] for ln in (root/'manifest/MANIFEST_FILE_HASHES_v0.3.2.sha256').read_text().splitlines() if ln.strip()}
    checks.append(check('CI-FILE-HASH-LIST',sorted(fh)==expected and all(fh[p]==hbytes((root/p).read_bytes()) for p in expected),entry_count=len(fh)))
    checks += [
        runpy(root,'prg/engines/cpog_construction/supermath_construction_engine_v0.1.0.py',['--self-test']),
        runpy(root,'prg/engines/tokenizer_math/tokenizer_math_compiler_v0.1.0.py',['--root',str(root),'--self-test']),
        runpy(root,'prg/supermath_runtime_v0.3.2.py',['--root',str(root),'--self-test']),
        runpy(root,'prg/batch/supermath_batch_runner_v0.3.2.py',['--self-test']),
        runpy(root,'prg/cli/supermath_cli_v0.3.0.py',['compile-tokenizer','--request',str(root/'fixtures/tokenizer/tokenizer_math_request_v0.1.0.json')]),
    ]
    p1=subprocess.run([sys.executable,str(root/'prg/engines/cpog_construction/supermath_construction_engine_v0.1.0.py'),'--problem',str(root/'fixtures/construction/tokenizer_problem_v0.1.0.json')],text=True,capture_output=True)
    generated=json.loads(p1.stdout) if p1.returncode==0 else {}; canonical=json.loads((root/'examples/construction/tokenizer_candidate_set_v0.1.0.json').read_text())
    checks.append(check('CI-GENERIC-TOKENIZER-REPLAY',p1.returncode==0 and generated==canonical and generated.get('candidate_count')==5,candidate_count=generated.get('candidate_count')))
    p2=subprocess.run([sys.executable,str(root/'prg/engines/tokenizer_math/tokenizer_math_compiler_v0.1.0.py'),'--root',str(root),'--request',str(root/'fixtures/tokenizer/tokenizer_math_request_v0.1.0.json')],text=True,capture_output=True)
    generated2=json.loads(p2.stdout) if p2.returncode==0 else {}; canonical2=json.loads((root/'examples/tokenizer/tokenizer_math_blueprint_set_v0.1.0.json').read_text())
    object_counts=[len(x.get('mathematical_objects',[])) for x in generated2.get('blueprints',[])]
    checks.append(check('CI-TOKENIZER-BLUEPRINT-REPLAY',p2.returncode==0 and generated2==canonical2 and generated2.get('blueprint_count')==5 and object_counts==[12]*5,blueprint_count=generated2.get('blueprint_count'),object_counts=object_counts))
    status='PASS' if all(c['status']=='PASS' for c in checks) else 'FAIL'
    out={'package_id':PACKAGE_ID,'package_version':PACKAGE_VERSION,'runner_id':RUNNER_ID,'runner_version':RUNNER_VERSION,'ci_status':status,'checks':checks}
    out['audit_hash_sha256']=stable(out)
    return out

def main(argv=None):
    ap=argparse.ArgumentParser(); ap.add_argument('--root',default=str(Path(__file__).resolve().parents[2])); ap.add_argument('--out'); a=ap.parse_args(argv)
    out=run(Path(a.root).resolve()); data=json.dumps(out,indent=2,sort_keys=True,ensure_ascii=False)+'\n'
    if a.out: Path(a.out).write_text(data,encoding='utf-8')
    print(data,end='')
    return 0 if out['ci_status']=='PASS' else 2

if __name__=='__main__':
    raise SystemExit(main())
