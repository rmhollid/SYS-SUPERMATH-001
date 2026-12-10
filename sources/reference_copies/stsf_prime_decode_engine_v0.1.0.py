#!/usr/bin/env python3
"""
stsf_prime_decode_engine_v0.1.0.py
Companion runtime for STD-PRIME-DECODE-ENGINE-001_v0.1.0.

Purpose:
    Decode integers into prime-candidate evidence records, preserve unresolved
    candidates behind a Boundary gate, and deterministically verify primality
    before classifying any integer as VALIDATED_PRIME.

Scope:
    Dependency-free research/runtime prototype. JSON output by default.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

STANDARD_ID = "STD-PRIME-DECODE-ENGINE-001"
STANDARD_VERSION = "0.1.0"
RUNTIME_ID = "stsf_prime_decode_engine"
RUNTIME_VERSION = "0.1.0"
VERIFIER_PROFILE = "DETERMINISTIC_MR_64_PLUS_SMALL_PRIME_TRIAL"

SMALL_PRIMES = [2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37]
MR64_BASES = [2, 3, 5, 7, 11, 13, 17]
MAX_DETERMINISTIC_MR64 = 341_550_071_728_321  # valid for bases above
DEFAULT_WINDOW = 256
MAX_WINDOW = 1_000_000


@dataclass
class DecodedUnit:
    unit_id: str
    unit_type: str
    value: int
    features: Dict[str, Any]
    boundary_state: str
    validation_status: str
    classification: str
    evidence: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    candidate_score: float = 0.0


@dataclass
class ValidationRecord:
    value: int
    verifier_profile: str
    classification: str
    validation_status: str
    evidence: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


@dataclass
class PrimeEngineRunRecord:
    standard_id: str
    standard_version: str
    runtime_id: str
    runtime_version: str
    input: Dict[str, Any]
    decoded_units: List[Dict[str, Any]] = field(default_factory=list)
    candidate_ranking: List[Dict[str, Any]] = field(default_factory=list)
    selected_candidate: Optional[int] = None
    validation_record: Optional[Dict[str, Any]] = None
    warnings: List[str] = field(default_factory=list)
    audit: Dict[str, Any] = field(default_factory=dict)


def stable_hash(obj: Any) -> str:
    payload = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def residue_signature(n: int, primes: List[int] = SMALL_PRIMES) -> Dict[str, int]:
    return {str(p): n % p for p in primes}


def small_prime_divisor(n: int, primes: List[int] = SMALL_PRIMES) -> Optional[int]:
    for p in primes:
        if n == p:
            return None
        if n % p == 0:
            return p
    return None


def deterministic_miller_rabin_64(n: int) -> bool:
    if n < 2:
        return False
    for p in SMALL_PRIMES:
        if n == p:
            return True
        if n % p == 0:
            return False

    # n - 1 = d * 2^s
    d = n - 1
    s = 0
    while d % 2 == 0:
        s += 1
        d //= 2

    def check_base(a: int) -> bool:
        if a % n == 0:
            return True
        x = pow(a, d, n)
        if x == 1 or x == n - 1:
            return True
        for _ in range(s - 1):
            x = pow(x, 2, n)
            if x == n - 1:
                return True
        return False

    return all(check_base(a) for a in MR64_BASES)


def is_prime(n: int) -> ValidationRecord:
    evidence: List[str] = []
    warnings: List[str] = []

    if not isinstance(n, int):
        return ValidationRecord(n, VERIFIER_PROFILE, "INVALID_INPUT", "INVALID", warnings=["value is not an integer"])

    if n < 2:
        return ValidationRecord(n, VERIFIER_PROFILE, "VALIDATED_COMPOSITE", "VALIDATED", ["integer less than 2 is not prime"])

    div = small_prime_divisor(n)
    if div is not None:
        return ValidationRecord(n, VERIFIER_PROFILE, "VALIDATED_COMPOSITE", "VALIDATED", [f"divisible by small prime {div}"])

    if n in SMALL_PRIMES:
        return ValidationRecord(n, VERIFIER_PROFILE, "VALIDATED_PRIME", "VALIDATED", ["value is in small-prime base"])

    if n <= MAX_DETERMINISTIC_MR64:
        evidence.append("no small-prime divisor in active base")
        if deterministic_miller_rabin_64(n):
            evidence.append("passed deterministic Miller-Rabin profile for declared bound")
            return ValidationRecord(n, VERIFIER_PROFILE, "VALIDATED_PRIME", "VALIDATED", evidence)
        evidence.append("failed deterministic Miller-Rabin profile")
        return ValidationRecord(n, VERIFIER_PROFILE, "VALIDATED_COMPOSITE", "VALIDATED", evidence)

    # Conservative fallback: trial division up to sqrt for moderately sized values.
    # This is deterministic but may be slow for very large n; callers should keep windows bounded.
    limit = math.isqrt(n)
    if limit <= 5_000_000:
        evidence.append("no small-prime divisor in active base")
        candidate = 39
        # Check odd divisors not already covered. Simple deterministic fallback.
        d = 41
        while d <= limit:
            if n % d == 0:
                evidence.append(f"divisible by trial divisor {d}")
                return ValidationRecord(n, VERIFIER_PROFILE, "VALIDATED_COMPOSITE", "VALIDATED", evidence)
            d += 2
        evidence.append("trial division completed to integer square root")
        return ValidationRecord(n, VERIFIER_PROFILE, "VALIDATED_PRIME", "VALIDATED", evidence)

    warnings.append("VERIFIER_BOUNDARY: value exceeds current deterministic practical fallback")
    return ValidationRecord(n, VERIFIER_PROFILE, "BOUNDARY_UNRESOLVED", "UNVERIFIED", evidence, warnings)


def candidate_score(n: int, origin: Optional[int] = None) -> float:
    if n < 2:
        return -1000.0
    div = small_prime_divisor(n)
    if div is not None:
        return -100.0
    score = 0.0
    if n % 2 == 1 or n == 2:
        score += 10.0
    score += 20.0  # wheel survival
    if origin is not None and n > origin:
        score += 1.0 / max(1, n - origin)
    if n > 2:
        # Larger x has lower average density; keep as interpretive feature only.
        score += 1.0 / max(1.0, math.log(n))
    return round(score, 12)


def decode_integer(n: int, origin: Optional[int] = None) -> DecodedUnit:
    features: Dict[str, Any] = {
        "is_integer": isinstance(n, int),
        "greater_than_one": isinstance(n, int) and n > 1,
        "parity": "even" if isinstance(n, int) and n % 2 == 0 else "odd",
        "residue_signature": residue_signature(n) if isinstance(n, int) else {},
        "small_prime_divisor": small_prime_divisor(n) if isinstance(n, int) else None,
        "wheel_survived": False,
        "distance_from_origin": None if origin is None or not isinstance(n, int) else n - origin,
    }
    evidence: List[str] = []
    warnings: List[str] = []

    if not isinstance(n, int):
        return DecodedUnit("invalid", "invalid_input", n, features, "BOUNDARY_REJECTED", "INVALID", "INVALID_INPUT", warnings=["not an integer"])

    if n < 2:
        evidence.append("integer less than 2 is classified composite by definition")
        return DecodedUnit(f"integer-{n}", "integer", n, features, "VALIDATED_DOMAIN", "VALIDATED", "VALIDATED_COMPOSITE", evidence)

    div = features["small_prime_divisor"]
    if div is not None:
        evidence.append(f"divisible by small prime {div}")
        return DecodedUnit(f"candidate-{n}", "integer_prime_candidate", n, features, "VALIDATED_DOMAIN", "VALIDATED", "VALIDATED_COMPOSITE", evidence)

    features["wheel_survived"] = True
    evidence.append("survived active small-prime residue filter")
    return DecodedUnit(
        unit_id=f"candidate-{n}",
        unit_type="integer_prime_candidate",
        value=n,
        features=features,
        boundary_state="BOUNDARY_UNRESOLVED",
        validation_status="UNVERIFIED",
        classification="PRIME_CANDIDATE",
        evidence=evidence,
        warnings=warnings,
        candidate_score=candidate_score(n, origin),
    )


def rank_candidates(start: int, window: int = DEFAULT_WINDOW) -> List[DecodedUnit]:
    if window < 1:
        raise ValueError("window must be >= 1")
    if window > MAX_WINDOW:
        raise ValueError(f"window exceeds MAX_WINDOW={MAX_WINDOW}")
    units = [decode_integer(n, start) for n in range(start + 1, start + window + 1)]
    candidates = [u for u in units if u.classification == "PRIME_CANDIDATE"]
    candidates.sort(key=lambda u: (-u.candidate_score, u.value))
    return candidates


def next_prime(start: int, window: int = DEFAULT_WINDOW) -> PrimeEngineRunRecord:
    warnings: List[str] = []
    if not isinstance(start, int):
        raise ValueError("start must be an integer")
    if window < 1:
        raise ValueError("window must be >= 1")
    if window > MAX_WINDOW:
        raise ValueError(f"window exceeds MAX_WINDOW={MAX_WINDOW}")

    decoded: List[DecodedUnit] = []
    selected: Optional[int] = None
    validation: Optional[ValidationRecord] = None

    # Numeric order preserves next-prime semantics. Ranking is emitted separately.
    for n in range(start + 1, start + window + 1):
        unit = decode_integer(n, start)
        decoded.append(unit)
        if unit.classification != "PRIME_CANDIDATE":
            continue
        vr = is_prime(n)
        if vr.classification == "VALIDATED_PRIME":
            selected = n
            validation = vr
            break
        if vr.classification == "BOUNDARY_UNRESOLVED":
            warnings.extend(vr.warnings)

    if selected is None:
        warnings.append("EMPTY_RESULT: no verified prime found inside declared window")

    ranked = rank_candidates(start, window)
    record = PrimeEngineRunRecord(
        standard_id=STANDARD_ID,
        standard_version=STANDARD_VERSION,
        runtime_id=RUNTIME_ID,
        runtime_version=RUNTIME_VERSION,
        input={"operation": "next_prime", "start": start, "window": window},
        decoded_units=[asdict(u) for u in decoded],
        candidate_ranking=[{"value": u.value, "candidate_score": u.candidate_score, "boundary_state": u.boundary_state} for u in ranked[:50]],
        selected_candidate=selected,
        validation_record=asdict(validation) if validation else None,
        warnings=warnings,
    )
    body = asdict(record)
    body["audit"] = {
        "boundary_rule": "No candidate is classified VALIDATED_PRIME without verifier evidence.",
        "verifier_profile": VERIFIER_PROFILE,
        "record_hash_sha256": stable_hash({k: v for k, v in body.items() if k != "audit"}),
    }
    return PrimeEngineRunRecord(**body)


def self_test() -> Dict[str, Any]:
    expected_next = {0: 2, 1: 2, 2: 3, 10: 11, 100: 101, 1000: 1009}
    expected_verify = {2: "VALIDATED_PRIME", 4: "VALIDATED_COMPOSITE", 101: "VALIDATED_PRIME", 221: "VALIDATED_COMPOSITE"}
    results: List[Dict[str, Any]] = []
    ok = True

    for start, expected in expected_next.items():
        rec = next_prime(start, 128)
        got = rec.selected_candidate
        passed = got == expected
        ok = ok and passed
        results.append({"case": f"next_prime({start})", "expected": expected, "got": got, "passed": passed})

    for n, expected in expected_verify.items():
        vr = is_prime(n)
        got = vr.classification
        passed = got == expected
        ok = ok and passed
        results.append({"case": f"verify_prime({n})", "expected": expected, "got": got, "passed": passed})

    payload = {
        "standard_id": STANDARD_ID,
        "standard_version": STANDARD_VERSION,
        "runtime_id": RUNTIME_ID,
        "runtime_version": RUNTIME_VERSION,
        "self_test_status": "PASS" if ok else "FAIL",
        "results": results,
    }
    payload["audit_hash_sha256"] = stable_hash(payload)
    return payload


def emit(obj: Any) -> None:
    if hasattr(obj, "__dataclass_fields__"):
        obj = asdict(obj)
    print(json.dumps(obj, indent=2, sort_keys=True))


def parse_args(argv: List[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="STSF Prime Decode Boundary Engine v0.1.0")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--next-after", type=int, help="find the next verified prime after this integer")
    group.add_argument("--decode", type=int, help="decode one integer into a Boundary-governed candidate record")
    group.add_argument("--verify", type=int, help="deterministically verify one integer")
    group.add_argument("--rank-after", type=int, help="rank candidates after this integer inside the search window")
    group.add_argument("--self-test", action="store_true", help="run built-in validation cases")
    parser.add_argument("--window", type=int, default=DEFAULT_WINDOW, help=f"finite search window; default {DEFAULT_WINDOW}; max {MAX_WINDOW}")
    return parser.parse_args(argv)


def main(argv: List[str]) -> int:
    args = parse_args(argv)
    try:
        if args.self_test:
            emit(self_test())
        elif args.decode is not None:
            emit(decode_integer(args.decode))
        elif args.verify is not None:
            emit(is_prime(args.verify))
        elif args.rank_after is not None:
            emit([asdict(u) for u in rank_candidates(args.rank_after, args.window)])
        elif args.next_after is not None:
            emit(next_prime(args.next_after, args.window))
        return 0
    except Exception as exc:  # controlled CLI failure surface
        error = {
            "standard_id": STANDARD_ID,
            "runtime_id": RUNTIME_ID,
            "classification": "RUNTIME_ERROR",
            "validation_status": "INVALID",
            "error": str(exc),
        }
        emit(error)
        return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
