#!/usr/bin/env python3
"""
math_gov_protected_action_validator_v0.1.1.py
Runtime validator stub for STD-MATH-GOV-001 protected mathematical actions.

Purpose:
    Validate whether a mathematical action request is permitted to mutate
    proof, boundary, traversal, heuristic, or external-claim state.

Scope:
    Dependency-free draft stub. It enforces fail-closed governance semantics
    for protected mathematical actions and emits JSON records for STSF/CTI
    inspection.
"""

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

import argparse
import hashlib
import json
import sys
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

STANDARD_ID = "STD-MATH-GOV-001"
STANDARD_VERSION = "0.1.0"
RUNTIME_ID = "math_gov_protected_action_validator"
RUNTIME_VERSION = "0.1.1"

PROTECTED_ACTIONS = {
    "PROMOTE_TO_VALIDATED",
    "PROMOTE_TO_THEOREM",
    "MUTATE_BOUNDARY_STATE",
    "AUTHORIZE_TRAVERSAL",
    "AUTHORIZE_HEURISTIC_WEIGHT",
    "AUTHORIZE_EXTERNAL_CLAIM",
}

VALID_DECISIONS = {
    "APPROVE",
    "APPROVE_WITH_CONSTRAINTS",
    "DENY",
    "QUARANTINE",
    "PROOF_SAFE_HOLD",
    "REQUIRE_VALIDATION",
    "REQUIRE_EXTERNAL_PROOF",
    "REQUIRE_REPLAY",
}

BLOCKING_STATUSES = {
    "BLOCKED_MISSING_ACTION",
    "BLOCKED_UNDECLARED_ACTION",
    "BLOCKED_MISSING_AUTHORITY_SCOPE",
    "BLOCKED_MISSING_EVIDENCE",
    "BLOCKED_SELF_CERTIFICATION",
    "BLOCKED_REPLAY_REFERENCE",
    "BLOCKED_AUDIT_REFERENCE",
    "REJECTED_ILLEGAL_PROMOTION",
    "REJECTED_UNVERIFIED_EXTERNAL_CLAIM",
}


@dataclass
class GateResult:
    gate_id: str
    status: str
    detail: str = ""


@dataclass
class MathGovValidationResult:
    standard_id: str
    standard_version: str
    runtime_id: str
    runtime_version: str
    decision: str
    protected_action: Optional[str]
    gates: List[Dict[str, Any]] = field(default_factory=list)
    blockers: List[str] = field(default_factory=list)
    obligations: List[str] = field(default_factory=list)
    activation_claim_allowed: bool = False
    audit_hash_sha256: Optional[str] = None


def stable_hash(obj: Any) -> str:
    payload = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def evaluate_protected_mathematical_action(request: Dict[str, Any]) -> MathGovValidationResult:
    gates: List[GateResult] = []
    action = request.get("protected_action")

    gates.append(GateResult(
        "MGOV-PA-001",
        "PASS" if action else "BLOCKED_MISSING_ACTION",
        "protected_action is required",
    ))
    gates.append(GateResult(
        "MGOV-PA-002",
        "PASS" if action in PROTECTED_ACTIONS else "BLOCKED_UNDECLARED_ACTION",
        "protected_action must be declared by STD-MATH-GOV-001",
    ))
    gates.append(GateResult(
        "MGOV-PA-003",
        "PASS" if request.get("authority_scope") else "BLOCKED_MISSING_AUTHORITY_SCOPE",
        "authority_scope is required for protected mathematical action",
    ))
    gates.append(GateResult(
        "MGOV-PA-004",
        "PASS" if request.get("evidence_refs") else "BLOCKED_MISSING_EVIDENCE",
        "evidence_refs must support the requested action",
    ))
    gates.append(GateResult(
        "MGOV-PA-005",
        "PASS" if not request.get("self_certified") else "BLOCKED_SELF_CERTIFICATION",
        "mathematical layers cannot certify themselves",
    ))
    gates.append(GateResult(
        "MGOV-PA-006",
        "PASS" if request.get("deterministic_replay_reference") else "BLOCKED_REPLAY_REFERENCE",
        "deterministic replay reference is required",
    ))
    gates.append(GateResult(
        "MGOV-PA-007",
        "PASS" if request.get("audit_ref") else "BLOCKED_AUDIT_REFERENCE",
        "audit reference is required",
    ))

    promotion_actions = {"PROMOTE_TO_VALIDATED", "PROMOTE_TO_THEOREM"}
    verifier_status = request.get("verifier_status")
    if action in promotion_actions:
        gates.append(GateResult(
            "MGOV-PA-008",
            "PASS" if verifier_status in {"VALIDATED", "PROOF_ACCEPTED"} else "REJECTED_ILLEGAL_PROMOTION",
            "promotion requires authorized verifier evidence",
        ))
    else:
        gates.append(GateResult("MGOV-PA-008", "PASS", "promotion gate not applicable"))

    if action == "AUTHORIZE_EXTERNAL_CLAIM":
        gates.append(GateResult(
            "MGOV-PA-009",
            "PASS" if request.get("external_claim_validation_status") == "VERIFIED_BY_PROFILE" else "REJECTED_UNVERIFIED_EXTERNAL_CLAIM",
            "external claims require profile validation",
        ))
    else:
        gates.append(GateResult("MGOV-PA-009", "PASS", "external claim gate not applicable"))

    blockers = [g.status for g in gates if g.status in BLOCKING_STATUSES]

    if blockers:
        if any(b.startswith("REJECTED") for b in blockers):
            decision = "DENY"
        elif "BLOCKED_SELF_CERTIFICATION" in blockers:
            decision = "QUARANTINE"
        else:
            decision = "REQUIRE_VALIDATION"
    else:
        decision = "APPROVE_WITH_CONSTRAINTS"

    obligations = [
        "preserve_audit_record",
        "preserve_evidence_refs",
        "preserve_deterministic_replay_reference",
        "deny_self_certification",
    ]

    result = MathGovValidationResult(
        standard_id=STANDARD_ID,
        standard_version=STANDARD_VERSION,
        runtime_id=RUNTIME_ID,
        runtime_version=RUNTIME_VERSION,
        decision=decision,
        protected_action=action,
        gates=[asdict(g) for g in gates],
        blockers=blockers,
        obligations=obligations,
        activation_claim_allowed=False,
    )
    body = asdict(result)
    body["audit_hash_sha256"] = stable_hash({k: v for k, v in body.items() if k != "audit_hash_sha256"})
    return MathGovValidationResult(**body)


def self_test() -> Dict[str, Any]:
    cases = [
        {
            "name": "valid_traversal_authorization",
            "request": {
                "protected_action": "AUTHORIZE_TRAVERSAL",
                "authority_scope": "BOUNDARY_EXPERIMENT",
                "evidence_refs": ["fixture:evidence"],
                "deterministic_replay_reference": "fixture:replay",
                "audit_ref": "fixture:audit",
                "self_certified": False,
            },
            "expected_decision": "APPROVE_WITH_CONSTRAINTS",
        },
        {
            "name": "reject_self_certification",
            "request": {
                "protected_action": "PROMOTE_TO_VALIDATED",
                "authority_scope": "BOUNDARY_EXPERIMENT",
                "evidence_refs": ["fixture:evidence"],
                "deterministic_replay_reference": "fixture:replay",
                "audit_ref": "fixture:audit",
                "self_certified": True,
                "verifier_status": "VALIDATED",
            },
            "expected_decision": "QUARANTINE",
        },
        {
            "name": "reject_unverified_promotion",
            "request": {
                "protected_action": "PROMOTE_TO_THEOREM",
                "authority_scope": "THEOREM_ADMISSION",
                "evidence_refs": ["fixture:evidence"],
                "deterministic_replay_reference": "fixture:replay",
                "audit_ref": "fixture:audit",
                "self_certified": False,
                "verifier_status": "UNVERIFIED",
            },
            "expected_decision": "DENY",
        },
    ]
    results = []
    ok = True
    for case in cases:
        observed = evaluate_protected_mathematical_action(case["request"])
        passed = observed.decision == case["expected_decision"]
        ok = ok and passed
        results.append({
            "name": case["name"],
            "expected_decision": case["expected_decision"],
            "observed_decision": observed.decision,
            "passed": passed,
        })
    payload = {
        "standard_id": STANDARD_ID,
        "runtime_id": RUNTIME_ID,
        "self_test_status": "PASS" if ok else "FAIL",
        "results": results,
    }
    payload["audit_hash_sha256"] = stable_hash(payload)
    return payload


def emit(obj: Any) -> None:
    if hasattr(obj, "__dataclass_fields__"):
        obj = asdict(obj)
    print(json.dumps(obj, indent=2, sort_keys=True))


def main(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(description="STD-MATH-GOV-001 protected action validator stub")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--request-json", help="JSON object containing protected mathematical action request")
    group.add_argument("--request-file", help="Path to JSON file containing protected mathematical action request")
    group.add_argument("--self-test", action="store_true", help="run built-in behavior checks")
    args = parser.parse_args(argv)

    try:
        if args.self_test:
            emit(self_test())
        else:
            if args.request_json:
                request = strict_loads(args.request_json)
            else:
                with open(args.request_file, "r", encoding="utf-8") as f:
                    request = strict_loads(f.read())
            emit(evaluate_protected_mathematical_action(request))
        return 0
    except Exception as exc:
        emit({
            "standard_id": STANDARD_ID,
            "runtime_id": RUNTIME_ID,
            "decision": "DENY",
            "error": str(exc),
        })
        return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
