#!/usr/bin/env python3
"""Validator for GENERATOR_FLOW_PRIMITIVE records."""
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
import argparse, hashlib, json, math, sys
from pathlib import Path
from typing import Any, Dict, List

REQUIRED = [
    "primitive_id", "version", "state_dimension", "generator_representation",
    "step_value", "step_bound", "approximation_method", "approximation_order",
    "generator_bound", "operator_bound_estimate", "semantic_drift_metric",
    "semantic_drift_value", "validation_status", "replay_record_id",
    "audit_hash_sha256", "certification_boundary",
]
ALLOWED = set(REQUIRED + ["exact_global_evolution_claim"])


def stable_hash(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def validate_record(record: Dict[str, Any]) -> Dict[str, Any]:
    blockers: List[str] = []
    warnings: List[str] = []
    for key in REQUIRED:
        if key not in record:
            blockers.append(f"missing_required:{key}")
    extras = sorted(set(record) - ALLOWED)
    if extras:
        blockers.append("unexpected_fields:" + ",".join(extras))
    if record.get("primitive_id") != "GENERATOR_FLOW_PRIMITIVE":
        blockers.append("primitive_id_mismatch")
    if not isinstance(record.get("state_dimension"), int) or record.get("state_dimension", 0) < 1:
        blockers.append("invalid_state_dimension")
    if record.get("generator_representation") not in ["matrix", "bounded_linear_operator", "finite_dimensional_surrogate", "symbolic"]:
        blockers.append("invalid_generator_representation")
    try:
        step = float(record.get("step_value"))
        bound = float(record.get("step_bound"))
        if not math.isfinite(step) or not math.isfinite(bound) or bound <= 0:
            blockers.append("invalid_step_bound")
        elif abs(step) > bound:
            blockers.append("step_exceeds_declared_bound")
    except Exception:
        blockers.append("invalid_step_value")
    if not isinstance(record.get("approximation_order"), int) or record.get("approximation_order", -1) < 0:
        blockers.append("missing_or_invalid_approximation_order")
    for key in ["generator_bound", "operator_bound_estimate", "semantic_drift_value"]:
        try:
            val = float(record.get(key))
            if not math.isfinite(val) or val < 0:
                blockers.append(f"invalid_{key}")
        except Exception:
            blockers.append(f"invalid_{key}")
    if not record.get("replay_record_id"):
        blockers.append("missing_replay_record")
    if record.get("exact_global_evolution_claim") is True:
        blockers.append("exact_global_evolution_claim_not_certified")
    cb = str(record.get("certification_boundary", ""))
    if "does not certify exact global evolution" not in cb:
        warnings.append("certification_boundary_should_deny_exact_global_evolution")
    ah = str(record.get("audit_hash_sha256", ""))
    if len(ah) != 64 or any(c not in "0123456789abcdef" for c in ah):
        blockers.append("invalid_audit_hash_shape")
    if ah == "0" * 64:
        blockers.append("placeholder_audit_hash")
    status = "PASS" if not blockers else "FAIL"
    return {"validation_status": status, "blockers": blockers, "warnings": warnings, "audit_hash_sha256": stable_hash({"blockers": blockers, "warnings": warnings, "record_id": record.get("replay_record_id")})}


def run_behavior_vectors(path: Path) -> Dict[str, Any]:
    obj = strict_read(path)
    results=[]; ok=True
    for vec in obj.get("vectors", []):
        observed = validate_record(vec.get("record", {}))
        expected_status = vec.get("expected_status")
        expected_blockers = sorted(vec.get("expected_blockers", []))
        blockers = sorted(observed.get("blockers", []))
        passed = observed.get("validation_status") == expected_status and all(b in blockers for b in expected_blockers)
        ok = ok and passed
        results.append({"vector_id": vec.get("vector_id"), "passed": passed, "expected_status": expected_status, "observed_status": observed.get("validation_status"), "expected_blockers": expected_blockers, "observed_blockers": blockers})
    return {"validation_status": "PASS" if ok else "FAIL", "passed": sum(1 for r in results if r["passed"]), "total": len(results), "results": results}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--record")
    ap.add_argument("--vectors")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args(argv)
    if args.self_test:
        here = Path(__file__).resolve().parents[2]
        report = run_behavior_vectors(here / "fixtures/primitives/generator_flow_primitive_behavior_vectors_v0.1.0.json")
        report["self_test_status"] = report["validation_status"]
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0 if report["validation_status"] == "PASS" else 2
    if args.vectors:
        report = run_behavior_vectors(Path(args.vectors))
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0 if report["validation_status"] == "PASS" else 2
    if args.record:
        report = validate_record(strict_read(Path(args.record)))
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0 if report["validation_status"] == "PASS" else 2
    print(json.dumps({"validation_status":"FAIL","error":"no record or vector input"}, indent=2, sort_keys=True))
    return 2

if __name__=='__main__':
    try: rc=main()
    except (ValueError, OSError, RecursionError, TypeError) as e:
        print(json.dumps({'validation_status':'FAIL','failure_code':'ERR_JSON_INPUT','reason':str(e)},sort_keys=True)); rc=2
    raise SystemExit(rc)
