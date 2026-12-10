#!/usr/bin/env python3
"""Strict bounded deterministic Supermath batch runner v0.3.9."""
from __future__ import annotations

# Versioned byte-admission dependency; parsed exactly once before semantic admission.
import importlib.util as _strict_import, sys as _strict_sys
from pathlib import Path as _StrictPath
_strict_sys.dont_write_bytecode=True
_strict_spec=_strict_import.spec_from_file_location('supermath_strict_json_v010',_StrictPath(__file__).resolve().parents[2]/'prg/validation/supermath_strict_json_v0.1.0.py')
_strict_module=_strict_import.module_from_spec(_strict_spec)
_strict_spec.loader.exec_module(_strict_module)
strict_loads=_strict_module.loads
strict_read=_strict_module.read
import argparse, hashlib, importlib.util, json, re, sys
from pathlib import Path
from typing import Any
sys.dont_write_bytecode=True
RUNNER_ID="supermath_batch_runner";RUNNER_VERSION="0.3.9"
TOP=frozenset({"job_id","job_version","tasks"});TASK=frozenset({"task_id","operation","problem","request","protected_action","external_execution","production_promotion","model_training_execution"})
OPERATIONS={"construct","compile_tokenizer","evaluate_tokenizer","adaptive_search","scaled_search","dry_run"};ID_RE=re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{0,127}$")
def stable(v:Any)->str:return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()).hexdigest()
def load(p:Path,name:str):
    if not p.is_file():raise ValueError(f"required module missing: {p}")
    s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);assert s.loader;s.loader.exec_module(m);return m
def identifier(v:Any,field:str)->str:
    if not isinstance(v,str) or not ID_RE.fullmatch(v):raise ValueError(f"{field} must be a bounded identifier")
    return v
def boolean(v:Any,field:str)->bool:
    if not isinstance(v,bool):raise ValueError(f"{field} must be JSON Boolean")
    return v
def admission(job:Any)->dict:
    if not isinstance(job,dict):raise ValueError("batch job must be an object")
    extra=sorted(set(job)-TOP)
    if extra:raise ValueError(f"batch job has unsupported fields: {extra}")
    job_id=identifier(job.get("job_id"),"job_id")
    if job.get("job_version")!="1":raise ValueError("job_version must equal 1")
    tasks=job.get("tasks")
    if not isinstance(tasks,list) or not 1<=len(tasks)<=32:raise ValueError("tasks must contain 1..32 records")
    normalized=[];seen=set()
    for index,task in enumerate(tasks):
        if not isinstance(task,dict):raise ValueError(f"task {index} must be an object")
        extra=sorted(set(task)-TASK)
        if extra:raise ValueError(f"task {index} has unsupported fields: {extra}")
        task_id=identifier(task.get("task_id"),f"task {index}.task_id")
        if task_id in seen:raise ValueError(f"duplicate task_id: {task_id}")
        seen.add(task_id);operation=task.get("operation")
        if not isinstance(operation,str) or operation not in OPERATIONS:raise ValueError(f"task {index} unsupported operation")
        for field in ("protected_action","external_execution","production_promotion","model_training_execution"):
            if boolean(task.get(field,False),f"task {index}.{field}"):raise ValueError(f"task {index} prohibited action {field}")
        has_problem="problem" in task;has_request="request" in task
        if operation=="construct" and (not has_problem or has_request):raise ValueError(f"task {index} construct requires only problem")
        if operation in {"compile_tokenizer","evaluate_tokenizer","adaptive_search","scaled_search"} and (not has_request or has_problem):raise ValueError(f"task {index} {operation} requires only request")
        if operation in {"adaptive_search","scaled_search"} and (not isinstance(task.get("request"),dict) or not task["request"]):raise ValueError(f"task {index} search requires a nonempty request object")
        if operation=="dry_run" and (has_problem or has_request):raise ValueError(f"task {index} dry_run accepts no problem or request")
        normalized.append({"task_id":task_id,"operation":operation,**({"problem":task["problem"]} if has_problem else {}),**({"request":task["request"]} if has_request else {}),"protected_action":False,"external_execution":False,"production_promotion":False,"model_training_execution":False})
    return {"job_id":job_id,"job_version":"1","tasks":normalized}
def run_job(raw:Any,root:Path)->dict:
    job=admission(raw);router=load(root/"prg/routing/supermath_program_router_v0.1.0.py","program_router_v010").Router(root)
    for key in ('construction','compiler','evaluator'):router.engine(key)
    results=[];failures=[]
    for index,task in enumerate(job["tasks"]):
        try:
            operation=task["operation"]
            if operation=="construct":result=router.dispatch(operation,task["problem"])
            elif operation=="compile_tokenizer":result=router.dispatch(operation,task["request"])
            elif operation=="evaluate_tokenizer":result=router.dispatch(operation,task["request"])
            elif operation in {"adaptive_search","scaled_search"}:
                admission_module=load(root/"prg/governance/supermath_search_admission_v0.1.0.py","batch_search_admission")
                result=router.dispatch(operation,admission_module.bounded_request(operation,task["request"]))
            else:result={"status":"DRY_RUN_ONLY","validation_status":"PASS"}
            if isinstance(result,dict) and result.get("validation_status")=="FAIL":raise ValueError("task returned validation_status FAIL")
            row={"task_index":index,"task_id":task["task_id"],"operation":operation,"result":result};row["task_result_hash_sha256"]=stable(row);results.append(row)
        except Exception as exc:
            failures.append({"task_index":index,"task_id":task["task_id"],"operation":task["operation"],"failure_code":"ERR_BATCH_TASK","reason":str(exc),"blocking_status":"BLOCKING"});break
    passed=not failures
    out={"runner_id":RUNNER_ID,"runner_version":RUNNER_VERSION,"job_id":job["job_id"],"job_hash_sha256":stable(job),"task_count":len(job["tasks"]),"completed_task_count":len(results),"proposal_execution_permitted":True,"bounded_corpus_evaluation_permitted":True,"production_promotion":False,"model_training_execution":False,"protected_action_execution":False,"failure_policy":"FAIL_CLOSED_STOP_ON_FIRST_FAILURE","validation_status":"PASS" if passed else "FAIL","failure_records":failures,"results":results,"claim_boundary":"Only local proposal construction, blueprint compilation, bounded embedded-corpus evaluation, bounded numerical proposal search, and dry-run tasks execute. No objective is executed."};out["audit_hash_sha256"]=stable(out);return out
def sample(root:Path)->dict:return {"job_id":"SELFTEST-BATCH-035","job_version":"1","tasks":[{"task_id":"T1","operation":"dry_run"},{"task_id":"T2","operation":"compile_tokenizer","request":json.loads((root/"fixtures/tokenizer/tokenizer_math_request_v0.1.0.json").read_text())},{"task_id":"T3","operation":"evaluate_tokenizer","request":json.loads((root/"fixtures/tokenizer_eval/tokenizer_corpus_evaluation_request_v0.1.0.json").read_text())}]}
def self_test(root:Path)->dict:
    good=run_job(sample(root),root);rows=[{"case":"valid","passed":good["validation_status"]=="PASS" and good["completed_task_count"]==3}]
    duplicate=sample(root);duplicate["tasks"][1]["task_id"]="T1"
    try:run_job(duplicate,root);passed=False
    except Exception:passed=True
    rows.append({"case":"duplicate_ids","passed":passed})
    ambiguous={"job_id":"AMBIG","job_version":"1","tasks":[{"task_id":"T1","operation":"dry_run","problem":{}}]}
    try:run_job(ambiguous,root);passed=False
    except Exception:passed=True
    rows.append({"case":"operation_contract","passed":passed})
    partial={"job_id":"PARTIAL","job_version":"1","tasks":[{"task_id":"T1","operation":"dry_run"},{"task_id":"T2","operation":"construct","problem":{}}]};report=run_job(partial,root);rows.append({"case":"partial_audit","passed":report["validation_status"]=="FAIL" and report["completed_task_count"]==1 and len(report["failure_records"])==1})
    out={"runner_id":RUNNER_ID,"runner_version":RUNNER_VERSION,"self_test_status":"PASS" if all(x["passed"] for x in rows) else "FAIL","results":rows};out["audit_hash_sha256"]=stable(out);return out
def main(argv=None)->int:
    p=argparse.ArgumentParser();p.add_argument("--job");p.add_argument("--out");p.add_argument("--self-test",action="store_true");a=p.parse_args(argv);root=Path(__file__).resolve().parents[2]
    try:
        if a.self_test and a.job:raise ValueError("--self-test cannot be combined with --job")
        if a.self_test:out=self_test(root)
        else:
            if not a.job:raise ValueError("--job is required")
            out=run_job(strict_read(Path(a.job)),root)
    except Exception as exc:
        out={"runner_id":RUNNER_ID,"runner_version":RUNNER_VERSION,"validation_status":"FAIL","failure_records":[{"failure_code":"ERR_BATCH_INPUT","reason":str(exc),"blocking_status":"BLOCKING"}],"results":[]};out["audit_hash_sha256"]=stable(out)
    data=json.dumps(out,indent=2,sort_keys=True,ensure_ascii=False)+"\n";print(data,end="")
    if a.out:Path(a.out).parent.mkdir(parents=True,exist_ok=True);Path(a.out).write_text(data,encoding="utf-8")
    return 0 if out.get("self_test_status")=="PASS" or out.get("validation_status")=="PASS" else 2
if __name__=="__main__":raise SystemExit(main())
