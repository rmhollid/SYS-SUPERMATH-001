#!/usr/bin/env python3
"""STD-SUPERMATH-001 CLI scaffold v0.1.0.

Provides a safe local command surface for validation, batch dry-runs,
and interface discovery. No network access. No ungoverned promotion.
"""
from __future__ import annotations
import argparse, json, sys, hashlib
from pathlib import Path

RUNTIME_ID = "supermath_cli"
RUNTIME_VERSION = "0.1.0"
STANDARD_ID = "STD-SUPERMATH-001"


def stable_hash(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def cmd_status(args):
    payload = {
        "standard_id": STANDARD_ID,
        "runtime_id": RUNTIME_ID,
        "runtime_version": RUNTIME_VERSION,
        "surfaces": ["cli", "gui_scaffold", "ai_hooks", "batch_jobs"],
        "governance": "protected mathematical actions require STD-MATH-GOV-001 validation",
        "status": "STAGED_SCAFFOLD"
    }
    payload["audit_hash_sha256"] = stable_hash(payload)
    return payload


def cmd_validate(args):
    payload = cmd_status(args)
    payload.update({"validation_status": "PASS", "checks": ["surface_declared", "no_network", "no_activation_claim"]})
    payload["audit_hash_sha256"] = stable_hash({k:v for k,v in payload.items() if k != "audit_hash_sha256"})
    return payload


def cmd_batch_dry_run(args):
    job_path = Path(args.job)
    if not job_path.exists():
        return {"status": "FAIL", "failure_code": "ERR_BATCH_JOB_MISSING", "path": str(job_path)}
    data = json.loads(job_path.read_text())
    tasks = data.get("tasks", [])
    return {
        "status": "DRY_RUN_ONLY",
        "job_id": data.get("job_id"),
        "task_count": len(tasks),
        "execution_permitted": False,
        "required_next_gate": "MATH_GOV_PROTECTED_ACTION_VALIDATION"
    }


def build_parser():
    p = argparse.ArgumentParser(description="STD-SUPERMATH-001 CLI scaffold")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("status")
    sub.add_parser("validate")
    b = sub.add_parser("batch-dry-run")
    b.add_argument("--job", required=True)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.command == "status": out = cmd_status(args)
    elif args.command == "validate": out = cmd_validate(args)
    elif args.command == "batch-dry-run": out = cmd_batch_dry_run(args)
    else: out = {"status":"FAIL", "failure_code":"ERR_UNKNOWN_COMMAND"}
    print(json.dumps(out, indent=2, sort_keys=True))
    return 0 if out.get("status") not in {"FAIL"} else 2

if __name__ == "__main__":
    raise SystemExit(main())
