#!/usr/bin/env python3
"""Strict JSON entrypoint v0.1.0 for the unchanged mathematical engine."""

# Versioned byte-admission dependency; parsed exactly once before semantic admission.
import importlib.util as _strict_import, sys as _strict_sys
from pathlib import Path as _StrictPath
_strict_sys.dont_write_bytecode=True
_strict_spec=_strict_import.spec_from_file_location('supermath_strict_json_v010',_StrictPath(__file__).resolve().parents[3]/'prg/validation/supermath_strict_json_v0.1.0.py')
_strict_module=_strict_import.module_from_spec(_strict_spec)
_strict_spec.loader.exec_module(_strict_module)
strict_loads=_strict_module.loads
strict_read=_strict_module.read

import argparse, json, sys
from pathlib import Path
_engine_spec=_strict_import.spec_from_file_location('supermath_construction_algorithm',Path(__file__).resolve().parents[3]/'prg/engines/cpog_construction/supermath_construction_engine_v0.2.2.py')
_engine=_strict_import.module_from_spec(_engine_spec)
sys.modules[_engine_spec.name]=_engine
_engine_spec.loader.exec_module(_engine)
ConstructionError=_engine.ConstructionError
self_test=_engine.self_test
validate_problem=_engine.validate_problem
construct_candidates=_engine.construct_candidates
ENGINE_ID=_engine.ENGINE_ID
ENGINE_VERSION=_engine.ENGINE_VERSION
stable_hash=_engine.stable_hash
CANDIDATE_SET_FORMAT=_engine.CANDIDATE_SET_FORMAT

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Supermath bounded mathematical construction engine")
    ap.add_argument("--problem")
    ap.add_argument("--out")
    ap.add_argument("--validate-only", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args(argv)
    try:
        if args.self_test and args.problem:raise ConstructionError("--self-test cannot be combined with --problem")
        if args.validate_only and not args.problem:raise ConstructionError("--validate-only requires --problem")
        if args.self_test:
            out = self_test()
        elif args.problem:
            raw = strict_read(Path(args.problem))
            if args.validate_only:
                problem = validate_problem(raw)
                out = {"engine_id": ENGINE_ID, "engine_version": ENGINE_VERSION, "problem_id": problem["problem_id"], "validation_status": "PASS", "problem_hash_sha256": stable_hash(problem)}
                out["audit_hash_sha256"] = stable_hash(out)
            else:
                out = construct_candidates(raw)
        else:
            raise ConstructionError("--problem or --self-test is required")
    except (ConstructionError, OSError, ValueError, RecursionError) as exc:
        out = {"engine_id": ENGINE_ID, "engine_version": ENGINE_VERSION, "validation_status": "FAIL", "failure_code": "ERR_CONSTRUCTION_INPUT", "reason": str(exc)}
        out["audit_hash_sha256"] = stable_hash(out)
    data = json.dumps(out, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(data, encoding="utf-8")
    print(data, end="")
    status = out.get("self_test_status") or out.get("validation_status") or ("PASS" if out.get("format") == CANDIDATE_SET_FORMAT else "FAIL")
    return 0 if status == "PASS" else 2

if __name__ == "__main__":
    raise SystemExit(main())
