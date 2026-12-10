#!/usr/bin/env python3
"""Independent bounded fresh-extraction CI for STD-SUPERMATH-001 v0.5.0."""
from __future__ import annotations
import argparse,hashlib,importlib.util,json,py_compile,subprocess,sys,tempfile
from pathlib import Path
sys.dont_write_bytecode=True
PACKAGE_ID='STD-SUPERMATH-001';PACKAGE_VERSION='0.5.0';RUNNER_ID='supermath_ci_runner';RUNNER_VERSION='0.5.0';PROCESS_TIMEOUT=30

def h(b:bytes)->str:return hashlib.sha256(b).hexdigest()
def stable(v)->str:return h(json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode())
def check(cid,passed,**e):return {'check_id':cid,'status':'PASS' if passed else 'FAIL',**e}
def load(root:Path,rel:str,name:str):
 p=root/rel;s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);assert s.loader;s.loader.exec_module(m);return m

def run(root:Path):
 checks=[]
 checks.append(check("CI-AUTHORITY-VERSION",f'VERSION: "{PACKAGE_VERSION}"' in (root/f"spec/STD-SUPERMATH-001_v{PACKAGE_VERSION}.txt").read_text().splitlines()))
 standards=['spec/runtime/STD-SUPERMATH-SCALED-001_v0.1.0.txt', 'prg/PRG-SUPERMATH-SCALED-001_v0.1.0.txt', 'spl/SPL-SUPERMATH-SCALED-001_v0.1.0.txt']+['spec/runtime/STD-SUPERMATH-ADAPTIVE-001_v0.1.0.txt','prg/PRG-SUPERMATH-ADAPTIVE-001_v0.1.0.txt','spl/SPL-SUPERMATH-ADAPTIVE-001_v0.1.0.txt','spec/STD-SUPERMATH-001_v0.5.0.txt','spec/authorities/STD-CPOG-001_v0.1.9.txt','spec/authorities/STD-BRA-001_v2.9.1.txt','spec/authorities/STD-DECODE-001_v0.9.1.txt','spec/governance/STD-MATH-GOV-001_v0.1.1.txt','spec/continuity/STD-MATH-SEMANTIC-CONTINUITY-001_v0.1.1.txt','spec/root/STD-PRIME-BOUNDARY-001_v0.1.1.txt','spec/primitives/GENERATOR_FLOW_PRIMITIVE_v0.1.1.txt','spec/governance/AI_BATCH_GOVERNANCE_PROFILE_v0.1.4.txt','spec/language/STD-MATHLANG-001_v0.1.1.txt','spec/runtime/SUPERMATH_CONSTRUCTION_ENGINE_v0.2.2.txt','spec/runtime/SUPERMATH_TOKENIZER_MATH_COMPILER_v0.1.3.txt','spec/runtime/SUPERMATH_TOKENIZER_CORPUS_EVALUATOR_v0.1.3.txt']
 required=standards+['prg/engines/supermath_scaled_search_v0.1.0.py','fixtures/construction/scaled_search_request_v0.1.0.json','prg/engines/cpog_construction/supermath_construction_engine_v0.2.2.py','prg/engines/tokenizer_math/tokenizer_math_compiler_v0.1.3.py','prg/engines/tokenizer_eval/tokenizer_corpus_evaluator_v0.1.3.py','prg/governance/ai_batch_governance_validator_v0.1.2.py','prg/hooks/supermath_ai_hook_contract_v0.1.2.py','prg/batch/supermath_batch_runner_v0.3.6.py','prg/validation/supermath_schema_validator_v0.1.1.py','prg/validation/supermath_negative_verification_v0.3.7.py','prg/supermath_runtime_v0.5.0.py','prg/cli/supermath_cli_v0.5.0.py','prg/ci/supermath_ci_runner_v0.5.0.py','indexes/ARTIFACT_INDEX_v0.5.0.json','indexes/DEPENDENCY_GRAPH_v0.5.0.json','indexes/VERSION_GRAPH_v0.5.0.json','indexes/RUNTIME_ENTRYPOINT_MAP_v0.5.0.json','manifest/MANIFEST.json','manifest/MANIFEST.sha256','manifest/MANIFEST_FILE_HASHES_v0.5.0.sha256']
 missing=[x for x in required if not (root/x).is_file()];checks.append(check('CI-REQUIRED-CURRENT-ARTIFACTS',not missing,missing=missing))
 files=sorted(p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file())
 bad=[]
 for rel in [x for x in files if x.endswith('.json')]:
  try:json.loads((root/rel).read_text())
  except Exception as e:bad.append({'path':rel,'error':type(e).__name__})
 checks.append(check('CI-JSON-PARSE',not bad,count=sum(x.endswith('.json') for x in files),offenders=bad))
 pybad=[]
 with tempfile.TemporaryDirectory() as td:
  for rel in [x for x in files if x.endswith('.py')]:
   try:py_compile.compile(str(root/rel),cfile=str(Path(td)/(h(rel.encode())+'.pyc')),doraise=True)
   except Exception as e:pybad.append({'path':rel,'error':type(e).__name__})
 checks.append(check('CI-PYTHON-COMPILE',not pybad,count=sum(x.endswith('.py') for x in files),offenders=pybad))
 cache=[x for x in files if '__pycache__' in x or x.endswith('.pyc')];checks.append(check('CI-NO-CACHE',not cache,offenders=cache))
 stsf=[]
 for rel in standards:
  try:p=subprocess.run([sys.executable,'tools/stsf_validator/validate.py','validate',rel,'--mode','summary','--target-stsf-version','7.8.23'],cwd=root,text=True,input='',capture_output=True,timeout=PROCESS_TIMEOUT)
  except subprocess.TimeoutExpired:stsf.append({'path':rel,'status':'FAIL','failure_code':'ERR_STSF_TIMEOUT'});continue
  ok=False;classification=None
  try:
   d=json.loads(p.stdout);r=d.get('validation_summary_result',d.get('validation_result',{}));classification=[r.get('validity_classification'),r.get('compliance_classification'),r.get('exact_version_status')];ok=p.returncode==0 and d.get('ok') is True and classification==['VALID','COMPLIANT','EXACT_VERSION']
  except Exception:pass
  stsf.append({'path':rel,'status':'PASS' if ok else 'FAIL','classification':classification})
 checks.append(check('CI-ACTIVE-STSF-VALIDATION',all(x['status']=='PASS' for x in stsf),documents=stsf))
 mods={
  'construction':load(root,'prg/engines/cpog_construction/supermath_construction_engine_v0.2.2.py','ci_cons'),
  'compiler':load(root,'prg/engines/tokenizer_math/tokenizer_math_compiler_v0.1.3.py','ci_comp'),
  'evaluator':load(root,'prg/engines/tokenizer_eval/tokenizer_corpus_evaluator_v0.1.3.py','ci_eval'),
  'governance':load(root,'prg/governance/ai_batch_governance_validator_v0.1.2.py','ci_gov'),
  'hook':load(root,'prg/hooks/supermath_ai_hook_contract_v0.1.2.py','ci_hook'),
  'batch':load(root,'prg/batch/supermath_batch_runner_v0.3.6.py','ci_batch'),
  'schemas':load(root,'prg/validation/supermath_schema_validator_v0.1.1.py','ci_schema'),
  'runtime':load(root,'prg/supermath_runtime_v0.5.0.py','ci_runtime'),
  'negative':load(root,'prg/validation/supermath_negative_verification_v0.3.7.py','ci_negative')}
 results={
  'construction':mods['construction'].self_test(),
  'compiler':mods['compiler'].self_test(root),
  'evaluator':mods['evaluator'].self_test(root),
  'governance':mods['governance'].self_test(),
  'hook':mods['hook'].self_test(root),
  'batch':mods['batch'].self_test(root),
  'schemas':mods['schemas'].self_test(root),
  'runtime':mods['runtime'].core_self_test(root)}
 statuses={k:(v.get('self_test_status') or v.get('core_self_test_status')) for k,v in results.items()};checks.append(check('CI-CURRENT-NATIVE-SELF-TESTS',all(x=='PASS' for x in statuses.values()),statuses=statuses,audit_hashes={k:v.get('audit_hash_sha256') for k,v in results.items()}))
 entry=json.loads((root/'indexes/RUNTIME_ENTRYPOINT_MAP_v0.5.0.json').read_text());entry_bad=[{'name':n,'path':s.get('path')} for n,s in entry['entrypoints'].items() if not (root/s.get('path','')).is_file()];ci_spec=entry['entrypoints'].get('ci',{});ci_identity=ci_spec.get('path')=='prg/ci/supermath_ci_runner_v0.5.0.py' and ci_spec.get('test_mode')=='current_process_identity_only';checks.append(check('CI-ENTRYPOINT-MAP-NO-SELF-REFERENCE',not entry_bad and ci_identity and entry.get('entrypoint_count')==len(entry['entrypoints']),missing=entry_bad))
 ai=json.loads((root/'indexes/ARTIFACT_INDEX_v0.5.0.json').read_text());checks.append(check('CI-ARTIFACT-INDEX',ai.get('artifacts')==files and ai.get('artifact_count')==len(files),expected=len(files),observed=ai.get('artifact_count')))
 man=json.loads((root/'manifest/MANIFEST.json').read_text());exc=set(man.get('hash_exclusions',[]));expected=sorted(x for x in files if x not in exc);listed=[x['path'] for x in man.get('artifacts',[])];mismatch=[x['path'] for x in man.get('artifacts',[]) if not (root/x['path']).is_file() or h((root/x['path']).read_bytes())!=x['sha256']];checks.append(check('CI-MANIFEST-PAYLOAD',man.get('package_version')=='0.5.0' and listed==expected and not mismatch,listed=len(listed),expected=len(expected),mismatches=mismatch))
 parts=(root/'manifest/MANIFEST.sha256').read_text().split();mh=h((root/'manifest/MANIFEST.json').read_bytes());checks.append(check('CI-MANIFEST-OBJECT',len(parts)>=2 and parts[0]==mh and parts[-1]=='MANIFEST.json'))
 fh={line.split(None,1)[1].strip():line.split(None,1)[0] for line in (root/'manifest/MANIFEST_FILE_HASHES_v0.5.0.sha256').read_text().splitlines() if line.strip()};checks.append(check('CI-FILE-HASH-LIST',sorted(fh)==expected and all(fh[x]==h((root/x).read_bytes()) for x in expected),entries=len(fh)))
 dep=json.loads((root/'indexes/DEPENDENCY_GRAPH_v0.5.0.json').read_text());vg=json.loads((root/'indexes/VERSION_GRAPH_v0.5.0.json').read_text());checks.append(check('CI-CURRENT-IDENTITY',dep.get('package_version')=='0.5.0' and dep.get('stsf_version')=='7.8.23' and vg.get('current_version')=='0.5.0' and vg.get('archive_root')=='STD-SUPERMATH-001_v0.5.0' and root.name=='STD-SUPERMATH-001_v0.5.0'))
 summary=json.loads((root/'reports/cti/CTI_REPAIR_SELECTION_SUMMARY_v0.3.7.json').read_text());full=[]
 for row in summary:
  d=json.loads((root/row['result_path']).read_text());valid=bool(d['objects']['CTIValidationResult'][0]['valid']);full.append(d['cti_run']['run_status']=='VALIDATED' and d['solution_summary']['score']>=0.95 and valid and d['execution_authorized'] is False and d['mutation_authorized'] is False)
 checks.append(check('CI-HISTORICAL-CTI-EVIDENCE',len(summary)==5 and all(full),run_count=len(summary),scores=[x['score'] for x in summary]))
 sample_job=json.loads((root/'fixtures/batch/sample_batch_job_v0.1.1.json').read_text());sample_gov=json.loads((root/'fixtures/governance/batch_job_governance_v0.1.0.json').read_text());batch_schema=mods['schemas'].run(root/'schemas/interfaces/SupermathBatchJob.schema.json',root/'fixtures/batch/sample_batch_job_v0.1.1.json');gov_schema=mods['schemas'].run(root/'schemas/batch/BatchJobGovernance.schema.json',root/'fixtures/governance/batch_job_governance_v0.1.0.json');gov_runtime=mods['governance'].validate_batch_job(sample_gov);batch_runtime=mods['batch'].run_job(sample_job,root);checks.append(check('CI-BATCH-CONTRACT',all(x.get('validation_status')=='PASS' for x in [batch_schema,gov_schema,gov_runtime,batch_runtime])))
 raw_problem=json.loads((root/'fixtures/construction/tokenizer_problem_v0.1.0.json').read_text());raw_tok=json.loads((root/'fixtures/tokenizer/tokenizer_math_request_v0.1.0.json').read_text());raw_eval=json.loads((root/'fixtures/tokenizer_eval/tokenizer_corpus_evaluation_request_v0.1.0.json').read_text());actual=[mods['construction'].construct_candidates(raw_problem),mods['compiler'].compile_blueprints(raw_tok,root),mods['evaluator'].evaluate(raw_eval,root)];expected_outputs=[json.loads((root/'examples/construction/tokenizer_candidate_set_v0.3.7.json').read_text()),json.loads((root/'examples/tokenizer/tokenizer_math_blueprint_set_v0.3.7.json').read_text()),json.loads((root/'examples/tokenizer_eval/tokenizer_corpus_evaluation_report_v0.3.7.json').read_text())];checks.append(check('CI-CANONICAL-REPLAY',actual==expected_outputs,actual_hashes=[stable(x) for x in actual],expected_hashes=[stable(x) for x in expected_outputs]))
 neg=mods['negative'].run(root);checks.append(check('CI-NEGATIVE-DIFFERENTIAL',neg.get('validation_status')=='PASS',check_count=neg.get('check_count'),failed=[x['check_id'] for x in neg.get('checks',[]) if x.get('status')!='PASS']))
 adapt=load(root,'prg/engines/supermath_adaptive_search_v0.1.0.py','ci_adapt'); adapt_test=adapt.self_test();checks.append(check('CI-ADAPTIVE-SEARCH',adapt_test.get('self_test_status')=='PASS',native=adapt_test))
 scaled_test=results['runtime']['tests']['scaled_search'];checks.append(check('CI-SCALED-SEARCH',scaled_test.get('self_test_status')=='PASS',native=scaled_test))
 root_lines=(root/'MANIFEST.sha256').read_text().splitlines(); root_hashes={line.split(None,1)[1].strip():line.split(None,1)[0] for line in root_lines}; checks.append(check('CI-ROOT-MANIFEST',sorted(root_hashes)==sorted(x for x in files if x!='MANIFEST.sha256') and all(h((root/x).read_bytes())==digest for x,digest in root_hashes.items())))
 status='PASS' if all(x['status']=='PASS' for x in checks) else 'FAIL';out={'package_id':PACKAGE_ID,'package_version':PACKAGE_VERSION,'runner_id':RUNNER_ID,'runner_version':RUNNER_VERSION,'ci_status':status,'check_count':len(checks),'checks':checks,'claim_boundary':'Fresh-extraction structural, runtime, replay, and defect-regression verification only.'};out['audit_hash_sha256']=stable(out);return out

def main(argv=None):
 p=argparse.ArgumentParser();p.add_argument('--root',default='.');p.add_argument('--out');a=p.parse_args(argv);out=run(Path(a.root).resolve());data=json.dumps(out,indent=2,sort_keys=True)+'\n';print(data,end='')
 if a.out:Path(a.out).parent.mkdir(parents=True,exist_ok=True);Path(a.out).write_text(data)
 return 0 if out['ci_status']=='PASS' else 2
if __name__=='__main__':raise SystemExit(main())
