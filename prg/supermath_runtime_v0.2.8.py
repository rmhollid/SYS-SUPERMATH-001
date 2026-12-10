#!/usr/bin/env python3
"""STD-SUPERMATH-001 bounded runtime status surface v0.2.8.

This runtime emits package status and validates safe local record shape only. It
makes no theorem, primality, cryptographic, or proof-completion claims.
"""
from __future__ import annotations
import argparse, hashlib, json
from pathlib import Path

STANDARD_ID = "STD-SUPERMATH-001"
STANDARD_VERSION = "0.2.8"
RUNTIME_ID = "supermath_runtime"
RUNTIME_VERSION = "0.2.8"


def stable_hash(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def package_status(root: Path) -> dict:
    required = [
        "spec/STD-SUPERMATH-001_v0.2.8.txt",
        "spec/root/STD-PRIME-BOUNDARY-001_v0.1.0.txt",
        "spec/governance/STD-MATH-GOV-001_v0.1.0.txt",
        "prg/ci/supermath_ci_runner_v0.2.8.py",
        "manifest/MANIFEST.json",
        "manifest/MANIFEST.sha256",
        "manifest/MANIFEST_FILE_HASHES_v0.2.8.sha256",
    ]
    missing = [rel for rel in required if not (root / rel).exists()]
    payload = {
        "standard_id": STANDARD_ID,
        "standard_version": STANDARD_VERSION,
        "runtime_id": RUNTIME_ID,
        "runtime_version": RUNTIME_VERSION,
        "implemented_surfaces": ["package_status", "record_shape_check"],
        "claim_boundary": "No theorem, primality, cryptographic, or proof-completion claims are made by this runtime.",
        "required_artifact_count": len(required),
        "missing_required_artifacts": missing,
        "validation_status": "PASS" if not missing else "FAIL",
    }
    payload["audit_hash_sha256"] = stable_hash(payload)
    return payload


def record_shape_check(record: dict) -> dict:
    missing = [k for k in ["record_id", "standard_id", "validation_status"] if k not in record]
    payload = {
        "runtime_id": RUNTIME_ID,
        "runtime_version": RUNTIME_VERSION,
        "record_id": record.get("record_id"),
        "missing_required_fields": missing,
        "validation_status": "PASS" if not missing else "FAIL",
        "claim_boundary": "Shape validation only; semantic or theorem validity is not certified.",
    }
    payload["audit_hash_sha256"] = stable_hash(payload)
    return payload


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(Path(__file__).resolve().parents[1]))
    ap.add_argument("--record")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args(argv)
    if args.record:
        payload = record_shape_check(json.loads(Path(args.record).read_text(encoding="utf-8")))
    else:
        payload = package_status(Path(args.root).resolve())
    if args.self_test:
        payload["self_test_status"] = payload.get("validation_status")
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0 if payload.get("validation_status") == "PASS" else 2

if __name__ == "__main__":
    raise SystemExit(main())
