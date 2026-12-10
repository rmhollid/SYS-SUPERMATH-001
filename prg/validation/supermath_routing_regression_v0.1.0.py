"""Replay shared fixed dispatch against historical runtime and direct engine calls."""
import importlib.util, json, sys, io, contextlib, tempfile, hashlib
from pathlib import Path
sys.dont_write_bytecode=True

def load(root,path,name):
    spec=importlib.util.spec_from_file_location(name,root/path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

def run(root):
    old=load(root,'prg/supermath_runtime_v0.5.4.py','routing_old_runtime');new=load(root,'prg/supermath_runtime_v0.5.5.py','routing_new_runtime');module=load(root,'prg/routing/supermath_program_router_v0.1.0.py','routing_test');router=module.Router(root)
    ob=load(root,'prg/batch/supermath_batch_runner_v0.3.7.py','routing_old_batch');nb=load(root,'prg/batch/supermath_batch_runner_v0.3.8.py','routing_new_batch');hook=load(root,'prg/hooks/supermath_ai_hook_contract_v0.1.3.py','routing_hook')
    checks=[]
    def check(name,passed,**kw):checks.append({'name':name,'passed':bool(passed),**kw})
    def call(m,args):
        with contextlib.redirect_stdout(io.StringIO()) as b:rc=m.main(['--root',str(root)]+args)
        return rc,json.loads(b.getvalue())
    def envelope(obj):return {k:v for k,v in obj.items() if k not in ('runtime_version','runtime_audit_hash_sha256','audit_hash_sha256','runner_version')}
    rows=[('construct','fixtures/construction/tokenizer_problem_v0.1.0.json',['--problem'],old.construction(root).construct_candidates,False),('validate_problem','fixtures/construction/tokenizer_problem_v0.1.0.json',['--problem','--validate-problem'],old.construction(root).validate_problem,False),('compile_tokenizer','fixtures/tokenizer/tokenizer_math_request_v0.1.0.json',['--tokenizer-request'],old.compiler(root).compile_blueprints,True),('validate_tokenizer','fixtures/tokenizer/tokenizer_math_request_v0.1.0.json',['--tokenizer-request','--validate-tokenizer-request'],old.compiler(root).validate_request,True),('evaluate_tokenizer','fixtures/tokenizer_eval/tokenizer_corpus_evaluation_request_v0.1.0.json',['--evaluation-request'],old.evaluator(root).evaluate,True),('validate_evaluation','fixtures/tokenizer_eval/tokenizer_corpus_evaluation_request_v0.1.0.json',['--evaluation-request','--validate-evaluation-request'],old.evaluator(root).validate_request,True),('adaptive_search','fixtures/construction/adaptive_search_request_v0.1.0.json',['--adaptive-request'],old.adaptive(root).propose,False),('scaled_search','fixtures/construction/scaled_search_request_v0.1.0.json',['--scaled-request'],old.scaled(root).propose,False)]
    for op,rel,flags,fn,with_root in rows:
        p=root/rel;raw=json.loads(p.read_text());expected=fn(raw,root) if with_root else fn(raw);a=router.dispatch(op,raw);b=router.dispatch_file(op,p);check('direct_and_file_replay',a==expected==b,operation=op)
        args=[flags[0],str(p)]+flags[1:];rc,x=call(old,args);rc2,y=call(new,args);check('runtime_envelope_replay',rc==rc2 and envelope(x)==envelope(y),operation=op)
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/'bad.json';p.write_bytes(b'{"a":1,"a":2}')
        for op in module.OPERATIONS:
            try:router.dispatch_file(op,p);ok=False
            except ValueError as e:ok='duplicate JSON key' in str(e)
            check('strict_file_admission',ok,operation=op)
        for op in ('adaptive_search','scaled_search'):
            limit=module.OPERATIONS[op][3]
            with p.open('wb') as f:f.truncate(limit+1)
            try:router.dispatch_file(op,p);ok=False
            except ValueError as e:ok='byte budget' in str(e)
            check('byte_budget_preserved',ok,operation=op)
    for op in ('__import__','../../bad','dry_run','self_test',None,[]):
        try:router.dispatch(op,{});ok=False
        except ValueError:ok=True
        check('unknown_operation_closed',ok,operation=op)
    good=json.loads((root/'fixtures/batch/sample_batch_job_v0.1.1.json').read_text());partial={'job_id':'PARTIAL','job_version':'1','tasks':[{'task_id':'T1','operation':'dry_run'},{'task_id':'T2','operation':'construct','problem':{}},{'task_id':'T3','operation':'dry_run'}]}
    for case,job in [('canonical',good),('sample',ob.sample(root)),('partial',partial)]:
        a,b=ob.run_job(job,root),nb.run_job(job,root);check('batch_replay',envelope(a)==envelope(b),case=case)
    check('batch_allowlist_preserved',ob.OPERATIONS==nb.OPERATIONS=={'construct','compile_tokenizer','evaluate_tokenizer','dry_run'})
    for op in ('adaptive_search','scaled_search'):
        try:nb.run_job({'job_id':'BLOCK','job_version':'1','tasks':[{'task_id':'T1','operation':op,'request':{}}]},root);ok=False
        except ValueError:ok=True
        check('batch_not_expanded',ok,operation=op)
    check('hook_admission_only',hook.handle(hook.sample(),root)['status']=='PROPOSAL_STAGED' and hook.handle({**hook.sample(),'action_type':'SCALED_SEARCH'},root)['validation_status']=='FAIL')
    return {'validation_status':'PASS' if all(x['passed'] for x in checks) else 'FAIL','check_count':len(checks),'checks':checks}
if __name__=='__main__':
    r=run(Path(sys.argv[1]).resolve());print(json.dumps(r,indent=2,sort_keys=True));raise SystemExit(r['validation_status']!='PASS')
