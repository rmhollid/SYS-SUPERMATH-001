#!/usr/bin/env python3
"""Bounded deterministic fresh-extraction CI for STD-SUPERMATH-001 v0.3.6."""
from __future__ import annotations
import argparse,hashlib,json,py_compile,subprocess,sys,tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
PACKAGE_ID='STD-SUPERMATH-001';PACKAGE_VERSION='0.3.6';RUNNER_ID='supermath_ci_runner';RUNNER_VERSION='0.3.6';PROCESS_TIMEOUT=45

def h(b):return hashlib.sha256(b).hexdigest()
def stable(v):return h(json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode())
def check(i,p,**d):return {'check_id':i,'status':'PASS' if p else 'FAIL',**d}
def run_process(root:Path,path:str,args:list[str]):
 try:p=subprocess.run([sys.executable,path,*args],cwd=root,text=True,input='',capture_output=True,timeout=PROCESS_TIMEOUT)
 except subprocess.TimeoutExpired as e:return {'path':path,'exit_code':124,'status':'FAIL','failure_code':'ERR_PROCESS_TIMEOUT','output_hash_sha256':h((e.stdout or b'') if isinstance(e.stdout,bytes) else (e.stdout or '').encode()),'stderr_hash_sha256':h((e.stderr or b'') if isinstance(e.stderr,bytes) else (e.stderr or '').encode())}
 parsed=None
 try:parsed=json.loads(p.stdout)
 except Exception:pass
 status=None
 if isinstance(parsed,dict):status=parsed.get('self_test_status') or parsed.get('core_self_test_status') or parsed.get('validation_status') or parsed.get('status') or parsed.get('ci_status')
 return {'path':path,'exit_code':p.returncode,'status':status,'output_hash_sha256':h(p.stdout.encode()),'stderr_hash_sha256':h(p.stderr.encode())}
def run(root:Path):
 checks=[]
 current_standards=['spec/STD-SUPERMATH-001_v0.3.6.txt','spec/authorities/STD-CPOG-001_v0.1.9.txt','spec/authorities/STD-BRA-001_v2.9.1.txt','spec/authorities/STD-DECODE-001_v0.9.1.txt','spec/governance/STD-MATH-GOV-001_v0.1.1.txt','spec/continuity/STD-MATH-SEMANTIC-CONTINUITY-001_v0.1.1.txt','spec/root/STD-PRIME-BOUNDARY-001_v0.1.1.txt','spec/primitives/GENERATOR_FLOW_PRIMITIVE_v0.1.1.txt','spec/governance/AI_BATCH_GOVERNANCE_PROFILE_v0.1.3.txt','spec/language/STD-MATHLANG-001_v0.1.1.txt','spec/runtime/SUPERMATH_CONSTRUCTION_ENGINE_v0.2.1.txt','spec/runtime/SUPERMATH_TOKENIZER_MATH_COMPILER_v0.1.2.txt','spec/runtime/SUPERMATH_TOKENIZER_CORPUS_EVALUATOR_v0.1.2.txt']
 required=current_standards+['prg/engines/cpog_construction/supermath_construction_engine_v0.2.1.py','prg/engines/tokenizer_math/tokenizer_math_compiler_v0.1.2.py','prg/engines/tokenizer_eval/tokenizer_corpus_evaluator_v0.1.2.py','prg/governance/ai_batch_governance_validator_v0.1.1.py','prg/hooks/supermath_ai_hook_contract_v0.1.1.py','prg/batch/supermath_batch_runner_v0.3.5.py','prg/validation/supermath_schema_validator_v0.1.0.py','prg/supermath_runtime_v0.3.6.py','prg/cli/supermath_cli_v0.3.6.py','prg/ci/supermath_ci_runner_v0.3.6.py','tools/stsf_validator/validate.py','indexes/ARTIFACT_INDEX_v0.3.6.json','indexes/DEPENDENCY_GRAPH_v0.3.6.json','indexes/VERSION_GRAPH_v0.3.6.json','indexes/RUNTIME_ENTRYPOINT_MAP_v0.3.6.json','manifest/MANIFEST.json','manifest/MANIFEST.sha256','manifest/MANIFEST_FILE_HASHES_v0.3.6.sha256']
 missing=sorted(x for x in required if not (root/x).is_file());checks.append(check('CI-REQUIRED-CURRENT-ARTIFACTS',not missing,missing=missing))
 all_files=sorted(p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file())
 json_bad=[]
 for rel in (x for x in all_files if x.endswith('.json')):
  try:json.loads((root/rel).read_text(encoding='utf-8'))
  except Exception as e:json_bad.append({'path':rel,'reason':type(e).__name__})
 checks.append(check('CI-JSON-PARSE',not json_bad,offenders=json_bad,count=sum(x.endswith('.json') for x in all_files)))
 py_bad=[]
 with tempfile.TemporaryDirectory() as td:
  for rel in (x for x in all_files if x.endswith('.py')):
   try:py_compile.compile(str(root/rel),cfile=str(Path(td)/(h(rel.encode())+'.pyc')),doraise=True)
   except Exception as e:py_bad.append({'path':rel,'reason':type(e).__name__})
 checks.append(check('CI-PYTHON-COMPILE',not py_bad,offenders=py_bad,count=sum(x.endswith('.py') for x in all_files)))
 cache=sorted(x for x in all_files if '__pycache__' in x or x.endswith('.pyc'));checks.append(check('CI-NO-CACHE',not cache,offenders=cache))
 def validate_standard(rel):
  try:p=subprocess.run([sys.executable,'tools/stsf_validator/validate.py','validate',rel,'--mode','summary','--target-stsf-version','7.8.23'],cwd=root,text=True,input='',capture_output=True,timeout=PROCESS_TIMEOUT)
  except subprocess.TimeoutExpired:return {'path':rel,'status':'FAIL','failure_code':'ERR_STSF_TIMEOUT'}
  ok=False;classification=None
  try:
   d=json.loads(p.stdout);r=d.get('validation_summary_result',d.get('validation_result',{}));classification={'validity':r.get('validity_classification'),'compliance':r.get('compliance_classification'),'version':r.get('exact_version_status')};ok=p.returncode==0 and d.get('ok') is True and classification=={'validity':'VALID','compliance':'COMPLIANT','version':'EXACT_VERSION'}
  except Exception:pass
  return {'path':rel,'status':'PASS' if ok else 'FAIL','classification':classification,'output_hash_sha256':h(p.stdout.encode()),'stderr_hash_sha256':h(p.stderr.encode())}
 with ThreadPoolExecutor(max_workers=4) as pool:stsf=sorted(pool.map(validate_standard,current_standards),key=lambda x:x['path'])
 checks.append(check('CI-ACTIVE-STSF-VALIDATION',all(x['status']=='PASS' for x in stsf),documents=stsf))
 component_specs=[('construction','prg/engines/cpog_construction/supermath_construction_engine_v0.2.1.py',['--self-test']),('compiler','prg/engines/tokenizer_math/tokenizer_math_compiler_v0.1.2.py',['--root','.','--self-test']),('evaluator','prg/engines/tokenizer_eval/tokenizer_corpus_evaluator_v0.1.2.py',['--root','.','--self-test']),('governance','prg/governance/ai_batch_governance_validator_v0.1.1.py',['--self-test']),('ai_hook','prg/hooks/supermath_ai_hook_contract_v0.1.1.py',['--root','.','--self-test']),('batch','prg/batch/supermath_batch_runner_v0.3.5.py',['--self-test']),('schemas','prg/validation/supermath_schema_validator_v0.1.0.py',['--root','.','--self-test'])]
 with ThreadPoolExecutor(max_workers=4) as pool:results=list(pool.map(lambda s:(s[0],run_process(root,s[1],s[2])),component_specs))
 core=[{'name':n,**r} for n,r in results];checks.append(check('CI-CURRENT-COMPONENT-SELF-TESTS',all(x['exit_code']==0 and x['status']=='PASS' for x in core),results=core))
 entry=json.loads((root/'indexes/RUNTIME_ENTRYPOINT_MAP_v0.3.6.json').read_text())
 def test_entry(item):
  name,spec=item
  if name=='ci':return {'name':name,'path':spec['path'],'status':'PASS','mode':'self_reference'}
  r=run_process(root,spec['path'],spec.get('test',[]));ok=r['exit_code']==0 and r['status'] not in {'FAIL','INVALID'}
  return {'name':name,**r,'status':'PASS' if ok else 'FAIL'}
 with ThreadPoolExecutor(max_workers=4) as pool:er=sorted(pool.map(test_entry,entry['entrypoints'].items()),key=lambda x:x['name'])
 checks.append(check('CI-ALL-ENTRYPOINTS',all(x['status']=='PASS' for x in er),entrypoints=er,entrypoint_count=len(er)))
 ai=json.loads((root/'indexes/ARTIFACT_INDEX_v0.3.6.json').read_text());checks.append(check('CI-ARTIFACT-INDEX',ai.get('artifacts')==all_files and ai.get('artifact_count')==len(all_files),index_count=ai.get('artifact_count'),actual_count=len(all_files)))
 man=json.loads((root/'manifest/MANIFEST.json').read_text());exc=set(man.get('hash_exclusions',[]));expected=sorted(x for x in all_files if x not in exc);listed=[x['path'] for x in man.get('artifacts',[])];bad=[]
 for x in man.get('artifacts',[]):
  if not (root/x['path']).is_file() or h((root/x['path']).read_bytes())!=x['sha256']:bad.append(x['path'])
 checks.append(check('CI-MANIFEST-PAYLOAD',listed==expected and not bad and man.get('package_version')=='0.3.6',expected_count=len(expected),listed_count=len(listed),hash_mismatches=bad))
 parts=(root/'manifest/MANIFEST.sha256').read_text().strip().split();mh=h((root/'manifest/MANIFEST.json').read_bytes());checks.append(check('CI-MANIFEST-OBJECT',len(parts)>=2 and parts[0]==mh and parts[-1]=='MANIFEST.json',expected=mh,observed=parts[0] if parts else None))
 fh={line.split(None,1)[1].strip():line.split(None,1)[0] for line in (root/'manifest/MANIFEST_FILE_HASHES_v0.3.6.sha256').read_text().splitlines() if line.strip()};checks.append(check('CI-FILE-HASH-LIST',sorted(fh)==expected and all(fh[x]==h((root/x).read_bytes()) for x in expected),entry_count=len(fh)))
 dep=json.loads((root/'indexes/DEPENDENCY_GRAPH_v0.3.6.json').read_text());dep_text=json.dumps(dep,sort_keys=True);checks.append(check('CI-CURRENT-DEPENDENCY-GRAPH',dep.get('package_version')=='0.3.6' and dep.get('stsf_version')=='7.8.23' and 'CTI-001' in dep_text and 'STD-DVA-001' in dep_text and 'STD-CTI-002' not in dep_text and '7.8.17' not in dep_text))
 vg=json.loads((root/'indexes/VERSION_GRAPH_v0.3.6.json').read_text());checks.append(check('CI-VERSION-AND-ROOT-IDENTITY',vg.get('current_version')=='0.3.6' and vg.get('archive_root')=='STD-SUPERMATH-001_v0.3.6' and root.name=='STD-SUPERMATH-001_v0.3.6',observed_root=root.name))
 cti=json.loads((root/'reports/cti/v0.3.6/CTI_REPAIR_SELECTION_SUMMARY_v0.3.6.json').read_text());checks.append(check('CI-CTI-REPAIR-THRESHOLD',len(cti)==1 and all(x.get('run_status')=='VALIDATED' and x.get('validation_status') is True and float(x.get('score',0))>=0.95 and x.get('execution_authorized') is False and x.get('mutation_authorized') is False for x in cti),run_count=len(cti),scores=[x.get('score') for x in cti]))
 batch_schema=run_process(root,'prg/validation/supermath_schema_validator_v0.1.0.py',['--root','.','--schema','schemas/interfaces/SupermathBatchJob.schema.json','--instance','fixtures/batch/sample_batch_job_v0.1.1.json']);gov_schema=run_process(root,'prg/validation/supermath_schema_validator_v0.1.0.py',['--root','.','--schema','schemas/batch/BatchJobGovernance.schema.json','--instance','fixtures/governance/batch_job_governance_v0.1.0.json']);gov_runtime=run_process(root,'prg/governance/ai_batch_governance_validator_v0.1.1.py',['--batch-job','fixtures/governance/batch_job_governance_v0.1.0.json']);batch_runtime=run_process(root,'prg/batch/supermath_batch_runner_v0.3.5.py',['--job','fixtures/batch/sample_batch_job_v0.1.1.json']);contract=[batch_schema,gov_schema,gov_runtime,batch_runtime];checks.append(check('CI-BATCH-CONTRACT-ALIGNMENT',all(x['exit_code']==0 and x['status']=='PASS' for x in contract),results=contract))
 replay_specs=[('construction','prg/engines/cpog_construction/supermath_construction_engine_v0.2.1.py',['--problem','fixtures/construction/tokenizer_problem_v0.1.0.json'],'examples/construction/tokenizer_candidate_set_v0.1.0.json'),('tokenizer','prg/engines/tokenizer_math/tokenizer_math_compiler_v0.1.2.py',['--root','.','--request','fixtures/tokenizer/tokenizer_math_request_v0.1.0.json'],'examples/tokenizer/tokenizer_math_blueprint_set_v0.1.0.json'),('evaluation','prg/engines/tokenizer_eval/tokenizer_corpus_evaluator_v0.1.2.py',['--root','.','--request','fixtures/tokenizer_eval/tokenizer_corpus_evaluation_request_v0.1.0.json'],'examples/tokenizer_eval/tokenizer_corpus_evaluation_report_v0.1.0.json')]
 def replay(s):
  name,path,args,ep=s
  try:p=subprocess.run([sys.executable,path,*args],cwd=root,text=True,input='',capture_output=True,timeout=PROCESS_TIMEOUT)
  except subprocess.TimeoutExpired:return {'name':name,'status':'FAIL','failure_code':'ERR_REPLAY_TIMEOUT'}
  expected=(root/ep).read_text();ok=p.returncode==0 and json.loads(p.stdout)==json.loads(expected);return {'name':name,'status':'PASS' if ok else 'FAIL','output_hash_sha256':h(p.stdout.encode()),'expected_hash_sha256':h(expected.encode())}
 with ThreadPoolExecutor(max_workers=3) as pool:rr=list(pool.map(replay,replay_specs))
 checks.append(check('CI-CANONICAL-REPLAY',all(x['status']=='PASS' for x in rr),replays=rr))
 status='PASS' if all(x['status']=='PASS' for x in checks) else 'FAIL';out={'package_id':PACKAGE_ID,'package_version':PACKAGE_VERSION,'runner_id':RUNNER_ID,'runner_version':RUNNER_VERSION,'ci_status':status,'check_count':len(checks),'checks':checks,'claim_boundary':'Fresh-extraction package validation only.'};out['audit_hash_sha256']=stable(out);return out
def main(argv=None):
 p=argparse.ArgumentParser();p.add_argument('--root',default='.');p.add_argument('--out');a=p.parse_args(argv);out=run(Path(a.root).resolve());data=json.dumps(out,indent=2,sort_keys=True)+'\n';print(data,end='');
 if a.out:Path(a.out).write_text(data)
 return 0 if out['ci_status']=='PASS' else 2
if __name__=='__main__':raise SystemExit(main())
