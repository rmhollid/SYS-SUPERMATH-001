#!/usr/bin/env python3
"""Supermath unified CI validation runner v0.3.0."""
from __future__ import annotations
import argparse, hashlib, importlib.util, json, os, shutil, subprocess, sys
from pathlib import Path
from typing import Any, Dict, List
sys.dont_write_bytecode = True
RUNNER_ID="supermath_ci_runner"; RUNNER_VERSION="0.3.0"; PACKAGE_ID="STD-SUPERMATH-001"; PACKAGE_VERSION="0.3.0"

def stable_hash(obj:Any)->str:
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
def load_module(path: Path, name: str):
    spec=importlib.util.spec_from_file_location(name,str(path));
    if spec is None or spec.loader is None: raise RuntimeError(f"cannot load module: {path}")
    mod=importlib.util.module_from_spec(spec); sys.modules[name]=mod; spec.loader.exec_module(mod); return mod
def remove_cache_artifacts(root:Path)->None:
    for cache_dir in sorted(root.rglob('__pycache__'), reverse=True): shutil.rmtree(cache_dir, ignore_errors=True)
    for cache_file in root.rglob('*.pyc'):
        try: cache_file.unlink()
        except FileNotFoundError: pass

def check_exists(root:Path, relpaths:List[str])->Dict[str,Any]:
    res=[]; ok=True
    for rel in relpaths:
        exists=(root/rel).exists(); ok=ok and exists; res.append({'artifact':rel,'exists':exists})
    return {'check_id':'CI-ARTIFACT-EXISTS','status':'PASS' if ok else 'FAIL','results':res}

def run_py(root:Path, rel:str, args:List[str], expect_status=True)->Dict[str,Any]:
    p=root/rel
    if not p.exists(): return {'check_id':f'CI-RUN:{rel}','status':'FAIL','error':'missing'}
    env=dict(os.environ); env['PYTHONDONTWRITEBYTECODE']='1'
    proc=subprocess.run([sys.executable,str(p),*args],cwd=str(root),text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30,env=env)
    try: payload=json.loads(proc.stdout) if proc.stdout.strip() else {}
    except Exception: payload={'raw_stdout':proc.stdout}
    if expect_status:
        good_status=payload.get('self_test_status',payload.get('validation_status')) in ['PASS','valid_with_warnings','GUI_UNAVAILABLE']
    else:
        good_status=True
    status='PASS' if proc.returncode==0 and good_status else 'FAIL'
    return {'check_id':f'CI-RUN:{rel} {" ".join(args)}','status':status,'exit_code':proc.returncode,'stdout_json':payload,'stderr':proc.stderr.strip()}

def check_json_schemas(root:Path)->Dict[str,Any]:
    results=[]; ok=True
    for p in sorted((root/'schemas').rglob('*.json')):
        try:
            obj=json.loads(p.read_text(encoding='utf-8')); good='$schema' in obj and 'title' in obj and 'type' in obj
            results.append({'schema':str(p.relative_to(root)),'parseable':True,'minimal_shape':good}); ok=ok and good
        except Exception as e: results.append({'schema':str(p.relative_to(root)),'parseable':False,'error':str(e)}); ok=False
    return {'check_id':'CI-JSON-SCHEMA-MINIMAL','status':'PASS' if ok else 'FAIL','schema_count':len(results),'results':results}

def check_issue_register(root:Path)->Dict[str,Any]:
    p=root/'reports/cti/ISSUE_SOLUTION_REGISTER_v0.3.0.json'
    if not p.exists(): return {'check_id':'CI-CTI-ISSUE-REGISTER','status':'FAIL','error':'missing'}
    obj=json.loads(p.read_text(encoding='utf-8')); n=len(obj.get('records',[])); ok=n>=6 and bool(obj.get('audit_hash_sha256'))
    return {'check_id':'CI-CTI-ISSUE-REGISTER','status':'PASS' if ok else 'FAIL','register':str(p.relative_to(root)),'issue_count':n,'has_audit_hash':bool(obj.get('audit_hash_sha256'))}

def section_count(text:str)->int:
    return sum(1 for i in range(1,16) if f'# {i}. ' in text or f'## {i}. ' in text)
def check_stsf_sections(root:Path)->Dict[str,Any]:
    results=[]; ok=True
    for p in sorted((root/'spec').rglob('*.txt')):
        rel=str(p.relative_to(root))
        if '/archive/' in rel or rel.startswith('archive/'): continue
        text=p.read_text(encoding='utf-8'); count=section_count(text)
        classified=('NON_STSF_PROFILE: true' in text or 'DOCUMENT_CLASS: NON_STSF_PROFILE' in text)
        good=(count>=15 or classified) and 'stub' not in rel.lower()
        results.append({'doc':rel,'section_markers':count,'explicit_non_stsf_classification':classified,'accepted':good})
        ok=ok and good
    return {'check_id':'CI-ACTIVE-SPEC-STSF-ENUMERATION','status':'PASS' if ok else 'FAIL','doc_count':len(results),'results':results}

def check_no_active_stub_paths(root:Path)->Dict[str,Any]:
    offenders=[]
    for ar in ['spec','prg','reports','schemas','validation','fixtures','indexes','manifest']:
        base=root/ar
        if not base.exists(): continue
        for p in base.rglob('*'):
            if p.is_file() and 'stub' in str(p.relative_to(root)).lower(): offenders.append(str(p.relative_to(root)))
    return {'check_id':'CI-NO-ACTIVE-STUB-PATHS','status':'PASS' if not offenders else 'FAIL','offenders':offenders}
def check_no_cache_artifacts(root:Path)->Dict[str,Any]:
    offenders=[str(p.relative_to(root)) for p in root.rglob('*') if '__pycache__' in str(p.relative_to(root)) or str(p).endswith(('.pyc','.pyo'))]
    return {'check_id':'CI-NO-COMPILED-CACHE-ARTIFACTS','status':'PASS' if not offenders else 'FAIL','offenders':offenders}

def check_current_entrypoints(root:Path)->Dict[str,Any]:
    p=root/'indexes/RUNTIME_ENTRYPOINT_MAP_v0.3.0.json'
    if not p.exists(): return {'check_id':'CI-CURRENT-ENTRYPOINT-BINDINGS','status':'FAIL','error':'missing runtime map'}
    obj=json.loads(p.read_text(encoding='utf-8'))
    expected={'runtime_status':'prg/supermath_runtime_v0.3.0.py','batch_dry_run':'prg/batch/supermath_batch_runner_v0.3.0.py','gui_status':'prg/gui/supermath_gui_v0.3.0.py','ci':'prg/ci/supermath_ci_runner_v0.3.0.py','generator_flow_primitive':'prg/primitives/generator_flow_primitive_validator_v0.1.0.py'}
    results=[]; ok=True; entry=obj.get('entrypoints',{})
    for k,v in expected.items():
        got=entry.get(k); good=(got==v and (root/v).exists()); ok=ok and good; results.append({'entrypoint':k,'expected':v,'observed':got,'exists':(root/v).exists(),'accepted':good})
    return {'check_id':'CI-CURRENT-ENTRYPOINT-BINDINGS','status':'PASS' if ok else 'FAIL','results':results}

def check_artifact_manifest_agreement(root:Path)->Dict[str,Any]:
    idx=root/'indexes/ARTIFACT_INDEX_v0.3.0.json'; man=root/'manifest/MANIFEST.json'
    if not idx.exists() or not man.exists(): return {'check_id':'CI-ARTIFACT-MANIFEST-AGREEMENT','status':'FAIL','error':'missing index or manifest'}
    i=json.loads(idx.read_text(encoding='utf-8')); m=json.loads(man.read_text(encoding='utf-8'))
    ia=i.get('artifacts',[]); ma=[x.get('path') for x in m.get('artifacts',[])]
    good=(i.get('artifact_count')==len(ia)==m.get('artifact_count')==len(ma) and sorted(ia)==sorted(ma))
    return {'check_id':'CI-ARTIFACT-MANIFEST-AGREEMENT','status':'PASS' if good else 'FAIL','index_count':i.get('artifact_count'),'index_list_count':len(ia),'manifest_count':m.get('artifact_count'),'manifest_list_count':len(ma),'same_paths':sorted(ia)==sorted(ma)}

def check_manifest_hashes(root:Path)->Dict[str,Any]:
    manifest=root/'manifest/MANIFEST.json'; manifest_hash=root/'manifest/MANIFEST.sha256'; file_hashes=root/'manifest/MANIFEST_FILE_HASHES_v0.3.0.sha256'; ok=True; results=[]
    for p in [manifest, manifest_hash, file_hashes]:
        exists=p.exists(); results.append({'artifact':str(p.relative_to(root)),'exists':exists}); ok=ok and exists
    if manifest.exists() and manifest_hash.exists():
        digest=hashlib.sha256(manifest.read_bytes()).hexdigest(); got=manifest_hash.read_text(encoding='utf-8').strip().split()[0]; good=digest==got
        results.append({'artifact':'manifest/MANIFEST.sha256','expected_manifest_sha256':digest,'observed':got,'hash_match':good}); ok=ok and good
    return {'check_id':'CI-MANIFEST-HASH-SEPARATION','status':'PASS' if ok else 'FAIL','results':results}

def check_authoritative_artifacts(root:Path)->Dict[str,Any]:
    p=root/'manifest/MANIFEST.json'
    if not p.exists(): return {'check_id':'CI-AUTHORITATIVE-CURRENT-ARTIFACTS','status':'FAIL','error':'missing manifest'}
    obj=json.loads(p.read_text(encoding='utf-8')); auth=obj.get('authoritative_current_artifacts',{})
    expected={'main_standard':'spec/STD-SUPERMATH-001_v0.3.0.txt','artifact_index':'indexes/ARTIFACT_INDEX_v0.3.0.json','schema_index':'indexes/SCHEMA_INDEX_v0.3.0.json','validation_index':'indexes/VALIDATION_INDEX_v0.3.0.json','runtime_entrypoint_map':'indexes/RUNTIME_ENTRYPOINT_MAP_v0.3.0.json','ci_report':'reports/ci/SUPERMATH_CI_REPORT_v0.3.0.json'}
    results=[]; ok=True
    for k,v in expected.items():
        got=auth.get(k); good=(got==v and (root/v).exists()); ok=ok and good; results.append({'key':k,'expected':v,'observed':got,'exists':(root/v).exists(),'accepted':good})
    return {'check_id':'CI-AUTHORITATIVE-CURRENT-ARTIFACTS','status':'PASS' if ok else 'FAIL','results':results}

def run_math_gov_behavior_vectors(root:Path)->Dict[str,Any]:
    validator_path=root/'prg/governance/math_gov_protected_action_validator_v0.1.0.py'; fixture_path=root/'fixtures/governance/protected_actions/behavior_vectors_v0.1.0.json'
    if not validator_path.exists() or not fixture_path.exists(): return {'check_id':'CI-MATH-GOV-BEHAVIOR-VECTORS','status':'FAIL','error':'missing validator or fixture'}
    validator=load_module(validator_path,'math_gov_validator_ci_v030'); fixture=json.loads(fixture_path.read_text(encoding='utf-8')); results=[]; ok=True
    for vec in fixture.get('vectors',[]):
        observed=validator.evaluate_protected_mathematical_action(vec.get('request',{})); od=observed.__dict__ if hasattr(observed,'__dict__') else dict(observed); blockers=sorted(od.get('blockers',[])); expected_blockers=sorted(vec.get('expected_blockers',[])); passed=(od.get('decision')==vec.get('expected_decision') and blockers==expected_blockers and od.get('activation_claim_allowed')==vec.get('expected_activation_claim_allowed'))
        ok=ok and passed; results.append({'behavior_vector_id':vec.get('behavior_vector_id'),'passed':passed})
    return {'check_id':'CI-MATH-GOV-BEHAVIOR-VECTORS','status':'PASS' if ok else 'FAIL','passed':sum(1 for r in results if r['passed']),'total':len(results),'results':results}

def check_generator_flow_primitive(root:Path)->Dict[str,Any]:
    required=['spec/primitives/GENERATOR_FLOW_PRIMITIVE_v0.1.0.txt','schemas/primitives/GeneratorFlowPrimitiveRecord.schema.json','examples/primitives/GeneratorFlowPrimitiveRecord_example_v0.1.0.json','validation/primitives/GENERATOR_FLOW_PRIMITIVE_VALIDATION_PROFILE_v0.1.0.txt','prg/primitives/generator_flow_primitive_validator_v0.1.0.py','fixtures/primitives/generator_flow_primitive_behavior_vectors_v0.1.0.json']
    results=[]; ok=True
    for rel in required:
        exists=(root/rel).exists(); results.append({'artifact':rel,'exists':exists}); ok=ok and exists
    schema=json.loads((root/'schemas/primitives/GeneratorFlowPrimitiveRecord.schema.json').read_text(encoding='utf-8'))
    schema_ok=('operator_bound_estimate' in schema.get('required',[]) and schema.get('additionalProperties') is False)
    results.append({'schema_strictness_ok':schema_ok}); ok=ok and schema_ok
    ex=json.loads((root/'examples/primitives/GeneratorFlowPrimitiveRecord_example_v0.1.0.json').read_text(encoding='utf-8'))
    hash_ok=ex.get('audit_hash_sha256') != '0'*64
    results.append({'example_hash_nonplaceholder':hash_ok}); ok=ok and hash_ok
    return {'check_id':'CI-GENERATOR-FLOW-PRIMITIVE','status':'PASS' if ok else 'FAIL','results':results}

def run(root:Path)->Dict[str,Any]:
    remove_cache_artifacts(root)
    required=['spec/STD-SUPERMATH-001_v0.3.0.txt','spec/primitives/GENERATOR_FLOW_PRIMITIVE_v0.1.0.txt','schemas/primitives/GeneratorFlowPrimitiveRecord.schema.json','prg/primitives/generator_flow_primitive_validator_v0.1.0.py','reports/cti/CTI_ISSUE_SOLUTION_SCORING_v0.3.0.json','reports/cti/ISSUE_SOLUTION_REGISTER_v0.3.0.json','indexes/ARTIFACT_INDEX_v0.3.0.json','indexes/RUNTIME_ENTRYPOINT_MAP_v0.3.0.json','manifest/MANIFEST.json','manifest/MANIFEST.sha256','manifest/MANIFEST_FILE_HASHES_v0.3.0.sha256']
    checks=[check_exists(root,required),check_json_schemas(root),check_issue_register(root),check_stsf_sections(root),check_no_active_stub_paths(root),check_no_cache_artifacts(root),check_current_entrypoints(root),check_artifact_manifest_agreement(root),check_manifest_hashes(root),check_authoritative_artifacts(root),run_math_gov_behavior_vectors(root),check_generator_flow_primitive(root),run_py(root,'prg/primitives/generator_flow_primitive_validator_v0.1.0.py',['--self-test']),run_py(root,'prg/root/prime_boundary_core_v0.1.0.py',['--self-test']),run_py(root,'prg/language/mathlang_qualifier_v0.1.0.py',['--self-test']),run_py(root,'prg/continuity/semantic_continuity_validator_v0.1.0.py',['--self-test']),run_py(root,'prg/governance/math_gov_protected_action_validator_v0.1.0.py',['--self-test']),run_py(root,'prg/governance/ai_batch_governance_validator_v0.1.0.py',['--self-test']),run_py(root,'prg/supermath_runtime_v0.3.0.py',['--self-test']),run_py(root,'prg/batch/supermath_batch_runner_v0.3.0.py',['--self-test']),run_py(root,'prg/gui/supermath_gui_v0.3.0.py',['--self-test']),run_py(root,'prg/gui/supermath_gui_v0.3.0.py',[])]
    remove_cache_artifacts(root); cache_post=check_no_cache_artifacts(root); checks.append({'check_id':'CI-POST-RUN-CACHE-CLEANUP','status':cache_post['status'],'offenders':cache_post['offenders']})
    status='PASS' if all(c.get('status')=='PASS' for c in checks) else 'FAIL'
    report={'package_id':PACKAGE_ID,'package_version':PACKAGE_VERSION,'runner_id':RUNNER_ID,'runner_version':RUNNER_VERSION,'ci_status':status,'checks':checks}; report['audit_hash_sha256']=stable_hash(report); return report

def main(argv:List[str])->int:
    ap=argparse.ArgumentParser(); ap.add_argument('positional_root',nargs='?'); ap.add_argument('--root',default=None); ap.add_argument('--out'); a=ap.parse_args(argv); root=Path(a.root or a.positional_root or Path(__file__).resolve().parents[2]).resolve(); report=run(root)
    if a.out: Path(a.out).parent.mkdir(parents=True,exist_ok=True); Path(a.out).write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    print(json.dumps(report,indent=2,sort_keys=True)); return 0 if report['ci_status']=='PASS' else 2
if __name__=='__main__': raise SystemExit(main(sys.argv[1:]))
