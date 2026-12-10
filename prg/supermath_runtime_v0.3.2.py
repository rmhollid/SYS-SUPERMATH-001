#!/usr/bin/env python3
"""STD-SUPERMATH-001 operational runtime v0.3.2."""
from __future__ import annotations
import argparse
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True

STANDARD_ID="STD-SUPERMATH-001"
STANDARD_VERSION="0.3.2"
RUNTIME_ID="supermath_runtime"
RUNTIME_VERSION="0.3.2"

def stable_hash(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()

def load_module(path: Path, name: str):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module

def load_construction(root: Path):
    return load_module(root/'prg/engines/cpog_construction/supermath_construction_engine_v0.1.0.py','supermath_construction_engine')

def load_tokenizer(root: Path):
    return load_module(root/'prg/engines/tokenizer_math/tokenizer_math_compiler_v0.1.0.py','supermath_tokenizer_math_compiler')

def package_status(root: Path):
    required=[
        'spec/STD-SUPERMATH-001_v0.3.2.txt',
        'spec/runtime/SUPERMATH_CONSTRUCTION_ENGINE_v0.1.0.txt',
        'spec/runtime/SUPERMATH_TOKENIZER_MATH_COMPILER_v0.1.0.txt',
        'prg/engines/cpog_construction/supermath_construction_engine_v0.1.0.py',
        'prg/engines/tokenizer_math/tokenizer_math_compiler_v0.1.0.py',
        'schemas/construction/MathematicalProblemRecord.schema.json',
        'schemas/construction/MathematicalCandidateSet.schema.json',
        'schemas/tokenizer/TokenizerMathRequest.schema.json',
        'schemas/tokenizer/TokenizerMathBlueprintSet.schema.json',
        'prg/ci/supermath_ci_runner_v0.3.2.py',
        'manifest/MANIFEST.json','manifest/MANIFEST.sha256','manifest/MANIFEST_FILE_HASHES_v0.3.2.sha256',
    ]
    missing=[r for r in required if not (root/r).is_file()]
    out={
        'standard_id':STANDARD_ID,'standard_version':STANDARD_VERSION,
        'runtime_id':RUNTIME_ID,'runtime_version':RUNTIME_VERSION,
        'implemented_surfaces':['package_status','record_shape_check','validate_problem','construct_candidates','compile_tokenizer_math','construction_self_test','tokenizer_math_self_test'],
        'claim_boundary':'The runtime generates deterministic mathematical proposals and tokenizer blueprints; it does not measure a corpus, train a tokenizer, or certify optimality.',
        'required_artifact_count':len(required),'missing_required_artifacts':missing,
        'validation_status':'PASS' if not missing else 'FAIL',
    }
    out['audit_hash_sha256']=stable_hash(out)
    return out

def record_shape_check(record):
    missing=[k for k in ['record_id','standard_id','validation_status'] if k not in record]
    out={'runtime_id':RUNTIME_ID,'runtime_version':RUNTIME_VERSION,'record_id':record.get('record_id'),'missing_required_fields':missing,'validation_status':'PASS' if not missing else 'FAIL','claim_boundary':'Shape validation only; semantic or theorem validity is not certified.'}
    out['audit_hash_sha256']=stable_hash(out)
    return out

def main(argv=None):
    ap=argparse.ArgumentParser()
    ap.add_argument('--root',default=str(Path(__file__).resolve().parents[1]))
    ap.add_argument('--record')
    ap.add_argument('--problem')
    ap.add_argument('--validate-problem',action='store_true')
    ap.add_argument('--tokenizer-request')
    ap.add_argument('--validate-tokenizer-request',action='store_true')
    ap.add_argument('--self-test',action='store_true')
    ap.add_argument('--out')
    a=ap.parse_args(argv)
    root=Path(a.root).resolve()
    try:
        if a.tokenizer_request:
            raw=json.loads(Path(a.tokenizer_request).read_text(encoding='utf-8'))
            tok=load_tokenizer(root)
            out=tok.validate_request(raw,root) if a.validate_tokenizer_request else tok.compile_blueprints(raw,root)
            out['runtime_audit_hash_sha256']=stable_hash(out)
        elif a.problem:
            raw=json.loads(Path(a.problem).read_text(encoding='utf-8'))
            eng=load_construction(root)
            out=({'runtime_id':RUNTIME_ID,'runtime_version':RUNTIME_VERSION,'problem':eng.validate_problem(raw),'validation_status':'PASS'} if a.validate_problem else eng.construct_candidates(raw))
            out['runtime_audit_hash_sha256']=stable_hash(out)
        elif a.record:
            out=record_shape_check(json.loads(Path(a.record).read_text(encoding='utf-8')))
        else:
            out=package_status(root)
            if a.self_test:
                construction=load_construction(root).self_test()
                tokenizer=load_tokenizer(root).self_test(root)
                out['construction_engine_self_test']=construction
                out['tokenizer_math_self_test']=tokenizer
                out['self_test_status']='PASS' if out['validation_status']=='PASS' and construction['self_test_status']=='PASS' and tokenizer['self_test_status']=='PASS' else 'FAIL'
                out['audit_hash_sha256']=stable_hash({k:v for k,v in out.items() if k!='audit_hash_sha256'})
    except Exception as exc:
        out={'runtime_id':RUNTIME_ID,'runtime_version':RUNTIME_VERSION,'validation_status':'FAIL','failure_code':'ERR_RUNTIME','reason':str(exc)}
        out['audit_hash_sha256']=stable_hash(out)
    data=json.dumps(out,indent=2,sort_keys=True,ensure_ascii=False)+'\n'
    if a.out:
        Path(a.out).write_text(data,encoding='utf-8')
    print(data,end='')
    status=out.get('self_test_status') or out.get('validation_status') or ('PASS' if out.get('format') in {'supermath-candidate-set/v1','supermath-tokenizer-blueprint-set/v1'} else 'FAIL')
    return 0 if status=='PASS' else 2

if __name__=='__main__':
    raise SystemExit(main())
