#!/usr/bin/env python3
"""STD-SUPERMATH-001 operational runtime v0.3.1."""
from __future__ import annotations
import argparse, hashlib, importlib.util, json
from pathlib import Path

STANDARD_ID="STD-SUPERMATH-001"; STANDARD_VERSION="0.3.1"; RUNTIME_ID="supermath_runtime"; RUNTIME_VERSION="0.3.1"
def stable_hash(obj): return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()
def load_engine(root:Path):
    p=root/'prg/engines/cpog_construction/supermath_construction_engine_v0.1.0.py'
    spec=importlib.util.spec_from_file_location('supermath_construction_engine',p); mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); return mod
def package_status(root:Path):
    required=['spec/STD-SUPERMATH-001_v0.3.1.txt','spec/runtime/SUPERMATH_CONSTRUCTION_ENGINE_v0.1.0.txt','prg/engines/cpog_construction/supermath_construction_engine_v0.1.0.py','schemas/construction/MathematicalProblemRecord.schema.json','schemas/construction/MathematicalCandidateSet.schema.json','prg/ci/supermath_ci_runner_v0.3.1.py','manifest/MANIFEST.json','manifest/MANIFEST.sha256','manifest/MANIFEST_FILE_HASHES_v0.3.1.sha256']
    missing=[r for r in required if not (root/r).exists()]
    out={'standard_id':STANDARD_ID,'standard_version':STANDARD_VERSION,'runtime_id':RUNTIME_ID,'runtime_version':RUNTIME_VERSION,'implemented_surfaces':['package_status','record_shape_check','validate_problem','construct_candidates','construction_self_test'],'claim_boundary':'The runtime generates deterministic symbolic proposals and does not certify theorem truth or domain fitness.','required_artifact_count':len(required),'missing_required_artifacts':missing,'validation_status':'PASS' if not missing else 'FAIL'}; out['audit_hash_sha256']=stable_hash(out); return out
def record_shape_check(record):
    missing=[k for k in ['record_id','standard_id','validation_status'] if k not in record]
    out={'runtime_id':RUNTIME_ID,'runtime_version':RUNTIME_VERSION,'record_id':record.get('record_id'),'missing_required_fields':missing,'validation_status':'PASS' if not missing else 'FAIL','claim_boundary':'Shape validation only; semantic or theorem validity is not certified.'}; out['audit_hash_sha256']=stable_hash(out); return out
def main(argv=None):
    ap=argparse.ArgumentParser(); ap.add_argument('--root',default=str(Path(__file__).resolve().parents[1])); ap.add_argument('--record'); ap.add_argument('--problem'); ap.add_argument('--validate-problem',action='store_true'); ap.add_argument('--self-test',action='store_true'); ap.add_argument('--out'); a=ap.parse_args(argv); root=Path(a.root).resolve()
    try:
        if a.problem:
            raw=json.loads(Path(a.problem).read_text(encoding='utf-8')); eng=load_engine(root); out=({'runtime_id':RUNTIME_ID,'runtime_version':RUNTIME_VERSION,'problem':eng.validate_problem(raw),'validation_status':'PASS'} if a.validate_problem else eng.construct_candidates(raw)); out['runtime_audit_hash_sha256']=stable_hash(out)
        elif a.record: out=record_shape_check(json.loads(Path(a.record).read_text(encoding='utf-8')))
        else:
            out=package_status(root)
            if a.self_test:
                eng=load_engine(root); e=eng.self_test(); out['construction_engine_self_test']=e; out['self_test_status']='PASS' if out['validation_status']=='PASS' and e['self_test_status']=='PASS' else 'FAIL'; out['audit_hash_sha256']=stable_hash({k:v for k,v in out.items() if k!='audit_hash_sha256'})
    except Exception as exc:
        out={'runtime_id':RUNTIME_ID,'runtime_version':RUNTIME_VERSION,'validation_status':'FAIL','failure_code':'ERR_RUNTIME','reason':str(exc)}; out['audit_hash_sha256']=stable_hash(out)
    data=json.dumps(out,indent=2,sort_keys=True,ensure_ascii=False)+'\n';
    if a.out: Path(a.out).write_text(data,encoding='utf-8')
    print(data,end=''); status=out.get('self_test_status') or out.get('validation_status') or 'PASS'; return 0 if status=='PASS' or out.get('format')=='supermath-candidate-set/v1' else 2
if __name__=='__main__': raise SystemExit(main())
