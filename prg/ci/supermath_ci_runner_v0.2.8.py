#!/usr/bin/env python3
"""Supermath unified CI validation runner v0.2.8."""
from __future__ import annotations
import argparse, hashlib, importlib.util, json, subprocess, sys
from pathlib import Path
from typing import Any, Dict, List

RUNNER_ID="supermath_ci_runner"
RUNNER_VERSION="0.2.8"
PACKAGE_ID="STD-SUPERMATH-001"
PACKAGE_VERSION="0.2.8"


def stable_hash(obj:Any)->str:
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()

def load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, str(path))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load module: {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod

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
    candidates=sorted((root/'reports/cti').glob('ISSUE_SOLUTION_REGISTER_v*.json'))
    if not candidates: return {'check_id':'CI-CTI-ISSUE-REGISTER','status':'FAIL','error':'missing'}
    p=candidates[-1]
    obj=json.loads(p.read_text(encoding='utf-8'))
    n=len(obj.get('records',[]))
    ok=n>=1 and bool(obj.get('audit_hash_sha256'))
    return {'check_id':'CI-CTI-ISSUE-REGISTER','status':'PASS' if ok else 'FAIL','register':str(p.relative_to(root)),'issue_count':n,'has_audit_hash':bool(obj.get('audit_hash_sha256'))}

def check_stsf_sections(root:Path)->Dict[str,Any]:
    docs=[
        'spec/STD-SUPERMATH-001_v0.2.8.txt',
        'spec/primitives/GENERATOR_FLOW_PRIMITIVE_v0.1.0.txt',
        'spec/root/STD-PRIME-BOUNDARY-001_v0.1.0.txt',
        'spec/language/STD-MATHLANG-001_v0.1.0.txt',
        'spec/continuity/STD-MATH-SEMANTIC-CONTINUITY-001_v0.1.0.txt',
        'spec/governance/STD-MATH-GOV-001_v0.1.0.txt',
    ]
    results=[]; ok=True
    for rel in docs:
        p=root/rel
        text=p.read_text(encoding='utf-8') if p.exists() else ''
        count=sum(1 for i in range(1,16) if f'# {i}. ' in text or f'## {i}. ' in text)
        good=p.exists() and count>=15 and 'stub' not in rel.lower()
        results.append({'doc':rel,'exists':p.exists(),'section_markers':count,'accepted':good})
        ok=ok and good
    return {'check_id':'CI-STSF-SECTION-CHECK','status':'PASS' if ok else 'FAIL','results':results}

def check_no_active_stub_paths(root:Path)->Dict[str,Any]:
    active_roots=['spec','prg','reports','schemas','validation','fixtures','indexes','manifest']
    offenders=[]
    for ar in active_roots:
        for p in (root/ar).rglob('*') if (root/ar).exists() else []:
            if p.is_file() and 'stub' in str(p.relative_to(root)).lower():
                offenders.append(str(p.relative_to(root)))
    ok=not offenders
    return {'check_id':'CI-NO-ACTIVE-STUB-PATHS','status':'PASS' if ok else 'FAIL','offenders':offenders}

def check_manifest_hashes(root:Path)->Dict[str,Any]:
    manifest=root/'manifest/MANIFEST.json'
    manifest_hash=root/'manifest/MANIFEST.sha256'
    file_hashes=root/'manifest/MANIFEST_FILE_HASHES_v0.2.8.sha256'
    results=[]; ok=True
    for p in [manifest, manifest_hash, file_hashes]:
        exists=p.exists(); results.append({'artifact':str(p.relative_to(root)),'exists':exists}); ok=ok and exists
    if manifest.exists() and manifest_hash.exists():
        digest=hashlib.sha256(manifest.read_bytes()).hexdigest()
        got=manifest_hash.read_text(encoding='utf-8').strip().split()[0]
        good=digest==got
        results.append({'artifact':'manifest/MANIFEST.sha256','expected_manifest_sha256':digest,'observed':got,'hash_match':good})
        ok=ok and good
    return {'check_id':'CI-MANIFEST-HASH-SEPARATION','status':'PASS' if ok else 'FAIL','results':results}

def run_math_gov_behavior_vectors(root: Path) -> Dict[str, Any]:
    validator_path = root / 'prg/governance/math_gov_protected_action_validator_v0.1.0.py'
    fixture_path = root / 'fixtures/governance/protected_actions/behavior_vectors_v0.1.0.json'
    if not validator_path.exists() or not fixture_path.exists():
        return {'check_id': 'CI-MATH-GOV-BEHAVIOR-VECTORS', 'status': 'FAIL', 'error': 'missing validator or fixture'}
    validator = load_module(validator_path, 'math_gov_validator_ci_v027')
    fixture = json.loads(fixture_path.read_text(encoding='utf-8'))
    results=[]; ok=True
    for vec in fixture.get('vectors', []):
        observed=validator.evaluate_protected_mathematical_action(vec.get('request', {}))
        observed_dict=observed.__dict__ if hasattr(observed, '__dict__') else dict(observed)
        blockers=sorted(observed_dict.get('blockers', []))
        expected_blockers=sorted(vec.get('expected_blockers', []))
        passed=(observed_dict.get('decision')==vec.get('expected_decision') and blockers==expected_blockers and observed_dict.get('activation_claim_allowed')==vec.get('expected_activation_claim_allowed'))
        ok=ok and passed
        results.append({'behavior_vector_id':vec.get('behavior_vector_id'),'expected_decision':vec.get('expected_decision'),'observed_decision':observed_dict.get('decision'),'expected_blockers':expected_blockers,'observed_blockers':blockers,'passed':passed})
    return {'check_id':'CI-MATH-GOV-BEHAVIOR-VECTORS','status':'PASS' if ok else 'FAIL','passed':sum(1 for r in results if r['passed']),'total':len(results),'results':results}


def check_generator_flow_primitive(root:Path)->Dict[str,Any]:
    required=[
        'spec/primitives/GENERATOR_FLOW_PRIMITIVE_v0.1.0.txt',
        'schemas/primitives/GeneratorFlowPrimitiveRecord.schema.json',
        'examples/primitives/GeneratorFlowPrimitiveRecord_example_v0.1.0.json',
        'validation/primitives/GENERATOR_FLOW_PRIMITIVE_VALIDATION_PROFILE_v0.1.0.txt',
        'reports/cti/CTI_GENERATOR_FLOW_PRIMITIVE_SCORING_v0.2.8.json',
    ]
    results=[]; ok=True
    for rel in required:
        exists=(root/rel).exists(); results.append({'artifact':rel,'exists':exists}); ok=ok and exists
    spec=(root/'spec/primitives/GENERATOR_FLOW_PRIMITIVE_v0.1.0.txt')
    text=spec.read_text(encoding='utf-8') if spec.exists() else ''
    terms=['bounded', 'Approximation Order', 'Semantic Drift', 'Replay Record', 'exact global evolution']
    term_results={t:(t in text) for t in terms}
    ok=ok and all(term_results.values())
    example=root/'examples/primitives/GeneratorFlowPrimitiveRecord_example_v0.1.0.json'
    if example.exists():
        try:
            obj=json.loads(example.read_text(encoding='utf-8'))
            shape_ok=obj.get('primitive_id')=='GENERATOR_FLOW_PRIMITIVE' and bool(obj.get('replay_record_id')) and 'approximation_order' in obj and 'semantic_drift_value' in obj
        except Exception:
            shape_ok=False
        results.append({'artifact':str(example.relative_to(root)),'record_shape_ok':shape_ok})
        ok=ok and shape_ok
    results.append({'required_terms':term_results})
    return {'check_id':'CI-GENERATOR-FLOW-PRIMITIVE','status':'PASS' if ok else 'FAIL','results':results}

def run(root:Path)->Dict[str,Any]:
    required=[
        'spec/STD-SUPERMATH-001_v0.2.8.txt',
        'spec/primitives/GENERATOR_FLOW_PRIMITIVE_v0.1.0.txt',
        'spec/root/STD-PRIME-BOUNDARY-001_v0.1.0.txt',
        'spec/language/STD-MATHLANG-001_v0.1.0.txt',
        'spec/continuity/STD-MATH-SEMANTIC-CONTINUITY-001_v0.1.0.txt',
        'spec/governance/STD-MATH-GOV-001_v0.1.0.txt',
        'schemas/primitives/GeneratorFlowPrimitiveRecord.schema.json',
        'schemas/root/PrimeBoundaryConstructionRecord.schema.json',
        'schemas/language/MathSemanticEnvelope.schema.json',
        'schemas/continuity/SemanticContinuityTrace.schema.json',
        'schemas/governance/ProtectedMathematicalAction.schema.json',
        'reports/cti/CTI_ISSUE_SOLUTION_SCORING_v0.2.7.json',
        'reports/cti/ISSUE_SOLUTION_REGISTER_v0.2.8.json',
        'reports/cti/CTI_GENERATOR_FLOW_PRIMITIVE_SCORING_v0.2.8.json',
        'indexes/DEPENDENCY_GRAPH_v0.2.0.json',
        'indexes/ARTIFACT_INDEX_v0.2.8.json',
        'manifest/MANIFEST.json',
        'manifest/MANIFEST.sha256',
        'manifest/MANIFEST_FILE_HASHES_v0.2.8.sha256',
    ]
    checks=[
        check_exists(root,required),
        check_json_schemas(root),
        check_issue_register(root),
        check_stsf_sections(root),
        check_no_active_stub_paths(root),
        check_manifest_hashes(root),
        run_math_gov_behavior_vectors(root),
        check_generator_flow_primitive(root),
        run_py(root,'prg/root/prime_boundary_core_v0.1.0.py',['--self-test']),
        run_py(root,'prg/language/mathlang_qualifier_v0.1.0.py',['--self-test']),
        run_py(root,'prg/continuity/semantic_continuity_validator_v0.1.0.py',['--self-test']),
        run_py(root,'prg/governance/math_gov_protected_action_validator_v0.1.0.py',['--self-test']),
        run_py(root,'prg/governance/ai_batch_governance_validator_v0.1.0.py',['--self-test']),
        run_py(root,'prg/supermath_runtime_v0.2.8.py',['--self-test']),
        run_py(root,'prg/batch/supermath_batch_runner_v0.2.8.py',['--self-test']),
        run_py(root,'prg/gui/supermath_gui_v0.2.8.py',['--self-test']),
    ]
    status='PASS' if all(c.get('status')=='PASS' for c in checks) else 'FAIL'
    report={'package_id':PACKAGE_ID,'package_version':PACKAGE_VERSION,'runner_id':RUNNER_ID,'runner_version':RUNNER_VERSION,'ci_status':status,'checks':checks}
    report['audit_hash_sha256']=stable_hash(report)
    return report

def main(argv:List[str])->int:
    ap=argparse.ArgumentParser(); ap.add_argument('--root',default=str(Path(__file__).resolve().parents[2])); ap.add_argument('--out'); a=ap.parse_args(argv)
    report=run(Path(a.root).resolve())
    if a.out:
        Path(a.out).parent.mkdir(parents=True,exist_ok=True); Path(a.out).write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    print(json.dumps(report,indent=2,sort_keys=True)); return 0 if report['ci_status']=='PASS' else 2
if __name__=='__main__': raise SystemExit(main(sys.argv[1:]))
