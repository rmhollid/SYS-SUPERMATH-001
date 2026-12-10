#!/usr/bin/env python3
"""Supermath unified CI validation runner v0.2.0."""
from __future__ import annotations
import argparse, hashlib, importlib.util, json, subprocess, sys
from pathlib import Path
from typing import Any, Dict, List
RUNNER_ID="supermath_ci_runner"; RUNNER_VERSION="0.2.0"; PACKAGE_ID="STD-SUPERMATH-001"; PACKAGE_VERSION="0.2.0"
def stable_hash(obj:Any)->str: return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
def check_exists(root:Path, relpaths:List[str])->Dict[str,Any]:
    res=[]; ok=True
    for rel in relpaths:
        exists=(root/rel).exists(); ok=ok and exists; res.append({'artifact':rel,'exists':exists})
    return {'check_id':'CI-ARTIFACT-EXISTS','status':'PASS' if ok else 'FAIL','results':res}
def run_py(root:Path, rel:str, args:List[str])->Dict[str,Any]:
    p=root/rel
    if not p.exists(): return {'check_id':f'CI-SELFTEST:{rel}','status':'FAIL','error':'missing'}
    proc=subprocess.run([sys.executable,str(p),*args],cwd=str(root),text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30)
    try: payload=json.loads(proc.stdout) if proc.stdout.strip() else {}
    except Exception: payload={'raw_stdout':proc.stdout}
    status='PASS' if proc.returncode==0 and payload.get('self_test_status',payload.get('validation_status')) in ['PASS','valid_with_warnings'] else 'FAIL'
    return {'check_id':f'CI-SELFTEST:{rel}','status':status,'exit_code':proc.returncode,'stdout_json':payload,'stderr':proc.stderr.strip()}
def check_json_schemas(root:Path)->Dict[str,Any]:
    results=[]; ok=True
    for p in sorted((root/'schemas').rglob('*.json')):
        try:
            obj=json.loads(p.read_text(encoding='utf-8')); good='$schema' in obj and 'title' in obj and 'type' in obj
            results.append({'schema':str(p.relative_to(root)),'parseable':True,'minimal_shape':good}); ok=ok and good
        except Exception as e:
            results.append({'schema':str(p.relative_to(root)),'parseable':False,'error':str(e)}); ok=False
    return {'check_id':'CI-JSON-SCHEMA-MINIMAL','status':'PASS' if ok else 'FAIL','schema_count':len(results),'results':results}
def check_issue_register(root:Path)->Dict[str,Any]:
    p=root/'reports/cti/ISSUE_SOLUTION_REGISTER_v0.2.0.json'
    if not p.exists(): return {'check_id':'CI-CTI-ISSUE-REGISTER','status':'FAIL','error':'missing'}
    obj=json.loads(p.read_text(encoding='utf-8')); n=len(obj.get('records',[])); ok=n==125 and obj.get('audit_hash_sha256')
    return {'check_id':'CI-CTI-ISSUE-REGISTER','status':'PASS' if ok else 'FAIL','issue_count':n,'has_audit_hash':bool(obj.get('audit_hash_sha256'))}
def check_stsf_sections(root:Path)->Dict[str,Any]:
    docs=['spec/root/STD-PRIME-BOUNDARY-001_v0.1.0.txt','spec/language/STD-MATHLANG-001_v0.1.0.txt','spec/continuity/STD-MATH-SEMANTIC-CONTINUITY-001_v0.1.0.txt','spec/governance/STD-MATH-GOV-001_v0.1.0_stub.txt']
    results=[]; ok=True
    for rel in docs:
        text=(root/rel).read_text(encoding='utf-8') if (root/rel).exists() else ''
        count=sum(1 for i in range(1,16) if f'# {i}. ' in text or f'## {i}. ' in text)
        good=count>=15 or 'stub' in rel.lower()
        results.append({'doc':rel,'section_markers':count,'accepted':good}); ok=ok and good
    return {'check_id':'CI-STSF-SECTION-CHECK','status':'PASS' if ok else 'FAIL','results':results}
def run(root:Path)->Dict[str,Any]:
    required=['spec/root/STD-PRIME-BOUNDARY-001_v0.1.0.txt','spec/language/STD-MATHLANG-001_v0.1.0.txt','spec/continuity/STD-MATH-SEMANTIC-CONTINUITY-001_v0.1.0.txt','schemas/root/PrimeBoundaryConstructionRecord.schema.json','schemas/language/MathSemanticEnvelope.schema.json','schemas/continuity/SemanticContinuityTrace.schema.json','reports/cti/ISSUE_SOLUTION_REGISTER_v0.2.0.json','indexes/DEPENDENCY_GRAPH_v0.2.0.json','indexes/ARTIFACT_INDEX_v0.2.0.json']
    checks=[check_exists(root,required),check_json_schemas(root),check_issue_register(root),check_stsf_sections(root),run_py(root,'prg/root/prime_boundary_core_v0.1.0.py',['--self-test']),run_py(root,'prg/language/mathlang_qualifier_v0.1.0.py',['--self-test']),run_py(root,'prg/continuity/semantic_continuity_validator_v0.1.0.py',['--self-test']),run_py(root,'prg/governance/math_gov_protected_action_validator_v0.1.0.py',['--self-test']),run_py(root,'prg/governance/ai_batch_governance_validator_v0.1.0.py',['--self-test'])]
    status='PASS' if all(c.get('status')=='PASS' for c in checks) else 'FAIL'
    report={'package_id':PACKAGE_ID,'package_version':PACKAGE_VERSION,'runner_id':RUNNER_ID,'runner_version':RUNNER_VERSION,'ci_status':status,'checks':checks}
    report['audit_hash_sha256']=stable_hash(report); return report
def main(argv:List[str])->int:
    ap=argparse.ArgumentParser(); ap.add_argument('--root',default=str(Path(__file__).resolve().parents[2])); ap.add_argument('--out'); a=ap.parse_args(argv)
    report=run(Path(a.root).resolve())
    if a.out: Path(a.out).parent.mkdir(parents=True,exist_ok=True); Path(a.out).write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    print(json.dumps(report,indent=2,sort_keys=True)); return 0 if report['ci_status']=='PASS' else 2
if __name__=='__main__': raise SystemExit(main(sys.argv[1:]))
