#!/usr/bin/env python3
"""Strict JSON-in/JSON-out proposal-only AI hook for Supermath."""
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
import argparse, hashlib, importlib.util, json, sys
from pathlib import Path
from typing import Any
sys.dont_write_bytecode=True
HOOK_ID="supermath_ai_hook_contract";HOOK_VERSION="0.1.4"
ALLOWED_ACTIONS={"AI_PROPOSE_ACTION","CONSTRUCT_MATHEMATICAL_CANDIDATES","COMPILE_TOKENIZER_MATH","EVALUATE_BOUNDED_CORPUS","PROPOSE_ADAPTIVE_SEARCH","PROPOSE_SCALED_SEARCH"}
PROTECTED_ACTIONS={"PROMOTE_TO_VALIDATED","PROMOTE_TO_THEOREM","MUTATE_BOUNDARY_STATE","AUTHORIZE_EXTERNAL_CLAIM"}

def stable(v:Any)->str:return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()).hexdigest()
def load_validator(root:Path):
    p=root/"prg/governance/ai_batch_governance_validator_v0.1.4.py";s=importlib.util.spec_from_file_location("supermath_ai_batch_governance_v013",p);m=importlib.util.module_from_spec(s);assert s.loader;s.loader.exec_module(m);return m
def handle(request:Any,root:Path)->dict:
    gov=load_validator(root).validate_ai_hook(request)
    failures=list(gov.get("failure_records",[]));action=request.get("action_type") if isinstance(request,dict) else None
    if isinstance(request,dict):
        if action not in ALLOWED_ACTIONS:
            failures.append({"failure_code":"ERR_AI_HOOK_ACTION_PROHIBITED","failure_reason":f"unsupported or protected action: {action}","failure_location":"action_type","blocking_status":"BLOCKING"})
        if action in PROTECTED_ACTIONS:
            failures.append({"failure_code":"ERR_AI_HOOK_PROTECTED_ACTION","failure_reason":"protected action cannot be staged by the Supermath AI hook","failure_location":"action_type","blocking_status":"BLOCKING"})
        if request.get("external_tool_request") is not False:
            failures.append({"failure_code":"ERR_AI_HOOK_EXTERNAL_TOOL_PROHIBITED","failure_reason":"external tool requests are prohibited","failure_location":"external_tool_request","blocking_status":"BLOCKING"})
        if request.get("risk_class") not in {"R0_OBSERVATIONAL","R1_REVERSIBLE_LOCAL"}:
            failures.append({"failure_code":"ERR_AI_HOOK_RISK_SCOPE","failure_reason":"Supermath AI hook accepts only R0 or R1 proposal work","failure_location":"risk_class","blocking_status":"BLOCKING"})
        if request.get("authority_scope") != "PROPOSAL_ONLY":
            failures.append({"failure_code":"ERR_AI_HOOK_AUTHORITY_SCOPE","failure_reason":"authority_scope must equal PROPOSAL_ONLY","failure_location":"authority_scope","blocking_status":"BLOCKING"})
    unique=[];seen=set()
    for item in failures:
        key=(item.get("failure_code"),item.get("failure_location"),item.get("failure_reason"))
        if key not in seen:seen.add(key);unique.append(item)
    passed=not unique
    out={"hook_id":HOOK_ID,"hook_version":HOOK_VERSION,"request_id":request.get("request_id") if isinstance(request,dict) else None,"requested_action":action,"authority_scope":"PROPOSAL_ONLY","commit_authority":False,"activation_claim_allowed":False,"external_execution_allowed":False,"required_governance_gate":"STD-MATH-GOV-001","governance_decision":"APPROVE_WITH_CONSTRAINTS" if passed else "DENY","validation_status":"PASS" if passed else "FAIL","status":"PROPOSAL_STAGED" if passed else "REJECTED","failure_records":unique,"claim_boundary":"Proposal staging only; no proof, promotion, mutation, external execution, or production authority."}
    out["audit_hash_sha256"]=stable(out);return out
def sample()->dict:return {"request_id":"HOOK-SELFTEST-001","caller_id":"supermath-self-test","authority_scope":"PROPOSAL_ONLY","task_envelope":{"problem_id":"TOKENIZER-SELFTEST"},"action_type":"CONSTRUCT_MATHEMATICAL_CANDIDATES","target_scope":"local-proposal","risk_class":"R0_OBSERVATIONAL","replay_reference":"HOOK-REPLAY-001","audit_required":True,"validation_required":True,"verifier_evidence_refs":[],"external_tool_request":False,"self_certification":False}
def self_test(root:Path)->dict:
    good=sample();rows=[]
    cases=[("valid",good,"PASS"),("unknown",{**good,"extra":1},"FAIL"),("protected",{**good,"action_type":"PROMOTE_TO_THEOREM","risk_class":"R4_AUTHORITY_OR_SAFETY_RELEVANT"},"FAIL"),("external",{**good,"external_tool_request":True},"FAIL"),("wrong_scope",{**good,"authority_scope":"EXECUTE"},"FAIL"),("not_object",[],"FAIL")]
    for name,payload,expected in cases:
        got=handle(payload,root)["validation_status"];rows.append({"case":name,"expected":expected,"got":got,"passed":got==expected})
    out={"hook_id":HOOK_ID,"hook_version":HOOK_VERSION,"self_test_status":"PASS" if all(x["passed"] for x in rows) else "FAIL","results":rows};out["audit_hash_sha256"]=stable(out);return out
def main(argv=None)->int:
    p=argparse.ArgumentParser();p.add_argument("--root",default=str(Path(__file__).resolve().parents[2]));p.add_argument("--request");p.add_argument("--self-test",action="store_true");p.add_argument("--out");a=p.parse_args(argv);root=Path(a.root).resolve()
    try:
        if a.self_test and a.request:raise ValueError("--self-test cannot be combined with --request")
        if a.self_test:out=self_test(root)
        else:
            if a.request:raw=strict_read(Path(a.request))
            else:
                raw_text=sys.stdin.buffer.read()
                if not raw_text.strip():raise ValueError("AI-hook request JSON is required")
                raw=strict_loads(raw_text)
            out=handle(raw,root)
    except Exception as exc:
        out={"hook_id":HOOK_ID,"hook_version":HOOK_VERSION,"validation_status":"FAIL","status":"REJECTED","authority_scope":"PROPOSAL_ONLY","commit_authority":False,"activation_claim_allowed":False,"external_execution_allowed":False,"failure_records":[{"failure_code":"ERR_AI_HOOK_INPUT","failure_reason":str(exc),"failure_location":"input","blocking_status":"BLOCKING"}]};out["audit_hash_sha256"]=stable(out)
    data=json.dumps(out,indent=2,sort_keys=True,ensure_ascii=False)+"\n";print(data,end="")
    if a.out:Path(a.out).parent.mkdir(parents=True,exist_ok=True);Path(a.out).write_text(data,encoding="utf-8")
    return 0 if out.get("self_test_status")=="PASS" or out.get("validation_status")=="PASS" else 2
if __name__=="__main__":raise SystemExit(main())
