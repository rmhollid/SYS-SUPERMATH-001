#!/usr/bin/env python3
"""Batch runner scaffold for STD-SUPERMATH-001 v0.1.0.

Executes no protected mathematical promotions. Current implementation validates
job shape and emits dry-run execution plan only.
"""
from __future__ import annotations
import argparse, json, hashlib
from pathlib import Path

def stable_hash(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

def validate_job(job):
    failures=[]
    if not job.get("job_id"): failures.append("ERR_JOB_ID_MISSING")
    if not isinstance(job.get("tasks"), list): failures.append("ERR_TASKS_NOT_LIST")
    for i,t in enumerate(job.get("tasks", []) if isinstance(job.get("tasks"), list) else []):
        if not t.get("task_id"): failures.append(f"ERR_TASK_{i}_ID_MISSING")
        if t.get("protected_action") and not t.get("math_gov_token_ref"):
            failures.append(f"ERR_TASK_{i}_GOV_TOKEN_MISSING")
    return failures

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--job", required=True)
    ap.add_argument("--dry-run", action="store_true", default=True)
    args=ap.parse_args()
    job=json.loads(Path(args.job).read_text())
    failures=validate_job(job)
    payload={
        "runner_id":"supermath_batch_runner_stub",
        "runner_version":"0.1.0",
        "job_id":job.get("job_id"),
        "task_count":len(job.get("tasks", [])) if isinstance(job.get("tasks"), list) else 0,
        "dry_run": True,
        "execution_permitted": False,
        "validation_status":"FAIL" if failures else "PASS",
        "failure_records": failures,
    }
    payload["audit_hash_sha256"]=stable_hash(payload)
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0 if not failures else 2
if __name__ == "__main__":
    raise SystemExit(main())
