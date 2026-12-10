"""Bounded numerical admission and batch differential checks."""
import importlib.util,json,copy,sys,tempfile,subprocess,hashlib
from pathlib import Path
sys.dont_write_bytecode=True

def load(root,p):
    s=importlib.util.spec_from_file_location('coverage_'+Path(p).stem,root/p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m

def run(root):
    root=Path(root).resolve(); checks=[]
    def ck(name,ok):checks.append({'name':name,'passed':bool(ok)})
    def rejects(fn):
        try:fn();return False
        except (ValueError,TypeError):return True
    def read(p):return json.loads((root/p).read_text())
    batch=load(root,'prg/batch/supermath_batch_runner_v0.3.9.py');old=load(root,'prg/batch/supermath_batch_runner_v0.3.8.py');hook=load(root,'prg/hooks/supermath_ai_hook_contract_v0.1.4.py');gov=load(root,'prg/governance/ai_batch_governance_validator_v0.1.4.py');router=load(root,'prg/routing/supermath_program_router_v0.1.0.py').Router(root);helper=load(root,'prg/governance/supermath_search_admission_v0.1.0.py');schema=load(root,'prg/validation/supermath_schema_validator_v0.1.2.py')
    bs=root/'schemas/interfaces/SupermathBatchJob_v0.1.1.schema.json';hs=root/'schemas/hooks/AIHookRequest_v0.1.1.schema.json'
    def conforms(p,x):
        return not schema.validate(x,json.loads(p.read_text()),p)
    def job(*tasks):return {'job_id':'COVERAGE','job_version':'1','tasks':[{'task_id':f'T{i}',**t} for i,t in enumerate(tasks)]}
    def stable(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()
    inputs={op:read('fixtures/construction/'+op+'_request_v0.1.0.json') for op in ('adaptive_search','scaled_search')}
    for op,request in inputs.items():
        task={'operation':op,'request':request}; j=job(task);action='PROPOSE_'+op.upper();ai={**hook.sample(),'action_type':action,'task_envelope':{'request':request}}; expected=router.dispatch(op,request);result=batch.run_job(j,root)
        ck(op+' schema batch',conforms(bs,j));ck(op+' result',result['validation_status']=='PASS' and result['results'][0]['result']==expected);ck(op+' deterministic',result==batch.run_job(j,root));ck(op+' result hash',result['results'][0]['task_result_hash_sha256']==stable({k:v for k,v in result['results'][0].items() if k!='task_result_hash_sha256'}));ck(op+' schema hook',conforms(hs,ai));out=hook.handle(ai,root)
        ck(op+' hook stages only',out['validation_status']=='PASS' and out['status']=='PROPOSAL_STAGED' and not out['commit_authority'] and not out['external_execution_allowed'] and not out['activation_claim_allowed'] and 'result' not in out and 'results' not in out);ck(op+' gov pass',gov.validate_ai_hook(ai)['validation_status']=='PASS');ck(op+' deterministic hook',out==hook.handle(ai,root))
        for suffix,bad in [('missing',{'operation':op}),('problem',{'operation':op,'problem':request}),('mixed',{**task,'problem':request}),('empty',{'operation':op,'request':{}}),('external',{**task,'external_execution':True}),('protected',{**task,'protected_action':True})]:
            bj=job(bad);ck(op+' batch '+suffix,not conforms(bs,bj) and rejects(lambda:batch.admission(bj)))
        for suffix,bad in [('missing',{'other':request}),('mixed',{'request':request,'other':1}),('empty',{'request':{}})]:
            x={**ai,'task_envelope':bad};ck(op+' hook '+suffix,not conforms(hs,x) and hook.handle(x,root)['validation_status']=='FAIL' and gov.validate_ai_hook(x)['validation_status']=='FAIL')
        for field,value in [('external_tool_request',True),('self_certification',True),('authority_scope','EXECUTE'),('risk_class','R3_EXTERNAL_EFFECT')]:
            x={**ai,field:value};ck(op+' hook blocks '+field,hook.handle(x,root)['validation_status']=='FAIL' and gov.validate_ai_hook(x)['validation_status']=='FAIL')
        bad={**request,'format':'invalid'};x={**ai,'task_envelope':{'request':bad}};ck(op+' invalid semantics',hook.handle(x,root)['validation_status']=='FAIL' and gov.validate_ai_hook(x)['validation_status']=='FAIL');partial=batch.run_job(job({'operation':'dry_run'},{'operation':op,'request':bad},task),root);ck(op+' partial stop',partial['validation_status']=='FAIL' and partial['completed_task_count']==1 and len(partial['failure_records'])==1 and partial['failure_records'][0]['task_index']==1)
        oversized={'x':'x'*helper.LIMITS[op]};ck(op+' byte limit',rejects(lambda:helper.bounded_request(op,oversized)));ck(op+' oversize batch',batch.run_job(job({'operation':op,'request':oversized}),root)['validation_status']=='FAIL');ck(op+' oversize hook',hook.handle({**ai,'task_envelope':{'request':oversized}},root)['validation_status']=='FAIL')
        limit=helper.LIMITS[op];exact={'x':'x'*(limit-len(b'{"x":""}'))};ck(op+' exact byte boundary',helper.bounded_request(op,exact)==exact)
    mixed=job(*[{'operation':op,'request':x} for op,x in inputs.items()]);rr=batch.run_job(mixed,root);ck('mixed sequential',rr['completed_task_count']==2 and [x['operation'] for x in rr['results']]==list(inputs))
    # Verify the new CLI and direct hook file transport, not only library calls.
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/'job.json';p.write_text(json.dumps(mixed));proc=subprocess.run([sys.executable,str(root/'prg/cli/supermath_cli_v0.5.6.py'),'batch','--job',str(p)],capture_output=True,timeout=30);ck('CLI batch replay',proc.returncode==0 and json.loads(proc.stdout)==rr)
        ai={**hook.sample(),'action_type':'PROPOSE_ADAPTIVE_SEARCH','task_envelope':{'request':inputs['adaptive_search']}};proc=subprocess.run([sys.executable,str(root/'prg/hooks/supermath_ai_hook_contract_v0.1.4.py')],input=json.dumps(ai).encode(),capture_output=True,timeout=30);ck('hook stdin replay',proc.returncode==0 and json.loads(proc.stdout)==hook.handle(ai,root))
    prior=read('fixtures/batch/sample_batch_job_v0.1.1.json');a,b=old.run_job(prior,root),batch.run_job(prior,root);ck('existing batch preserved',a['validation_status']==b['validation_status']=='PASS' and a['results']==b['results'] and a['job_hash_sha256']==b['job_hash_sha256']);ck('old hook action preserved',hook.handle(hook.sample(),root)['validation_status']=='PASS');ck('unregistered actions blocked',rejects(lambda:batch.admission(job({'operation':'exec','request':{'x':1}}))) and hook.handle({**hook.sample(),'action_type':'EXECUTE_OBJECTIVE'},root)['validation_status']=='FAIL');ck('legacy action set unchanged',batch.OPERATIONS==old.OPERATIONS|set(inputs))
    return {'validation_status':'PASS' if all(c['passed'] for c in checks) else 'FAIL','check_count':len(checks),'checks':checks}
if __name__=='__main__':
    r=run(Path(sys.argv[1]));print(json.dumps(r,indent=2));raise SystemExit(r['validation_status']!='PASS')
