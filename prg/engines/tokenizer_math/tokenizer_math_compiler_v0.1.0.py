#!/usr/bin/env python3
"""Deterministic proposal-only tokenizer mathematics compiler.

Consumes a closed tokenizer request and the existing Supermath construction
engine, then emits complete mathematical blueprints. Generated formulas are
inert records. The compiler does not train a tokenizer, evaluate a corpus, or
certify optimality.
"""
from __future__ import annotations
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys
from typing import Any

sys.dont_write_bytecode = True

COMPILER_ID = "supermath_tokenizer_math_compiler"
COMPILER_VERSION = "0.1.0"
REQUEST_FORMAT = "supermath-tokenizer-request/v1"
BLUEPRINT_SET_FORMAT = "supermath-tokenizer-blueprint-set/v1"
ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{0,127}$")
TOP_FIELDS = frozenset({"format", "request_id", "problem", "settings", "governance"})
SETTING_FIELDS = frozenset({
    "base_alphabet", "max_span_bytes", "vocabulary_limit", "reserved_token_count",
    "context_window_bytes", "normalization_policy", "segmentation_profile",
    "tie_break_policy", "lineage_policy", "update_policy"
})
GOV_FIELDS = frozenset({"protected_action", "theorem_claim", "external_execution", "training_execution"})

class TokenizerMathError(ValueError):
    pass

def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")

def stable_hash(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()

def closed(obj: dict, allowed: frozenset[str], scope: str) -> None:
    extra = sorted(set(obj) - allowed)
    if extra:
        raise TokenizerMathError(f"{scope} contains unsupported fields: {extra}")

def text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip() or "\x00" in value:
        raise TokenizerMathError(f"{field} must be non-empty UTF-8 text")
    value.encode("utf-8", "strict")
    return value.strip()

def ident(value: Any, field: str) -> str:
    value = text(value, field)
    if not ID_RE.fullmatch(value):
        raise TokenizerMathError(f"{field} is not a valid identifier")
    return value

def integer(value: Any, field: str, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise TokenizerMathError(f"{field} must be an integer in [{minimum}, {maximum}]")
    return value

def load_construction_engine(root: Path):
    path = root / "prg/engines/cpog_construction/supermath_construction_engine_v0.1.0.py"
    if not path.is_file():
        raise TokenizerMathError(f"construction engine missing: {path}")
    spec = importlib.util.spec_from_file_location("supermath_construction_engine", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module

def validate_request(raw: Any, root: Path) -> dict:
    if not isinstance(raw, dict):
        raise TokenizerMathError("request must be an object")
    closed(raw, TOP_FIELDS, "request")
    if raw.get("format") != REQUEST_FORMAT:
        raise TokenizerMathError(f"format must be {REQUEST_FORMAT}")
    request_id = ident(raw.get("request_id"), "request_id")
    engine = load_construction_engine(root)
    problem = engine.validate_problem(raw.get("problem"))
    settings = raw.get("settings")
    if not isinstance(settings, dict):
        raise TokenizerMathError("settings must be an object")
    closed(settings, SETTING_FIELDS, "settings")
    base_alphabet = settings.get("base_alphabet")
    if base_alphabet != "utf8_bytes":
        raise TokenizerMathError("base_alphabet must be utf8_bytes")
    max_span = integer(settings.get("max_span_bytes"), "settings.max_span_bytes", 2, 64)
    vocab_limit = integer(settings.get("vocabulary_limit"), "settings.vocabulary_limit", 512, 1_000_000)
    reserved = integer(settings.get("reserved_token_count"), "settings.reserved_token_count", 0, 4096)
    context = integer(settings.get("context_window_bytes"), "settings.context_window_bytes", 2, 8192)
    if max_span > context:
        raise TokenizerMathError("max_span_bytes cannot exceed context_window_bytes")
    if vocab_limit <= reserved + 256:
        raise TokenizerMathError("vocabulary_limit must exceed reserved_token_count + 256 byte tokens")
    enums = {
        "normalization_policy": "raw_utf8_bytes",
        "segmentation_profile": "dynamic_programming",
        "tie_break_policy": "anchor_length_bytes",
        "lineage_policy": "content_addressed",
        "update_policy": "append_retire",
    }
    normalized_settings = {
        "base_alphabet": base_alphabet,
        "max_span_bytes": max_span,
        "vocabulary_limit": vocab_limit,
        "reserved_token_count": reserved,
        "context_window_bytes": context,
    }
    for field, expected in enums.items():
        if settings.get(field) != expected:
            raise TokenizerMathError(f"settings.{field} must be {expected}")
        normalized_settings[field] = expected
    governance = raw.get("governance", {})
    if not isinstance(governance, dict):
        raise TokenizerMathError("governance must be an object")
    closed(governance, GOV_FIELDS, "governance")
    normalized_governance = {k: bool(governance.get(k, False)) for k in sorted(GOV_FIELDS)}
    prohibited = [k for k, v in normalized_governance.items() if v]
    if prohibited:
        raise TokenizerMathError(f"proposal compiler prohibits enabled governance actions: {prohibited}")
    return {
        "format": REQUEST_FORMAT,
        "request_id": request_id,
        "problem": problem,
        "settings": normalized_settings,
        "governance": normalized_governance,
    }

def profile_order(candidate: dict) -> dict:
    profile = candidate["profile"]
    anchor = "ascending anchor_sha256(s), then ascending byte_length(s), then ascending bytes_hex(s)"
    if profile in {"weighted_sum", "gated_weighted_sum", "robust_floor"}:
        lhs = candidate["objective"].split("=")[0].strip().replace("(x)", "(s)")
        primary = f"descending {lhs}"
    elif profile == "lexicographic":
        primary = "candidate-declared lexicographic measure tuple"
    elif profile == "pareto":
        primary = "ascending Pareto frontier layer, then declared measure-priority tuple"
    else:
        raise TokenizerMathError(f"unsupported candidate profile: {profile}")
    return {
        "primary": primary,
        "tie_break": anchor,
        "total_order": primary + "; " + anchor,
    }

def mathematical_objects(request: dict, candidate: dict) -> list[dict]:
    s = request["settings"]
    hard = [c["id"] for c in candidate["hard_constraints"]]
    hard_gate = " * ".join(f"I[{name}(span)]" for name in hard) or "1"
    promoted_capacity = s["vocabulary_limit"] - s["reserved_token_count"] - 256
    order = profile_order(candidate)
    objective = candidate["objective"].replace("(x)", "(span)")
    return [
        {
            "object_id": "BASE_ALPHABET",
            "symbol": "B0",
            "definition": "B0 = {byte(v) | v in {0,...,255}}",
            "operational_meaning": "Every input is represented by raw UTF-8 bytes before any promoted token is considered.",
        },
        {
            "object_id": "CANDIDATE_SPAN_SET",
            "symbol": "S_L(C)",
            "definition": f"S_L(C) = {{C[i:j] | 0 <= i < j <= |C| and 2 <= j-i <= {s['max_span_bytes']}}}",
            "operational_meaning": "Enumerate contiguous byte spans up to the declared maximum length; single bytes remain in B0.",
        },
        {
            "object_id": "EVIDENCE_VECTOR",
            "symbol": "e(span)",
            "definition": "e(span) = <" + ", ".join(m["id"] + "(span)" for m in request["problem"]["measures"]) + ">",
            "operational_meaning": "Bind each candidate span to externally measured normalized evidence without claiming the measurements in advance.",
        },
        {
            "object_id": "FEASIBILITY_GATE",
            "symbol": "F(span)",
            "definition": f"F(span) = I[2 <= |span| <= {s['max_span_bytes']}] * ({hard_gate})",
            "operational_meaning": "Only spans satisfying all hard constraints can enter promotion order.",
        },
        {
            "object_id": "PROMOTION_FUNCTION",
            "symbol": "Phi_p(span)",
            "definition": objective,
            "operational_meaning": "Use the source Supermath candidate profile as the span-promotion relation.",
        },
        {
            "object_id": "PROMOTION_ORDER",
            "symbol": "prec_p",
            "definition": order["total_order"],
            "operational_meaning": "Convert the profile relation into a deterministic total order after measurements are supplied.",
        },
        {
            "object_id": "VOCABULARY_CONSTRUCTION",
            "symbol": "V_p",
            "definition": f"V_p = R_reserved union B0 union First_{promoted_capacity}(sort({{span in S_L(C) | F(span)=1}}, prec_p))",
            "operational_meaning": f"Reserve {s['reserved_token_count']} IDs, retain all 256 byte tokens, and promote at most {promoted_capacity} spans.",
        },
        {
            "object_id": "SEMANTIC_ANCHOR",
            "symbol": "anchor(span)",
            "definition": "anchor(span) = SHA256('STSF_TOKEN_V1' || byte_length(span) || bytes(span) || normalization_policy || sorted(parent_anchors))",
            "operational_meaning": "Preserve stable token lineage independently of runtime token ID assignment.",
        },
        {
            "object_id": "TOKEN_ID_ASSIGNMENT",
            "symbol": "id_p(token)",
            "definition": "reserved IDs first; byte IDs follow in byte-value order; promoted IDs follow prec_p; retired IDs are never reused",
            "operational_meaning": "Assign compact runtime IDs deterministically while semantic anchors remain stable.",
        },
        {
            "object_id": "SEGMENTATION_RECURRENCE",
            "symbol": "DP_p(i)",
            "definition": "DP_p(0)=(0,0,[]); DP_p(i)=lexmin_{t in V_p, t suffix-matches C[0:i]}(DP_p(i-|t|)+(1,rank_p(t),[anchor(t)]))",
            "operational_meaning": "Find a deterministic valid segmentation by minimizing token count, then promotion rank, then anchor sequence.",
        },
        {
            "object_id": "EXACT_DECODE",
            "symbol": "decode(ids)",
            "definition": "decode([id_1,...,id_n]) = bytes(token(id_1)) || ... || bytes(token(id_n))",
            "operational_meaning": "Concatenate stored token byte payloads exactly; UTF-8 interpretation occurs only after byte reconstruction.",
        },
        {
            "object_id": "VOCABULARY_EVOLUTION",
            "symbol": "V_{k+1}",
            "definition": "V_{k+1}=R_reserved union B0 union Keep_k union Add_k; retired anchors remain in lineage registry and numeric IDs are not reused",
            "operational_meaning": "Permit bounded vocabulary updates without silently changing token identity or historical decode records.",
        },
    ]

def compile_blueprints(raw: Any, root: Path) -> dict:
    request = validate_request(raw, root)
    engine = load_construction_engine(root)
    candidate_set = engine.construct_candidates(request["problem"])
    blueprints = []
    for index, candidate in enumerate(candidate_set["candidates"], start=1):
        objects = mathematical_objects(request, candidate)
        payload = {
            "request_hash_sha256": stable_hash(request),
            "candidate_hash_sha256": candidate["candidate_hash_sha256"],
            "profile": candidate["profile"],
            "settings": request["settings"],
            "mathematical_objects": objects,
            "invariants": [
                "Every byte value 0..255 has a permanent base token.",
                "decode(encode(bytes)) returns the identical byte sequence when the emitted vocabulary record is retained.",
                "No promoted span can replace or remove a byte token.",
                "Identical request, problem, measurements, and corpus order produce identical anchors, ordering, and blueprints.",
                "Runtime token IDs are operational labels; semantic anchors carry lineage identity.",
                "Generated mathematics remains PROPOSAL_ONLY until corpus measurements and validation evidence exist.",
            ],
            "algorithm_steps": [
                "Convert source text to raw UTF-8 bytes without pre-tokenization normalization.",
                "Enumerate bounded contiguous spans and collect declared measurements.",
                "Reject spans that fail any hard constraint.",
                "Order feasible spans using the source construction profile and deterministic tie-break.",
                "Construct the bounded vocabulary while retaining all byte tokens.",
                "Assign content-addressed semantic anchors and deterministic runtime IDs.",
                "Encode by dynamic programming over vocabulary matches.",
                "Decode by exact concatenation of stored token byte payloads.",
                "Record vocabulary additions, retention, retirement, parent anchors, and non-reused IDs.",
            ],
            "complexity_bounds": {
                "span_enumeration": f"O(n*{request['settings']['max_span_bytes']}) candidate observations for corpus byte length n before deduplication",
                "vocabulary_ordering": "O(M log M) for M distinct feasible spans under a total-order profile",
                "segmentation": f"O(n*{request['settings']['max_span_bytes']}) match probes with a bounded prefix index",
                "decode": "O(n) in reconstructed byte length",
            },
            "measurement_requirements": [
                {
                    "measure_id": m["id"],
                    "direction": m["direction"],
                    "normalization": m["normalization"],
                    "status": "EXTERNAL_MEASUREMENT_REQUIRED",
                }
                for m in request["problem"]["measures"]
            ],
            "validation_boundary": {
                "structural_compilation": "PASS",
                "corpus_measurement": "NOT_PERFORMED",
                "numeric_evaluation": "NOT_PERFORMED",
                "tokenizer_training": "NOT_PERFORMED",
                "optimality": "NOT_CLAIMED",
                "theorem_status": "NOT_CLAIMED",
                "status": "PROPOSAL_ONLY",
            },
        }
        digest = stable_hash(payload)
        payload["blueprint_id"] = f"TOK-BP-{index:02d}-{digest[:12].upper()}"
        payload["blueprint_hash_sha256"] = stable_hash(payload)
        blueprints.append(payload)
    core = {
        "format": BLUEPRINT_SET_FORMAT,
        "compiler_id": COMPILER_ID,
        "compiler_version": COMPILER_VERSION,
        "request_id": request["request_id"],
        "request_hash_sha256": stable_hash(request),
        "source_problem_id": request["problem"]["problem_id"],
        "source_problem_hash_sha256": candidate_set["problem_hash_sha256"],
        "source_candidate_set_hash_sha256": stable_hash(candidate_set),
        "settings": request["settings"],
        "blueprint_count": len(blueprints),
        "blueprints": blueprints,
        "claim_boundary": "The compiler emits deterministic tokenizer mathematics. It does not measure a corpus, train a tokenizer, select a winning blueprint, or certify optimality.",
        "status": "PROPOSAL_ONLY",
    }
    core["blueprint_set_hash_sha256"] = stable_hash(core)
    return core

def sample_request() -> dict:
    return {
        "format": REQUEST_FORMAT,
        "request_id": "STSF-TOKENIZER-BLUEPRINT-001",
        "problem": {
            "format": "supermath-problem/v1",
            "problem_id": "STSF-TOKENIZER-MATH-001",
            "domain": "reversible hierarchical tokenization",
            "goal": "Construct candidate token-promotion objectives that improve compression and structural stability while preserving exact byte reconstruction and semantic lineage.",
            "primitives": ["utf8_byte", "unicode_codepoint", "candidate_span", "context_window", "semantic_anchor"],
            "measures": [
                {"id":"frequency","description":"Observed corpus frequency","direction":"maximize","weight":2,"priority":1,"normalization":"unit_interval"},
                {"id":"compression_gain","description":"Bytes or symbols saved by promotion","direction":"maximize","weight":3,"priority":2,"normalization":"unit_interval"},
                {"id":"boundary_stability","description":"Persistence of the candidate boundary across contexts","direction":"maximize","weight":2,"priority":3,"normalization":"unit_interval"},
                {"id":"semantic_continuity","description":"Lineage stability under vocabulary evolution","direction":"maximize","weight":2,"priority":4,"normalization":"unit_interval"},
                {"id":"reconstruction_error","description":"Observed exact-decoding error rate","direction":"minimize","weight":5,"priority":0,"normalization":"unit_interval"},
                {"id":"ambiguity_cost","description":"Contextual ambiguity introduced by promotion","direction":"minimize","weight":1,"priority":5,"normalization":"unit_interval"},
            ],
            "constraints": [
                {"id":"exact_decode","statement":"Every encoded sequence reconstructs the original UTF-8 byte sequence exactly.","kind":"hard"},
                {"id":"finite_vocabulary","statement":"Vocabulary size remains within the declared training bound.","kind":"hard"},
                {"id":"deterministic_replay","statement":"Identical corpus and settings produce identical vocabulary lineage.","kind":"hard"},
                {"id":"training_cost","statement":"Prefer candidates with lower measured training cost.","kind":"soft","penalty_weight":1},
            ],
            "assumptions": ["All measures are normalized before candidate evaluation.", "Proposal generation does not establish semantic truth."],
            "candidate_limit": 5,
            "profiles": ["weighted_sum", "gated_weighted_sum", "lexicographic", "pareto", "robust_floor"],
            "governance": {"protected_action":False,"theorem_claim":False,"external_execution":False},
        },
        "settings": {
            "base_alphabet":"utf8_bytes",
            "max_span_bytes":16,
            "vocabulary_limit":32768,
            "reserved_token_count":16,
            "context_window_bytes":64,
            "normalization_policy":"raw_utf8_bytes",
            "segmentation_profile":"dynamic_programming",
            "tie_break_policy":"anchor_length_bytes",
            "lineage_policy":"content_addressed",
            "update_policy":"append_retire",
        },
        "governance": {"protected_action":False,"theorem_claim":False,"external_execution":False,"training_execution":False},
    }

def self_test(root: Path) -> dict:
    checks = []
    req = sample_request()
    a = compile_blueprints(req, root)
    b = compile_blueprints(req, root)
    checks.append({"check_id":"TOK-MATH-DETERMINISTIC-REPLAY","status":"PASS" if a == b else "FAIL"})
    checks.append({"check_id":"TOK-MATH-FIVE-BLUEPRINTS","status":"PASS" if a.get("blueprint_count") == 5 else "FAIL"})
    hashes = [x["blueprint_hash_sha256"] for x in a.get("blueprints", [])]
    checks.append({"check_id":"TOK-MATH-UNIQUE-HASHES","status":"PASS" if len(hashes) == len(set(hashes)) == 5 else "FAIL"})
    object_counts = [len(x.get("mathematical_objects", [])) for x in a.get("blueprints", [])]
    checks.append({"check_id":"TOK-MATH-COMPLETE-OBJECT-SET","status":"PASS" if object_counts == [12]*5 else "FAIL", "object_counts":object_counts})
    exact = all(any(o["object_id"] == "EXACT_DECODE" for o in x["mathematical_objects"]) for x in a.get("blueprints", []))
    checks.append({"check_id":"TOK-MATH-EXACT-DECODE-PRESENT","status":"PASS" if exact else "FAIL"})
    invalid = json.loads(json.dumps(req))
    invalid["settings"]["vocabulary_limit"] = 272
    rejected = False
    try:
        compile_blueprints(invalid, root)
    except TokenizerMathError:
        rejected = True
    checks.append({"check_id":"TOK-MATH-INVALID-CAPACITY-REJECTED","status":"PASS" if rejected else "FAIL"})
    prohibited = json.loads(json.dumps(req))
    prohibited["governance"]["training_execution"] = True
    rejected = False
    try:
        compile_blueprints(prohibited, root)
    except TokenizerMathError:
        rejected = True
    checks.append({"check_id":"TOK-MATH-TRAINING-EXECUTION-REJECTED","status":"PASS" if rejected else "FAIL"})
    status = "PASS" if all(c["status"] == "PASS" for c in checks) else "FAIL"
    out = {"compiler_id":COMPILER_ID,"compiler_version":COMPILER_VERSION,"self_test_status":status,"checks":checks}
    out["audit_hash_sha256"] = stable_hash(out)
    return out

def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[3]))
    parser.add_argument("--request")
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--out")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    try:
        if args.self_test:
            out = self_test(root)
        elif args.request:
            raw = json.loads(Path(args.request).read_text(encoding="utf-8"))
            out = validate_request(raw, root) if args.validate_only else compile_blueprints(raw, root)
        else:
            raise TokenizerMathError("--request or --self-test is required")
    except Exception as exc:
        out = {"compiler_id":COMPILER_ID,"compiler_version":COMPILER_VERSION,"validation_status":"FAIL","failure_code":"ERR_TOKENIZER_MATH","reason":str(exc)}
        out["audit_hash_sha256"] = stable_hash(out)
    data = json.dumps(out, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    if args.out:
        Path(args.out).write_text(data, encoding="utf-8")
    print(data, end="")
    status = out.get("self_test_status") or out.get("validation_status") or ("PASS" if out.get("format") == BLUEPRINT_SET_FORMAT else "FAIL")
    return 0 if status == "PASS" else 2

if __name__ == "__main__":
    raise SystemExit(main())
