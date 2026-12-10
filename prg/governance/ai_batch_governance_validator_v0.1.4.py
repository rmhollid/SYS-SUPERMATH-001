#!/usr/bin/env python3
"""Strict fail-closed governance validator for Supermath AI-hook and batch records."""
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
import argparse, hashlib, json, re, sys
from pathlib import Path
from typing import Any
sys.dont_write_bytecode=True
VERSION="0.1.4"
ID_RE=re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{0,127}$")
RISK_ORDER={"R0_OBSERVATIONAL":0,"R1_REVERSIBLE_LOCAL":1,"R2_STATE_MUTATING":2,"R3_EXTERNAL_EFFECT":3,"R4_AUTHORITY_OR_SAFETY_RELEVANT":4,"R5_IRREVERSIBLE_OR_HIGH_IMPACT":5}
PROOF_ACTIONS={"PROMOTE_TO_VALIDATED","PROMOTE_TO_THEOREM","MUTATE_BOUNDARY_STATE","AUTHORIZE_EXTERNAL_CLAIM"}
AI_ACTIONS={"AI_PROPOSE_ACTION","CONSTRUCT_MATHEMATICAL_CANDIDATES","COMPILE_TOKENIZER_MATH","EVALUATE_BOUNDED_CORPUS","PROPOSE_ADAPTIVE_SEARCH","PROPOSE_SCALED_SEARCH"}
AI_RISKS={"R0_OBSERVATIONAL","R1_REVERSIBLE_LOCAL"}
AI_REQUIRED=("request_id","caller_id","authority_scope","task_envelope","action_type","target_scope","risk_class","replay_reference","audit_required","validation_required","external_tool_request","self_certification")
AI_ALLOWED=frozenset(AI_REQUIRED+("verifier_evidence_refs","external_tool_request","self_certification","approval_ref"))
BATCH_REQUIRED=("job_id","authority_scope","task_envelope","risk_class","max_items","max_runtime_seconds","failure_policy","checkpoint_policy","output_policy","deterministic_replay_reference","audit_required","validation_required")
BATCH_ALLOWED=frozenset(BATCH_REQUIRED+("write_artifact_authorized",))

def stable(v:Any)->str:return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()).hexdigest()
def fail(code:str,reason:str,location:str="record")->dict:return {"failure_code":code,"failure_reason":reason,"failure_location":location,"blocking_status":"BLOCKING"}
def nonempty_text(v:Any,field:str,identifier:bool=False)->list[dict]:
    if not isinstance(v,str) or not v.strip() or "\x00" in v or len(v)>4096:return [fail("ERR_MATH_GOV_INVALID_TEXT",f"{field} must be bounded non-empty UTF-8 text",field)]
    try:v.encode("utf-8","strict")
    except UnicodeError:return [fail("ERR_MATH_GOV_INVALID_TEXT",f"{field} must be UTF-8 text",field)]
    if identifier and not ID_RE.fullmatch(v.strip()):return [fail("ERR_MATH_GOV_INVALID_IDENTIFIER",f"{field} is not a valid identifier",field)]
    return []
def close(record:dict,allowed:frozenset[str])->list[dict]:
    return [fail("ERR_MATH_GOV_UNSUPPORTED_FIELD",f"unsupported field: {k}",k) for k in sorted(set(record)-allowed)]
def required(record:dict,fields:tuple[str,...])->list[dict]:
    return [fail("ERR_MATH_GOV_REQUIRED_FIELD_MISSING",f"missing required field: {k}",k) for k in fields if k not in record]
def result(kind:str,record_id:Any,failures:list[dict])->dict:
    decision="PROOF_SAFE_HOLD" if any(x["failure_code"]=="ERR_MATH_GOV_VERIFIER_EVIDENCE_MISSING" for x in failures) else ("DENY" if failures else "APPROVE_WITH_CONSTRAINTS")
    out={"validator_id":"ai_batch_governance_validator","validator_version":VERSION,"record_kind":kind,"record_id":record_id,"validation_status":"FAIL" if failures else "PASS","governance_decision":decision,"activation_claim_allowed":False,"failure_records":failures}
    out["audit_hash_sha256"]=stable(out);return out

def validate_ai_hook(record:Any)->dict:
    if not isinstance(record,dict):return result("AI_HOOK_REQUEST",None,[fail("ERR_MATH_GOV_SCHEMA","AI-hook request must be an object")])
    failures=close(record,AI_ALLOWED)+required(record,AI_REQUIRED)
    for field in ("request_id","caller_id","replay_reference"): 
        if field in record:failures+=nonempty_text(record[field],field,identifier=True)
    for field in ("authority_scope","action_type","target_scope","approval_ref"):
        if field in record:failures+=nonempty_text(record[field],field)
    if "task_envelope" in record and (not isinstance(record["task_envelope"],dict) or not 1<=len(record["task_envelope"])<=64):failures.append(fail("ERR_MATH_GOV_INVALID_TASK_ENVELOPE","task_envelope must contain 1..64 properties","task_envelope"))
    if record.get("audit_required") is not True:failures.append(fail("ERR_MATH_GOV_AUDIT_REQUIRED","audit_required must be true","audit_required"))
    if record.get("validation_required") is not True:failures.append(fail("ERR_MATH_GOV_VALIDATION_REQUIRED","validation_required must be true","validation_required"))
    if record.get("authority_scope")!="PROPOSAL_ONLY":failures.append(fail("ERR_MATH_GOV_AUTHORITY_SCOPE","authority_scope must equal PROPOSAL_ONLY","authority_scope"))
    if record.get("action_type") not in AI_ACTIONS:failures.append(fail("ERR_MATH_GOV_ACTION_SCOPE","action_type is not permitted by the AI-hook contract","action_type"))
    risk=record.get("risk_class")
    if risk not in AI_RISKS:failures.append(fail("ERR_MATH_GOV_INVALID_RISK_CLASS","AI-hook risk_class must be R0_OBSERVATIONAL or R1_REVERSIBLE_LOCAL","risk_class"))
    evidence=record.get("verifier_evidence_refs",[])
    if not isinstance(evidence,list) or len(evidence)>64 or any(not isinstance(x,str) or not x or "\x00" in x for x in evidence) or len(set(evidence))!=len(evidence):failures.append(fail("ERR_MATH_GOV_INVALID_EVIDENCE_REFS","verifier_evidence_refs must be a unique bounded string list","verifier_evidence_refs"));evidence=[]
    for field in ("external_tool_request","self_certification"):
        if field in record and not isinstance(record[field],bool):failures.append(fail("ERR_MATH_GOV_INVALID_BOOLEAN",f"{field} must be a JSON Boolean",field))
    if record.get("external_tool_request") is not False:failures.append(fail("ERR_MATH_GOV_EXTERNAL_TOOL_PROHIBITED","external_tool_request must be false","external_tool_request"))
    if record.get("self_certification") is not False:failures.append(fail("ERR_MATH_GOV_SELF_CERTIFICATION","self_certification must be false","self_certification"))
    action=record.get("action_type")
    if isinstance(action,str) and action in {"PROPOSE_ADAPTIVE_SEARCH","PROPOSE_SCALED_SEARCH"} and not failures:
        try:
            p=Path(__file__).resolve().parents[2]/"prg/governance/supermath_search_admission_v0.1.0.py"
            spec=_strict_import.spec_from_file_location("governance_search_admission",p);m=_strict_import.module_from_spec(spec);spec.loader.exec_module(m)
            m.validate_envelope(action,record.get("task_envelope"),Path(__file__).resolve().parents[2])
        except Exception as exc:failures.append(fail("ERR_MATH_GOV_SEARCH_REQUEST",str(exc),"task_envelope"))
    if action in PROOF_ACTIONS and not evidence:failures.append(fail("ERR_MATH_GOV_VERIFIER_EVIDENCE_MISSING","proof-impacting AI action requires verifier evidence","verifier_evidence_refs"))
    return result("AI_HOOK_REQUEST",record.get("request_id"),failures)

def validate_batch_job(record:Any)->dict:
    if not isinstance(record,dict):return result("BATCH_JOB_GOVERNANCE",None,[fail("ERR_MATH_GOV_SCHEMA","batch governance record must be an object")])
    failures=close(record,BATCH_ALLOWED)+required(record,BATCH_REQUIRED)
    for field in ("job_id","deterministic_replay_reference"):
        if field in record:failures+=nonempty_text(record[field],field,identifier=True)
    for field in ("authority_scope","failure_policy","checkpoint_policy","output_policy"):
        if field in record:failures+=nonempty_text(record[field],field)
    if "task_envelope" in record and (not isinstance(record["task_envelope"],dict) or not record["task_envelope"]):failures.append(fail("ERR_MATH_GOV_INVALID_TASK_ENVELOPE","task_envelope must be a non-empty object","task_envelope"))
    risk=record.get("risk_class")
    if risk not in RISK_ORDER:failures.append(fail("ERR_MATH_GOV_INVALID_RISK_CLASS","risk_class is invalid or absent","risk_class"))
    for field,lo,hi in (("max_items",1,32),("max_runtime_seconds",1,600)):
        value=record.get(field)
        if isinstance(value,bool) or not isinstance(value,int) or not lo<=value<=hi:failures.append(fail("ERR_MATH_GOV_INVALID_BOUND",f"{field} must be integer in [{lo}, {hi}]",field))
    if record.get("failure_policy") not in {"FAIL_CLOSED","QUARANTINE_ON_FAILURE","CONTINUE_OBSERVATIONAL_ONLY"}:failures.append(fail("ERR_MATH_GOV_INVALID_FAILURE_POLICY","invalid failure_policy","failure_policy"))
    if record.get("checkpoint_policy") not in {"NONE","PER_ITEM","PER_BATCH"}:failures.append(fail("ERR_MATH_GOV_INVALID_CHECKPOINT_POLICY","invalid checkpoint_policy","checkpoint_policy"))
    if record.get("output_policy") not in {"REPORT_ONLY","WRITE_ARTIFACT_WITH_AUTHORIZATION","NO_WRITE"}:failures.append(fail("ERR_MATH_GOV_INVALID_OUTPUT_POLICY","invalid output_policy","output_policy"))
    if record.get("audit_required") is not True:failures.append(fail("ERR_MATH_GOV_AUDIT_REQUIRED","audit_required must be true","audit_required"))
    if record.get("validation_required") is not True:failures.append(fail("ERR_MATH_GOV_VALIDATION_REQUIRED","validation_required must be true","validation_required"))
    if "write_artifact_authorized" in record and not isinstance(record["write_artifact_authorized"],bool):failures.append(fail("ERR_MATH_GOV_INVALID_BOOLEAN","write_artifact_authorized must be a JSON Boolean","write_artifact_authorized"))
    if record.get("output_policy")=="WRITE_ARTIFACT_WITH_AUTHORIZATION" and record.get("write_artifact_authorized") is not True:failures.append(fail("ERR_MATH_GOV_WRITE_AUTHORIZATION_MISSING","artifact-writing batch job lacks write authorization","write_artifact_authorized"))
    return result("BATCH_JOB_GOVERNANCE",record.get("job_id"),failures)

def self_test()->dict:
    ai={"request_id":"r1","caller_id":"ai","authority_scope":"PROPOSAL_ONLY","task_envelope":{"scope":"test"},"action_type":"AI_PROPOSE_ACTION","target_scope":"test","risk_class":"R0_OBSERVATIONAL","replay_reference":"rep1","audit_required":True,"validation_required":True,"external_tool_request":False,"self_certification":False}
    batch={"job_id":"j1","authority_scope":"batch","task_envelope":{"scope":"test"},"risk_class":"R1_REVERSIBLE_LOCAL","max_items":10,"max_runtime_seconds":30,"failure_policy":"FAIL_CLOSED","checkpoint_policy":"PER_BATCH","output_policy":"REPORT_ONLY","deterministic_replay_reference":"rep3","audit_required":True,"validation_required":True}
    cases=[("ai_pass",validate_ai_hook,ai,"PASS"),("ai_unknown",validate_ai_hook,{**ai,"extra":1},"FAIL"),("ai_proof_block",validate_ai_hook,{**ai,"action_type":"PROMOTE_TO_THEOREM","risk_class":"R4_AUTHORITY_OR_SAFETY_RELEVANT"},"FAIL"),("batch_pass",validate_batch_job,batch,"PASS"),("batch_bool_bound",validate_batch_job,{**batch,"max_items":True},"FAIL"),("batch_unknown",validate_batch_job,{**batch,"extra":1},"FAIL")]
    rows=[]
    for name,fn,payload,expected in cases:
        got=fn(payload)["validation_status"];rows.append({"case":name,"expected":expected,"got":got,"passed":got==expected})
    out={"validator_id":"ai_batch_governance_validator","validator_version":VERSION,"self_test_status":"PASS" if all(x["passed"] for x in rows) else "FAIL","results":rows};out["audit_hash_sha256"]=stable(out);return out

def load_json(path:str)->Any:return strict_read(Path(path))
def main(argv=None)->int:
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True);g.add_argument("--ai-hook");g.add_argument("--batch-job");g.add_argument("--self-test",action="store_true");p.add_argument("--out");a=p.parse_args(argv)
    try:out=self_test() if a.self_test else (validate_ai_hook(load_json(a.ai_hook)) if a.ai_hook else validate_batch_job(load_json(a.batch_job)))
    except Exception as exc:out=result("VALIDATOR_ERROR",None,[fail("ERR_MATH_GOV_INPUT",str(exc))])
    data=json.dumps(out,indent=2,sort_keys=True,ensure_ascii=False)+"\n";print(data,end="")
    if a.out:Path(a.out).parent.mkdir(parents=True,exist_ok=True);Path(a.out).write_text(data,encoding="utf-8")
    return 0 if out.get("self_test_status")=="PASS" or out.get("validation_status")=="PASS" else 2
if __name__=="__main__":raise SystemExit(main())
