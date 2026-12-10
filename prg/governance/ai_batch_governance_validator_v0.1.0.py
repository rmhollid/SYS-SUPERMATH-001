#!/usr/bin/env python3
"""Supermath AI/batch governance validator v0.1.0.
Dependency-free fail-closed validator for AIHookRequest and BatchJobGovernance records.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

RISK_ORDER = {
    "R0_OBSERVATIONAL": 0,
    "R1_REVERSIBLE_LOCAL": 1,
    "R2_STATE_MUTATING": 2,
    "R3_EXTERNAL_EFFECT": 3,
    "R4_AUTHORITY_OR_SAFETY_RELEVANT": 4,
    "R5_IRREVERSIBLE_OR_HIGH_IMPACT": 5,
}
PROOF_ACTIONS = {"PROMOTE_TO_VALIDATED", "PROMOTE_TO_THEOREM", "MUTATE_BOUNDARY_STATE", "AUTHORIZE_EXTERNAL_CLAIM"}


def load_json(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError("input must be a JSON object")
    return data


def fail(code: str, reason: str, location: str = "record") -> Dict[str, str]:
    return {
        "failure_code": code,
        "failure_reason": reason,
        "failure_location": location,
        "blocking_status": "BLOCKING",
    }


def base_required(record: Dict[str, Any], required: List[str]) -> List[Dict[str, str]]:
    failures: List[Dict[str, str]] = []
    for field in required:
        if field not in record or record[field] in (None, "", [], {}):
            failures.append(fail("ERR_MATH_GOV_REQUIRED_FIELD_MISSING", f"missing required field: {field}", field))
    if record.get("audit_required") is not True:
        failures.append(fail("ERR_MATH_GOV_AUDIT_REQUIRED", "audit_required must be true", "audit_required"))
    if record.get("validation_required") is not True:
        failures.append(fail("ERR_MATH_GOV_VALIDATION_REQUIRED", "validation_required must be true", "validation_required"))
    risk = record.get("risk_class")
    if risk not in RISK_ORDER:
        failures.append(fail("ERR_MATH_GOV_INVALID_RISK_CLASS", "risk_class is invalid or absent", "risk_class"))
    return failures


def validate_ai_hook(record: Dict[str, Any]) -> Dict[str, Any]:
    required = ["request_id", "caller_id", "authority_scope", "task_envelope", "action_type", "target_scope", "risk_class", "replay_reference", "audit_required", "validation_required"]
    failures = base_required(record, required)
    action = record.get("action_type")
    evidence = record.get("verifier_evidence_refs") or []
    if action in PROOF_ACTIONS and not evidence:
        failures.append(fail("ERR_MATH_GOV_VERIFIER_EVIDENCE_MISSING", "proof-impacting AI action requires verifier evidence", "verifier_evidence_refs"))
    if record.get("self_certification") is True:
        failures.append(fail("ERR_MATH_GOV_SELF_CERTIFICATION", "AI hook cannot self-certify mathematical truth", "self_certification"))
    if record.get("external_tool_request") is True and RISK_ORDER.get(record.get("risk_class"), 99) >= 3 and not record.get("approval_ref"):
        failures.append(fail("ERR_MATH_GOV_APPROVAL_REQUIRED", "R3+ external tool request requires approval_ref", "approval_ref"))
    return result("AI_HOOK_REQUEST", record.get("request_id"), failures)


def validate_batch_job(record: Dict[str, Any]) -> Dict[str, Any]:
    required = ["job_id", "authority_scope", "task_envelope", "risk_class", "max_items", "max_runtime_seconds", "failure_policy", "checkpoint_policy", "output_policy", "deterministic_replay_reference", "audit_required", "validation_required"]
    failures = base_required(record, required)
    if not isinstance(record.get("max_items"), int) or record.get("max_items", 0) < 1:
        failures.append(fail("ERR_MATH_GOV_INVALID_BATCH_LIMIT", "max_items must be integer >= 1", "max_items"))
    if not isinstance(record.get("max_runtime_seconds"), int) or record.get("max_runtime_seconds", 0) < 1:
        failures.append(fail("ERR_MATH_GOV_INVALID_RUNTIME_LIMIT", "max_runtime_seconds must be integer >= 1", "max_runtime_seconds"))
    if record.get("failure_policy") not in {"FAIL_CLOSED", "QUARANTINE_ON_FAILURE", "CONTINUE_OBSERVATIONAL_ONLY"}:
        failures.append(fail("ERR_MATH_GOV_INVALID_FAILURE_POLICY", "invalid failure_policy", "failure_policy"))
    if record.get("output_policy") == "WRITE_ARTIFACT_WITH_AUTHORIZATION" and record.get("write_artifact_authorized") is not True:
        failures.append(fail("ERR_MATH_GOV_WRITE_AUTHORIZATION_MISSING", "artifact-writing batch job lacks write authorization", "write_artifact_authorized"))
    return result("BATCH_JOB_GOVERNANCE", record.get("job_id"), failures)


def result(kind: str, record_id: Any, failures: List[Dict[str, str]]) -> Dict[str, Any]:
    if failures:
        decision = "PROOF_SAFE_HOLD" if any(f["failure_code"].endswith("VERIFIER_EVIDENCE_MISSING") for f in failures) else "DENY"
        status = "FAIL"
    else:
        decision = "APPROVE_WITH_CONSTRAINTS"
        status = "PASS"
    return {
        "validator_id": "ai_batch_governance_validator",
        "validator_version": "0.1.0",
        "record_kind": kind,
        "record_id": record_id,
        "validation_status": status,
        "governance_decision": decision,
        "activation_claim_allowed": False,
        "failure_records": failures,
    }


def self_test() -> Dict[str, Any]:
    cases = [
        ("ai_pass", validate_ai_hook, {"request_id":"r1","caller_id":"ai","authority_scope":"observational","task_envelope":{"scope":"test"},"action_type":"AI_PROPOSE_ACTION","target_scope":"test","risk_class":"R0_OBSERVATIONAL","replay_reference":"rep1","audit_required":True,"validation_required":True}, "PASS"),
        ("ai_proof_block", validate_ai_hook, {"request_id":"r2","caller_id":"ai","authority_scope":"observational","task_envelope":{"scope":"test"},"action_type":"PROMOTE_TO_THEOREM","target_scope":"test","risk_class":"R4_AUTHORITY_OR_SAFETY_RELEVANT","replay_reference":"rep2","audit_required":True,"validation_required":True}, "FAIL"),
        ("batch_pass", validate_batch_job, {"job_id":"j1","authority_scope":"batch","task_envelope":{"scope":"test"},"risk_class":"R1_REVERSIBLE_LOCAL","max_items":10,"max_runtime_seconds":30,"failure_policy":"FAIL_CLOSED","checkpoint_policy":"PER_BATCH","output_policy":"REPORT_ONLY","deterministic_replay_reference":"rep3","audit_required":True,"validation_required":True}, "PASS"),
        ("batch_write_block", validate_batch_job, {"job_id":"j2","authority_scope":"batch","task_envelope":{"scope":"test"},"risk_class":"R2_STATE_MUTATING","max_items":10,"max_runtime_seconds":30,"failure_policy":"FAIL_CLOSED","checkpoint_policy":"PER_BATCH","output_policy":"WRITE_ARTIFACT_WITH_AUTHORIZATION","deterministic_replay_reference":"rep4","audit_required":True,"validation_required":True}, "FAIL"),
    ]
    results = []
    ok = True
    for name, fn, payload, expected in cases:
        got = fn(payload)["validation_status"]
        passed = got == expected
        ok = ok and passed
        results.append({"case": name, "expected": expected, "got": got, "passed": passed})
    return {"self_test_status": "PASS" if ok else "FAIL", "results": results}


def main(argv: List[str]) -> int:
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--ai-hook")
    group.add_argument("--batch-job")
    group.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)
    if args.self_test:
        out = self_test()
    elif args.ai_hook:
        out = validate_ai_hook(load_json(args.ai_hook))
    else:
        out = validate_batch_job(load_json(args.batch_job))
    print(json.dumps(out, indent=2, sort_keys=True))
    return 0 if out.get("self_test_status") == "PASS" or out.get("validation_status") == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
