#!/usr/bin/env python3
"""Independent negative and differential verification for Supermath v0.3.7."""
from __future__ import annotations
import importlib.util,json,subprocess,sys,tempfile,time
from pathlib import Path
sys.dont_write_bytecode=True
VERSION='0.3.7'

def load(path:Path,name:str):
 s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);assert s.loader;s.loader.exec_module(m);return m

def run(root:Path)->dict:
 checks=[]
 def add(cid,passed,**e):checks.append({'check_id':cid,'status':'PASS' if passed else 'FAIL',**e})
 schema=load(root/'prg/validation/supermath_schema_validator_v0.1.1.py','sv011')
 gov=load(root/'prg/governance/ai_batch_governance_validator_v0.1.2.py','gov012')
 hook=load(root/'prg/hooks/supermath_ai_hook_contract_v0.1.2.py','hook012')
 cons=load(root/'prg/engines/cpog_construction/supermath_construction_engine_v0.2.2.py','cons022')
 ev=load(root/'prg/engines/tokenizer_eval/tokenizer_corpus_evaluator_v0.1.3.py','ev013')
 cli=load(root/'prg/cli/supermath_cli_v0.3.7.py','cli037')
 # Object cardinality and oneOf
 with tempfile.TemporaryDirectory() as td:
  td=Path(td);sp=td/'s.json';ip=td/'i.json'
  sp.write_text(json.dumps({'type':'object','minProperties':1,'maxProperties':1,'oneOf':[{'required':['a']},{'required':['b']}]}))
  ip.write_text('{}');a=schema.run(sp,ip);ip.write_text('{"a":1,"b":2}');b=schema.run(sp,ip);ip.write_text('{"a":1}');c=schema.run(sp,ip)
 add('NEG-SCHEMA-CARDINALITY-ONEOF',a['validation_status']=='FAIL' and b['validation_status']=='FAIL' and c['validation_status']=='PASS')
 # AI cross-surface
 ai={'request_id':'NEG-AI-1','caller_id':'tester','authority_scope':'PROPOSAL_ONLY','task_envelope':{'scope':'test'},'action_type':'AI_PROPOSE_ACTION','target_scope':'local','risk_class':'R0_OBSERVATIONAL','replay_reference':'NEG-REP-1','audit_required':True,'validation_required':True,'external_tool_request':False,'self_certification':False,'verifier_evidence_refs':[]}
 with tempfile.TemporaryDirectory() as td:
  td=Path(td);ip=td/'ai.json';ip.write_text(json.dumps(ai));sr=schema.run(root/'schemas/hooks/AIHookRequest.schema.json',ip)
 add('NEG-AI-CROSS-SURFACE-PASS',sr['validation_status']=='PASS' and gov.validate_ai_hook(ai)['validation_status']=='PASS' and hook.handle(ai,root)['validation_status']=='PASS')
 oversized={**ai,'task_envelope':{f'k{i}':i for i in range(65)}}
 with tempfile.TemporaryDirectory() as td:
  td=Path(td);ip=td/'ai.json';ip.write_text(json.dumps(oversized));sr=schema.run(root/'schemas/hooks/AIHookRequest.schema.json',ip)
 add('NEG-AI-CROSS-SURFACE-REJECT',sr['validation_status']=='FAIL' and gov.validate_ai_hook(oversized)['validation_status']=='FAIL' and hook.handle(oversized,root)['validation_status']=='FAIL')
 # Normalized record preserves numeric schema
 raw=json.loads((root/'fixtures/construction/tokenizer_problem_v0.1.0.json').read_text());norm=cons.validate_problem(raw)
 with tempfile.TemporaryDirectory() as td:
  td=Path(td);ip=td/'problem.json';ip.write_text(json.dumps(norm));sr=schema.run(root/'schemas/construction/MathematicalProblemRecord.schema.json',ip)
 numeric=all(isinstance(m['weight'],(int,float)) and not isinstance(m['weight'],bool) for m in norm['measures']) and all(isinstance(c['penalty_weight'],(int,float)) and not isinstance(c['penalty_weight'],bool) for c in norm['constraints'])
 add('NEG-NORMALIZED-NUMERIC-SCHEMA',numeric and sr['validation_status']=='PASS',errors=sr['errors'])
 # All profiles apply feasibility gate
 req=ev.validate_request(json.loads((root/'fixtures/tokenizer_eval/tokenizer_corpus_evaluation_request_v0.1.0.json').read_text()),root);problem=req['tokenizer_request']['problem']
 false_record={'feasible':False,'anchor_sha256':'0'*64,'byte_length':2,'bytes_hex':'6162','measurements':{m:1.0 for m in ev.SUPPORTED_MEASURES},'training_cost_proxy':0.0}
 all_blocked=all(ev.promoted_vocabulary([false_record],{'profile':p},problem,req)==[] for p in ev.CANONICAL_PROFILES)
 add('NEG-GLOBAL-FEASIBILITY-GATE',all_blocked)
 # Boundary identities cannot collide with literal bytes
 add('NEG-TYPED-BOUNDARY-IDENTITY',ev.context_identity(b'', 'BOF')!=ev.context_identity(b'<BOF>') and ev.context_identity(b'', 'EOF')!=ev.context_identity(b'<EOF>'))
 # Conflicting modes rejected on seven public components
 valid_ai=Path(tempfile.gettempdir())/'supermath_neg_ai.json';valid_ai.write_text(json.dumps(ai))
 commands=[
  ['prg/engines/cpog_construction/supermath_construction_engine_v0.2.2.py','--problem','fixtures/construction/tokenizer_problem_v0.1.0.json','--self-test'],
  ['prg/engines/tokenizer_math/tokenizer_math_compiler_v0.1.3.py','--root','.','--request','fixtures/tokenizer/tokenizer_math_request_v0.1.0.json','--self-test'],
  ['prg/engines/tokenizer_eval/tokenizer_corpus_evaluator_v0.1.3.py','--root','.','--request','fixtures/tokenizer_eval/tokenizer_corpus_evaluation_request_v0.1.0.json','--self-test'],
  ['prg/hooks/supermath_ai_hook_contract_v0.1.2.py','--root','.','--request',str(valid_ai),'--self-test'],
  ['prg/governance/ai_batch_governance_validator_v0.1.2.py','--ai-hook',str(valid_ai),'--self-test'],
  ['prg/batch/supermath_batch_runner_v0.3.6.py','--job','fixtures/batch/sample_batch_job_v0.1.1.json','--self-test'],
  ['prg/supermath_runtime_v0.3.7.py','--root','.','--problem','fixtures/construction/tokenizer_problem_v0.1.0.json','--self-test']]
 results=[]
 for cmd in commands:
  p=subprocess.run([sys.executable,*cmd],cwd=root,text=True,input='',capture_output=True,timeout=20);results.append({'path':cmd[0],'returncode':p.returncode})
 add('NEG-MUTUALLY-EXCLUSIVE-MODES',all(x['returncode']!=0 for x in results),results=results)
 # Orphan modifiers
 p=subprocess.run([sys.executable,'prg/supermath_runtime_v0.3.7.py','--root','.','--validate-problem'],cwd=root,text=True,input='',capture_output=True,timeout=20)
 add('NEG-ORPHAN-MODIFIER',p.returncode!=0)
 # CLI timeout is real
 r=cli.run_command([sys.executable,'-c','import time;time.sleep(1)'],timeout=0.02,emit=False)
 add('NEG-CLI-TIMEOUT',r['timed_out'] is True and r['returncode']==124)
 # Batch operation discrimination at schema and runtime
 bad={'job_id':'NEG-BATCH','job_version':'1','tasks':[{'task_id':'T1','operation':'dry_run','problem':{}}]}
 with tempfile.TemporaryDirectory() as td:
  td=Path(td);ip=td/'bad.json';ip.write_text(json.dumps(bad));sr=schema.run(root/'schemas/interfaces/SupermathBatchJob.schema.json',ip)
 batch=load(root/'prg/batch/supermath_batch_runner_v0.3.6.py','batch036')
 try:batch.admission(bad);runtime_rejected=False
 except Exception:runtime_rejected=True
 add('NEG-BATCH-OPERATION-DISCRIMINATION',sr['validation_status']=='FAIL' and runtime_rejected,errors=sr['errors'])
 # Grammar capacity and canonical uniqueness
 over=json.loads(json.dumps(raw));over['profiles']=[];over['candidate_limit']=16;over['construction_grammar']={'operators':['maximin'],'max_depth':3,'candidate_count':16}
 try:cons.construct_candidates(over);capacity_blocked=False
 except Exception:capacity_blocked=True
 good=json.loads(json.dumps(raw));good['profiles']=[];good['candidate_limit']=3;good['construction_grammar']={'operators':['arithmetic_mean','maximin','product'],'max_depth':2,'candidate_count':3};out=cons.construct_candidates(good)
 expr=[c['operator_graph'].get('canonical_expression_sha256') for c in out['candidates']]
 add('NEG-GRAMMAR-CAPACITY-CANONICAL',capacity_blocked and len(expr)==len(set(expr))==3)
 # Source identity
 source_ok='v0.1.3' in (root/'prg/engines/tokenizer_math/tokenizer_math_compiler_v0.1.3.py').read_text().splitlines()[1] and 'v0.1.3' in (root/'prg/engines/tokenizer_eval/tokenizer_corpus_evaluator_v0.1.3.py').read_text().splitlines()[1]
 add('NEG-SOURCE-IDENTITY',source_ok)
 status='PASS' if all(x['status']=='PASS' for x in checks) else 'FAIL'
 return {'verification_id':'supermath_negative_verification','verification_version':VERSION,'validation_status':status,'check_count':len(checks),'checks':checks,'claim_boundary':'Confirmed defect regression verification only.'}

def main(argv=None):
 import argparse
 p=argparse.ArgumentParser();p.add_argument('--root',default=str(Path(__file__).resolve().parents[2]));p.add_argument('--out');a=p.parse_args(argv);out=run(Path(a.root).resolve());data=json.dumps(out,indent=2,sort_keys=True)+'\n';print(data,end='')
 if a.out:Path(a.out).parent.mkdir(parents=True,exist_ok=True);Path(a.out).write_text(data)
 return 0 if out['validation_status']=='PASS' else 2
if __name__=='__main__':raise SystemExit(main())
