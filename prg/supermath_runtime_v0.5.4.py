#!/usr/bin/env python3
"""STD-SUPERMATH-001 operational runtime v0.5.4."""
from __future__ import annotations

# Versioned byte-admission dependency; parsed exactly once before semantic admission.
import importlib.util as _strict_import, sys as _strict_sys
from pathlib import Path as _StrictPath
_strict_sys.dont_write_bytecode=True
_strict_spec=_strict_import.spec_from_file_location('supermath_strict_json_v010',_StrictPath(__file__).resolve().parents[1]/'prg/validation/supermath_strict_json_v0.1.0.py')
_strict_module=_strict_import.module_from_spec(_strict_spec)
_strict_spec.loader.exec_module(_strict_module)
strict_loads=_strict_module.loads
strict_read=_strict_module.read
import argparse,hashlib,importlib.util,json,subprocess,sys
from pathlib import Path
sys.dont_write_bytecode=True
STANDARD_ID='STD-SUPERMATH-001';STANDARD_VERSION='0.5.4';RUNTIME_ID='supermath_runtime';RUNTIME_VERSION='0.5.4';CI_TIMEOUT_SECONDS=90

def stable(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()
def load(p:Path,n:str):
 if not p.is_file():raise FileNotFoundError(str(p))
 s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);assert s.loader;s.loader.exec_module(m);return m
def construction(root):return load(root/'prg/engines/cpog_construction/supermath_construction_engine_v0.2.2.py','construction_v022')
def compiler(root):return load(root/'prg/engines/tokenizer_math/tokenizer_math_compiler_v0.1.3.py','compiler_v013')
def evaluator(root):return load(root/'prg/engines/tokenizer_eval/tokenizer_corpus_evaluator_v0.1.3.py','evaluator_v013')
def schema_validator(root):return load(root/'prg/validation/supermath_schema_validator_v0.1.2.py','schema_validator_v012')
def adaptive(root):return load(root/'prg/engines/supermath_adaptive_search_v0.1.0.py','adaptive_v010')
def scaled(root):return load(root/'prg/engines/supermath_scaled_search_v0.1.1.py','scaled_v011')
def core_self_test(root:Path)->dict:
 tests={'scaled_search':scaled(root).self_test(),'adaptive_search':adaptive(root).self_test(),'construction':construction(root).self_test(),'tokenizer_math':compiler(root).self_test(root),'tokenizer_evaluation':evaluator(root).self_test(root),'schemas':schema_validator(root).self_test(root)}
 status='PASS' if all(x.get('self_test_status')=='PASS' for x in tests.values()) else 'FAIL'
 out={'runtime_id':RUNTIME_ID,'runtime_version':RUNTIME_VERSION,'core_self_test_status':status,'tests':tests};out['audit_hash_sha256']=stable(out);return out
def package_status(root:Path)->dict:
 ci=root/'prg/ci/supermath_ci_runner_v0.5.4.py'
 try:p=subprocess.run([sys.executable,str(ci),'--root','.'],cwd=root,text=True,input='',capture_output=True,timeout=CI_TIMEOUT_SECONDS)
 except subprocess.TimeoutExpired as e:
  out={'standard_id':STANDARD_ID,'standard_version':STANDARD_VERSION,'runtime_id':RUNTIME_ID,'runtime_version':RUNTIME_VERSION,'validation_status':'FAIL','failure_code':'ERR_CI_TIMEOUT','reason':f'CI exceeded {CI_TIMEOUT_SECONDS} seconds'};out['audit_hash_sha256']=stable(out);return out
 try:r=strict_loads(p.stdout)
 except Exception:r={'ci_status':'FAIL','failure':'CI output was not JSON','stderr_sha256':hashlib.sha256(p.stderr.encode()).hexdigest()}
 out={'standard_id':STANDARD_ID,'standard_version':STANDARD_VERSION,'runtime_id':RUNTIME_ID,'runtime_version':RUNTIME_VERSION,'implemented_surfaces':['package_status','record_shape_check','validate_problem','construct_candidates','compile_tokenizer_math','evaluate_tokenizer_corpus','core_self_test','adaptive_search','scaled_search'],'claim_boundary':'Proposal construction and bounded evaluation only; no theorem, semantic truth, production promotion, external execution, CTI authority, mutation authority, or global optimality claim.','ci_status':r.get('ci_status'),'ci_audit_hash_sha256':r.get('audit_hash_sha256'),'ci_check_count':len(r.get('checks',[])),'validation_status':'PASS' if p.returncode==0 and r.get('ci_status')=='PASS' else 'FAIL'};out['audit_hash_sha256']=stable(out);return out
def record_shape_check(record):
 if not isinstance(record,dict):raise ValueError('record must be object')
 missing=[k for k in ('record_id','standard_id','validation_status') if k not in record];out={'runtime_id':RUNTIME_ID,'runtime_version':RUNTIME_VERSION,'record_id':record.get('record_id'),'missing_required_fields':missing,'validation_status':'PASS' if not missing else 'FAIL','claim_boundary':'Shape validation only.'};out['audit_hash_sha256']=stable(out);return out
def main(argv=None):
 p=argparse.ArgumentParser();p.add_argument('--root',default=str(Path(__file__).resolve().parents[1]));p.add_argument('--record');p.add_argument('--problem');p.add_argument('--validate-problem',action='store_true');p.add_argument('--tokenizer-request');p.add_argument('--validate-tokenizer-request',action='store_true');p.add_argument('--evaluation-request');p.add_argument('--validate-evaluation-request',action='store_true');p.add_argument('--adaptive-request');p.add_argument('--scaled-request');p.add_argument('--self-test',action='store_true');p.add_argument('--out');a=p.parse_args(argv);root=Path(a.root).resolve()
 try:
  primary=[a.record,a.problem,a.tokenizer_request,a.evaluation_request,a.adaptive_request,a.scaled_request,a.self_test]
  if sum(bool(x) for x in primary)>1:raise ValueError("primary runtime modes are mutually exclusive")
  if a.validate_problem and not a.problem:raise ValueError("--validate-problem requires --problem")
  if a.validate_tokenizer_request and not a.tokenizer_request:raise ValueError("--validate-tokenizer-request requires --tokenizer-request")
  if a.validate_evaluation_request and not a.evaluation_request:raise ValueError("--validate-evaluation-request requires --evaluation-request")
  if a.self_test:out=core_self_test(root)
  elif a.scaled_request:out=scaled(root).propose(strict_read(Path(a.scaled_request),scaled(root).MAX_BYTES))
  elif a.adaptive_request:out=adaptive(root).propose(strict_read(Path(a.adaptive_request),adaptive(root).MAX_BYTES))
  elif a.evaluation_request:
   raw=strict_read(Path(a.evaluation_request));out=evaluator(root).validate_request(raw,root) if a.validate_evaluation_request else evaluator(root).evaluate(raw,root);out['runtime_audit_hash_sha256']=stable(out)
  elif a.tokenizer_request:
   raw=strict_read(Path(a.tokenizer_request));out=compiler(root).validate_request(raw,root) if a.validate_tokenizer_request else compiler(root).compile_blueprints(raw,root);out['runtime_audit_hash_sha256']=stable(out)
  elif a.problem:
   raw=strict_read(Path(a.problem));out={'runtime_id':RUNTIME_ID,'runtime_version':RUNTIME_VERSION,'problem':construction(root).validate_problem(raw),'validation_status':'PASS'} if a.validate_problem else construction(root).construct_candidates(raw);out['runtime_audit_hash_sha256']=stable(out)
  elif a.record:out=record_shape_check(strict_read(Path(a.record)))
  else:out=package_status(root)
 except Exception as e:out={'runtime_id':RUNTIME_ID,'runtime_version':RUNTIME_VERSION,'validation_status':'FAIL','failure_code':'ERR_RUNTIME','reason':str(e)};out['audit_hash_sha256']=stable(out)
 data=json.dumps(out,indent=2,sort_keys=True,ensure_ascii=False)+'\n';print(data,end='')
 if a.out:Path(a.out).parent.mkdir(parents=True,exist_ok=True);Path(a.out).write_text(data)
 status=out.get('core_self_test_status') or out.get('validation_status') or ('PASS' if out.get('format') in {'supermath-candidate-set/v1','supermath-tokenizer-blueprint-set/v1','supermath-tokenizer-evaluation-report/v1','supermath-tokenizer-evaluation-request/v1'} else 'FAIL');return 0 if status=='PASS' else 2
if __name__=='__main__':raise SystemExit(main())
