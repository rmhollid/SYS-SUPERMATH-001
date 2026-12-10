#!/usr/bin/env python3
"""Supermath unified CI validation runner v0.1.0.

Runs package-local self-tests and behavior-vector checks for the current
STD-SUPERMATH-001 distribution without network access or external services.

Exit code 0 means every required check passed. Exit code 2 means at least one
required check failed or a required artifact is missing.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

RUNNER_ID = "supermath_ci_runner"
RUNNER_VERSION = "0.1.0"
PACKAGE_ID = "STD-SUPERMATH-001"
PACKAGE_VERSION = "0.2.3"


def stable_hash(obj: Any) -> str:
    payload = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, str(path))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load module: {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


def check_exists(root: Path, relpaths: List[str]) -> Dict[str, Any]:
    results = []
    ok = True
    for rel in relpaths:
        exists = (root / rel).exists()
        ok = ok and exists
        results.append({"artifact": rel, "exists": exists})
    return {"check_id": "CI-ARTIFACT-EXISTS", "status": "PASS" if ok else "FAIL", "results": results}


def run_subprocess_self_test(root: Path, relpath: str, args: List[str]) -> Dict[str, Any]:
    path = root / relpath
    if not path.exists():
        return {"check_id": f"CI-SELFTEST:{relpath}", "status": "FAIL", "error": "missing runtime"}
    proc = subprocess.run([sys.executable, str(path), *args], cwd=str(root), text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
    payload: Dict[str, Any]
    try:
        payload = json.loads(proc.stdout) if proc.stdout.strip() else {}
    except json.JSONDecodeError:
        payload = {"raw_stdout": proc.stdout}
    status = "PASS" if proc.returncode == 0 and payload.get("self_test_status", payload.get("validation_status")) == "PASS" else "FAIL"
    return {
        "check_id": f"CI-SELFTEST:{relpath}",
        "status": status,
        "exit_code": proc.returncode,
        "stdout_json": payload,
        "stderr": proc.stderr.strip(),
    }


def run_math_gov_behavior_vectors(root: Path) -> Dict[str, Any]:
    validator_path = root / "prg/governance/math_gov_protected_action_validator_v0.1.0.py"
    fixture_path = root / "fixtures/governance/protected_actions/behavior_vectors_v0.1.0.json"
    if not validator_path.exists() or not fixture_path.exists():
        return {"check_id": "CI-MATH-GOV-BEHAVIOR-VECTORS", "status": "FAIL", "error": "missing validator or fixture"}
    validator = load_module(validator_path, "math_gov_validator_ci")
    with fixture_path.open("r", encoding="utf-8") as fh:
        fixture = json.load(fh)
    results = []
    ok = True
    for vec in fixture.get("vectors", []):
        observed = validator.evaluate_protected_mathematical_action(vec.get("request", {}))
        observed_dict = observed.__dict__ if hasattr(observed, "__dict__") else dict(observed)
        blockers = sorted(observed_dict.get("blockers", []))
        expected_blockers = sorted(vec.get("expected_blockers", []))
        passed = (
            observed_dict.get("decision") == vec.get("expected_decision")
            and blockers == expected_blockers
            and observed_dict.get("activation_claim_allowed") == vec.get("expected_activation_claim_allowed")
        )
        ok = ok and passed
        results.append({
            "behavior_vector_id": vec.get("behavior_vector_id"),
            "expected_decision": vec.get("expected_decision"),
            "observed_decision": observed_dict.get("decision"),
            "expected_blockers": expected_blockers,
            "observed_blockers": blockers,
            "passed": passed,
        })
    return {"check_id": "CI-MATH-GOV-BEHAVIOR-VECTORS", "status": "PASS" if ok else "FAIL", "passed": sum(1 for r in results if r["passed"]), "total": len(results), "results": results}


def run_ai_batch_self_test(root: Path) -> Dict[str, Any]:
    return run_subprocess_self_test(root, "prg/governance/ai_batch_governance_validator_v0.1.0.py", ["--self-test"])


def run(root: Path) -> Dict[str, Any]:
    required = [
        "spec/governance/STD-MATH-GOV-001_v0.1.0.txt",
        "schemas/governance/ProtectedMathematicalAction.schema.json",
        "validation/governance/MATH_GOV_PROTECTED_ACTION_RULES_v0.1.0.txt",
        "prg/governance/math_gov_protected_action_validator_v0.1.0.py",
        "fixtures/governance/protected_actions/behavior_vectors_v0.1.0.json",
        "prg/governance/ai_batch_governance_validator_v0.1.0.py",
        "schemas/hooks/AIHookRequest.schema.json",
        "schemas/batch/BatchJobGovernance.schema.json",
        "spec/continuity/STD-MATH-SEMANTIC-CONTINUITY-001_v0.1.0.txt",
        "schemas/continuity/InvariantAnchorRecord.schema.json",
        "validation/cti/MATH_SEMANTIC_CONTINUITY_DECISION_LOG_v0.1.0.json",
    ]
    checks = [
        check_exists(root, required),
        run_subprocess_self_test(root, "prg/governance/math_gov_protected_action_validator_v0.1.0.py", ["--self-test"]),
        run_math_gov_behavior_vectors(root),
        run_ai_batch_self_test(root),
    ]
    status = "PASS" if all(c.get("status") == "PASS" for c in checks) else "FAIL"
    report = {
        "package_id": PACKAGE_ID,
        "package_version": PACKAGE_VERSION,
        "runner_id": RUNNER_ID,
        "runner_version": RUNNER_VERSION,
        "ci_status": status,
        "checks": checks,
    }
    report["audit_hash_sha256"] = stable_hash(report)
    return report


def main(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(description="Run STD-SUPERMATH-001 package CI checks")
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[2]), help="package root directory")
    parser.add_argument("--out", help="optional JSON report path")
    args = parser.parse_args(argv)
    report = run(Path(args.root).resolve())
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["ci_status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
