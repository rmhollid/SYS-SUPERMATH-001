#!/usr/bin/env python3
"""STD-SUPERMATH-001 bounded batch runner v0.3.0.

Validates batch job shape and emits a dry-run plan. Protected mathematical
actions remain denied unless a governance token reference is present.
"""
from __future__ import annotations
import argparse, hashlib, json
from pathlib import Path

RUNNER_ID = "supermath_batch_runner"
RUNNER_VERSION = "0.3.0"

def stable_hash(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()

def validate_job(job):
    failures=[]
    if not job.get("job_id"):
        failures.append("ERR_JOB_ID_MISSING")
    if not isinstance(job.get("tasks"), list):
        failures.append("ERR_TASKS_NOT_LIST")
        tasks=[]
    else:
        tasks=job.get("tasks", [])
    for i, task in enumerate(tasks):
        if not task.get("task_id"):
            failures.append(f"ERR_TASK_{i}_ID_MISSING")
        if task.get("protected_action") and not task.get("math_gov_token_ref"):
            failures.append(f"ERR_TASK_{i}_GOV_TOKEN_MISSING")
    return failures

def run_job(job):
    failures = validate_job(job)
    payload = {
        "runner_id": RUNNER_ID,
        "runner_version": RUNNER_VERSION,
        "job_id": job.get("job_id"),
        "task_count": len(job.get("tasks", [])) if isinstance(job.get("tasks"), list) else 0,
        "dry_run": True,
        "execution_permitted": False,
        "validation_status": "FAIL" if failures else "PASS",
        "failure_records": failures,
        "claim_boundary": "Dry-run plan only; no protected mathematical promotion or execution occurs.",
    }
    payload["audit_hash_sha256"] = stable_hash(payload)
    return payload

def main(argv=None):
    ap=argparse.ArgumentParser()
    ap.add_argument("--job")
    ap.add_argument("--self-test", action="store_true")
    args=ap.parse_args(argv)
    if args.self_test and not args.job:
        job={"job_id":"SELFTEST-BATCH-001","tasks":[{"task_id":"T1","protected_action":False}]}
    elif args.job:
        job=json.loads(Path(args.job).read_text(encoding="utf-8"))
    else:
        raise SystemExit("--job or --self-test required")
    payload=run_job(job)
    if args.self_test:
        payload["self_test_status"]=payload.get("validation_status")
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0 if payload.get("validation_status")=="PASS" else 2
if __name__ == "__main__":
    raise SystemExit(main())
