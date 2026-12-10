#!/usr/bin/env python3
"""Deterministic bounded tokenizer corpus evaluator.

The evaluator consumes an embedded UTF-8 corpus and a validated tokenizer
mathematics request. It compiles the five blueprint profiles, measures bounded
span evidence, constructs one evaluation vocabulary per profile, verifies exact
decode, and emits a comparative report. Results are evaluation evidence only.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import re
import sys
from typing import Any

sys.dont_write_bytecode = True

EVALUATOR_ID = "supermath_tokenizer_corpus_evaluator"
EVALUATOR_VERSION = "0.1.0"
REQUEST_FORMAT = "supermath-tokenizer-evaluation-request/v1"
REPORT_FORMAT = "supermath-tokenizer-evaluation-report/v1"
ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{0,127}$")
TOP_FIELDS = frozenset({"format", "evaluation_id", "tokenizer_request", "corpus", "settings", "governance"})
CORPUS_FIELDS = frozenset({"corpus_id", "encoding", "ordering", "representativeness_claim", "documents"})
DOCUMENT_FIELDS = frozenset({"document_id", "text"})
SETTING_FIELDS = frozenset({"min_occurrences", "promotion_limit", "max_candidate_spans", "max_corpus_bytes", "context_width", "evaluation_profile"})
GOV_FIELDS = frozenset({"external_corpus", "production_promotion", "optimality_claim", "theorem_claim"})


class TokenizerEvaluationError(ValueError):
    pass


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def stable_hash(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def closed(obj: dict, allowed: frozenset[str], scope: str) -> None:
    extra = sorted(set(obj) - allowed)
    if extra:
        raise TokenizerEvaluationError(f"{scope} contains unsupported fields: {extra}")


def text(value: Any, field: str, allow_empty: bool = False) -> str:
    if not isinstance(value, str) or (not allow_empty and not value.strip()):
        raise TokenizerEvaluationError(f"{field} must be {'UTF-8 text' if allow_empty else 'non-empty UTF-8 text'}")
    value.encode("utf-8", "strict")
    return value if allow_empty else value.strip()


def ident(value: Any, field: str) -> str:
    value = text(value, field)
    if not ID_RE.fullmatch(value):
        raise TokenizerEvaluationError(f"{field} is not a valid identifier")
    return value


def integer(value: Any, field: str, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise TokenizerEvaluationError(f"{field} must be an integer in [{minimum}, {maximum}]")
    return value


def load_module(path: Path, name: str):
    if not path.is_file():
        raise TokenizerEvaluationError(f"required package module missing: {path}")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def load_tokenizer_compiler(root: Path):
    return load_module(root / "prg/engines/tokenizer_math/tokenizer_math_compiler_v0.1.0.py", "supermath_tokenizer_math_compiler")


def validate_request(raw: Any, root: Path) -> dict:
    if not isinstance(raw, dict):
        raise TokenizerEvaluationError("evaluation request must be an object")
    closed(raw, TOP_FIELDS, "evaluation request")
    if raw.get("format") != REQUEST_FORMAT:
        raise TokenizerEvaluationError(f"format must be {REQUEST_FORMAT}")
    evaluation_id = ident(raw.get("evaluation_id"), "evaluation_id")
    compiler = load_tokenizer_compiler(root)
    tokenizer_request = compiler.validate_request(raw.get("tokenizer_request"), root)

    corpus = raw.get("corpus")
    if not isinstance(corpus, dict):
        raise TokenizerEvaluationError("corpus must be an object")
    closed(corpus, CORPUS_FIELDS, "corpus")
    corpus_id = ident(corpus.get("corpus_id"), "corpus.corpus_id")
    if corpus.get("encoding") != "utf-8":
        raise TokenizerEvaluationError("corpus.encoding must be utf-8")
    if corpus.get("ordering") != "listed":
        raise TokenizerEvaluationError("corpus.ordering must be listed")
    if corpus.get("representativeness_claim") is not False:
        raise TokenizerEvaluationError("corpus.representativeness_claim must be false")
    documents = corpus.get("documents")
    if not isinstance(documents, list) or not 1 <= len(documents) <= 256:
        raise TokenizerEvaluationError("corpus.documents must contain 1..256 documents")
    normalized_docs = []
    seen_ids = set()
    total_bytes = 0
    for index, document in enumerate(documents):
        if not isinstance(document, dict):
            raise TokenizerEvaluationError(f"corpus.documents[{index}] must be an object")
        closed(document, DOCUMENT_FIELDS, f"corpus.documents[{index}]")
        document_id = ident(document.get("document_id"), f"corpus.documents[{index}].document_id")
        if document_id in seen_ids:
            raise TokenizerEvaluationError(f"duplicate document_id: {document_id}")
        seen_ids.add(document_id)
        body = text(document.get("text"), f"corpus.documents[{index}].text", allow_empty=True)
        body_bytes = body.encode("utf-8")
        total_bytes += len(body_bytes)
        normalized_docs.append({"document_id": document_id, "text": body, "byte_count": len(body_bytes)})

    settings = raw.get("settings")
    if not isinstance(settings, dict):
        raise TokenizerEvaluationError("settings must be an object")
    closed(settings, SETTING_FIELDS, "settings")
    normalized_settings = {
        "min_occurrences": integer(settings.get("min_occurrences"), "settings.min_occurrences", 2, 1_000_000),
        "promotion_limit": integer(settings.get("promotion_limit"), "settings.promotion_limit", 1, 100_000),
        "max_candidate_spans": integer(settings.get("max_candidate_spans"), "settings.max_candidate_spans", 1, 4096),
        "max_corpus_bytes": integer(settings.get("max_corpus_bytes"), "settings.max_corpus_bytes", 1, 10_000_000),
        "context_width": integer(settings.get("context_width"), "settings.context_width", 1, 8),
        "evaluation_profile": settings.get("evaluation_profile"),
    }
    if normalized_settings["evaluation_profile"] != "bounded_comparative":
        raise TokenizerEvaluationError("settings.evaluation_profile must be bounded_comparative")
    if total_bytes > normalized_settings["max_corpus_bytes"]:
        raise TokenizerEvaluationError("corpus exceeds settings.max_corpus_bytes")
    promoted_capacity = tokenizer_request["settings"]["vocabulary_limit"] - tokenizer_request["settings"]["reserved_token_count"] - 256
    if normalized_settings["promotion_limit"] > promoted_capacity:
        raise TokenizerEvaluationError("promotion_limit exceeds tokenizer vocabulary capacity")

    governance = raw.get("governance")
    if not isinstance(governance, dict):
        raise TokenizerEvaluationError("governance must be an object")
    closed(governance, GOV_FIELDS, "governance")
    normalized_governance = {k: bool(governance.get(k, False)) for k in sorted(GOV_FIELDS)}
    prohibited = [k for k, value in normalized_governance.items() if value]
    if prohibited:
        raise TokenizerEvaluationError(f"evaluation prohibits enabled governance actions: {prohibited}")

    return {
        "format": REQUEST_FORMAT,
        "evaluation_id": evaluation_id,
        "tokenizer_request": tokenizer_request,
        "corpus": {
            "corpus_id": corpus_id,
            "encoding": "utf-8",
            "ordering": "listed",
            "representativeness_claim": False,
            "documents": normalized_docs,
            "document_count": len(normalized_docs),
            "total_bytes": total_bytes,
        },
        "settings": normalized_settings,
        "governance": normalized_governance,
    }


def anchor_for(span: bytes, normalization_policy: str) -> str:
    payload = b"STSF_TOKEN_V1" + len(span).to_bytes(4, "big") + span + normalization_policy.encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def context_key(value: bytes | None, sentinel: str) -> str:
    return sentinel if value is None else value.hex()


def entropy_normalized(counter: Counter[str]) -> float:
    total = sum(counter.values())
    if total <= 1 or len(counter) <= 1:
        return 0.0
    entropy = -sum((count / total) * math.log2(count / total) for count in counter.values())
    maximum = math.log2(len(counter))
    return 0.0 if maximum == 0 else entropy / maximum


def enumerate_measurements(request: dict) -> tuple[list[dict], dict]:
    tokenizer_settings = request["tokenizer_request"]["settings"]
    eval_settings = request["settings"]
    max_span = tokenizer_settings["max_span_bytes"]
    context_width = eval_settings["context_width"]
    stats: dict[bytes, dict[str, Any]] = {}
    observations = 0
    document_bytes = []
    for document in request["corpus"]["documents"]:
        body = document["text"].encode("utf-8")
        document_bytes.append((document["document_id"], body))
        for start in range(len(body)):
            max_length = min(max_span, len(body) - start)
            for length in range(2, max_length + 1):
                observations += 1
                span = body[start:start + length]
                record = stats.setdefault(span, {
                    "count": 0,
                    "documents": set(),
                    "left_contexts": Counter(),
                    "right_contexts": Counter(),
                    "context_pairs": Counter(),
                })
                record["count"] += 1
                record["documents"].add(document["document_id"])
                left_start = max(0, start - context_width)
                left = body[left_start:start] if start > 0 else None
                right_end = min(len(body), start + length + context_width)
                right = body[start + length:right_end] if start + length < len(body) else None
                left_key = context_key(left, "^DOC")
                right_key = context_key(right, "$DOC")
                record["left_contexts"][left_key] += 1
                record["right_contexts"][right_key] += 1
                record["context_pairs"][left_key + "|" + right_key] += 1

    eligible = [(span, data) for span, data in stats.items() if data["count"] >= eval_settings["min_occurrences"]]
    eligible.sort(key=lambda item: (-(len(item[0]) - 1) * item[1]["count"], -item[1]["count"], -len(item[0]), item[0]))
    truncated = len(eligible) > eval_settings["max_candidate_spans"]
    eligible = eligible[:eval_settings["max_candidate_spans"]]
    max_count = max((data["count"] for _, data in eligible), default=1)
    max_gain = max(((len(span) - 1) * data["count"] for span, data in eligible), default=1)
    document_count = request["corpus"]["document_count"]
    measured = []
    for span, data in eligible:
        count = data["count"]
        left_stability = max(data["left_contexts"].values()) / count
        right_stability = max(data["right_contexts"].values()) / count
        values = {
            "frequency": count / max_count,
            "compression_gain": ((len(span) - 1) * count) / max_gain,
            "boundary_stability": (left_stability + right_stability) / 2,
            "semantic_continuity": len(data["documents"]) / document_count,
            "reconstruction_error": 0.0,
            "ambiguity_cost": entropy_normalized(data["context_pairs"]),
        }
        measured.append({
            "bytes": span,
            "bytes_hex": span.hex(),
            "utf8_text": span.decode("utf-8", "replace"),
            "byte_length": len(span),
            "occurrence_count": count,
            "document_frequency": len(data["documents"]),
            "anchor_sha256": anchor_for(span, tokenizer_settings["normalization_policy"]),
            "measurements": {k: round(v, 12) for k, v in values.items()},
            "training_cost_proxy": round(len(span) / max_span, 12),
        })
    inventory = {
        "observed_span_count": len(stats),
        "eligible_span_count_before_bound": sum(1 for data in stats.values() if data["count"] >= eval_settings["min_occurrences"]),
        "evaluated_span_count": len(measured),
        "candidate_bound_applied": truncated,
        "span_observation_operations": observations,
    }
    return measured, inventory


def weight_map(problem: dict) -> dict[str, float]:
    total = sum(float(measure["weight"]) for measure in problem["measures"])
    return {measure["id"]: float(measure["weight"]) / total for measure in problem["measures"]}


def desirability(record: dict, measure: dict) -> float:
    value = record["measurements"][measure["id"]]
    return value if measure["direction"] == "maximize" else 1.0 - value


def weighted_score(record: dict, problem: dict) -> float:
    weights = weight_map(problem)
    total = 0.0
    for measure in problem["measures"]:
        value = record["measurements"][measure["id"]]
        total += weights[measure["id"]] * (value if measure["direction"] == "maximize" else -value)
    return round(total, 12)


def pareto_layers(records: list[dict], problem: dict) -> dict[str, int]:
    vectors = {
        record["anchor_sha256"]: tuple(desirability(record, measure) for measure in problem["measures"])
        for record in records
    }
    remaining = set(vectors)
    layers: dict[str, int] = {}
    layer = 0
    while remaining:
        frontier = []
        ordered = sorted(remaining)
        for candidate in ordered:
            vector = vectors[candidate]
            dominated = False
            for other in ordered:
                if other == candidate:
                    continue
                other_vector = vectors[other]
                if all(a >= b for a, b in zip(other_vector, vector)) and any(a > b for a, b in zip(other_vector, vector)):
                    dominated = True
                    break
            if not dominated:
                frontier.append(candidate)
        if not frontier:
            raise TokenizerEvaluationError("Pareto layering failed to produce a frontier")
        for candidate in frontier:
            layers[candidate] = layer
            remaining.remove(candidate)
        layer += 1
    return layers


def ranking_key(record: dict, profile: str, problem: dict, layers: dict[str, int] | None = None) -> tuple:
    anchor = record["anchor_sha256"]
    payload = record["bytes_hex"]
    length = record["byte_length"]
    if profile in {"weighted_sum", "gated_weighted_sum"}:
        score = weighted_score(record, problem)
        return (-score, anchor, length, payload)
    if profile == "lexicographic":
        by_priority = sorted(problem["measures"], key=lambda measure: (measure["priority"], measure["id"]))
        values = []
        for measure in by_priority:
            value = record["measurements"][measure["id"]]
            values.append(-value if measure["direction"] == "maximize" else value)
        return (*values, anchor, length, payload)
    if profile == "pareto":
        if layers is None:
            raise TokenizerEvaluationError("Pareto layers are required")
        by_priority = sorted(problem["measures"], key=lambda measure: (measure["priority"], measure["id"]))
        values = tuple(-desirability(record, measure) for measure in by_priority)
        return (layers[anchor], *values, anchor, length, payload)
    if profile == "robust_floor":
        floor = min(desirability(record, measure) for measure in problem["measures"])
        score = floor - 0.05 * record["training_cost_proxy"]
        return (-round(score, 12), anchor, length, payload)
    raise TokenizerEvaluationError(f"unsupported blueprint profile: {profile}")


def promoted_vocabulary(records: list[dict], blueprint: dict, problem: dict, request: dict) -> list[dict]:
    profile = blueprint["profile"]
    layers = pareto_layers(records, problem) if profile == "pareto" and records else None
    ordered = sorted(records, key=lambda record: ranking_key(record, profile, problem, layers))
    limit = min(request["settings"]["promotion_limit"], len(ordered))
    reserved = request["tokenizer_request"]["settings"]["reserved_token_count"]
    promoted = []
    for rank, record in enumerate(ordered[:limit]):
        item = {k: v for k, v in record.items() if k != "bytes"}
        item["promotion_rank"] = rank
        item["token_id"] = reserved + 256 + rank
        item["profile"] = profile
        if profile in {"weighted_sum", "gated_weighted_sum"}:
            item["profile_score"] = weighted_score(record, problem)
        elif profile == "pareto":
            item["pareto_layer"] = layers[record["anchor_sha256"]] if layers else 0
        elif profile == "robust_floor":
            floor = min(desirability(record, measure) for measure in problem["measures"])
            item["profile_score"] = round(floor - 0.05 * record["training_cost_proxy"], 12)
        promoted.append(item)
    return promoted


def segment(body: bytes, promoted: list[dict], reserved_count: int) -> dict:
    by_first: dict[int, list[dict]] = defaultdict(list)
    payload_by_id = {reserved_count + value: bytes([value]) for value in range(256)}
    anchor_by_id = {reserved_count + value: hashlib.sha256(b"STSF_BYTE_V1" + bytes([value])).hexdigest() for value in range(256)}
    rank_by_id = {reserved_count + value: len(promoted) + value for value in range(256)}
    for token in promoted:
        payload = bytes.fromhex(token["bytes_hex"])
        payload_by_id[token["token_id"]] = payload
        anchor_by_id[token["token_id"]] = token["anchor_sha256"]
        rank_by_id[token["token_id"]] = token["promotion_rank"]
        by_first[payload[0]].append({"payload": payload, **token})
    for values in by_first.values():
        values.sort(key=lambda token: (-len(token["payload"]), token["promotion_rank"], token["anchor_sha256"]))

    n = len(body)
    best: list[tuple | None] = [None] * (n + 1)
    best[n] = (0, 0, tuple(), tuple())
    for index in range(n - 1, -1, -1):
        choices = []
        base_id = reserved_count + body[index]
        candidates = [(1, base_id)]
        for token in by_first.get(body[index], []):
            payload = token["payload"]
            if body.startswith(payload, index):
                candidates.append((len(payload), token["token_id"]))
        for length, token_id in candidates:
            tail = best[index + length]
            if tail is None:
                continue
            count = 1 + tail[0]
            rank_sum = rank_by_id[token_id] + tail[1]
            anchors = (anchor_by_id[token_id],) + tail[2]
            ids = (token_id,) + tail[3]
            choices.append((count, rank_sum, anchors, ids))
        best[index] = min(choices)
    if best[0] is None:
        raise TokenizerEvaluationError("segmentation failed despite permanent byte alphabet")
    ids = list(best[0][3])
    decoded = b"".join(payload_by_id[token_id] for token_id in ids)
    promoted_ids = {token["token_id"] for token in promoted}
    promoted_token_count = sum(1 for token_id in ids if token_id in promoted_ids)
    promoted_byte_count = sum(len(payload_by_id[token_id]) for token_id in ids if token_id in promoted_ids)
    return {
        "token_ids": ids,
        "token_count": len(ids),
        "promoted_token_count": promoted_token_count,
        "promoted_byte_count": promoted_byte_count,
        "exact_decode": decoded == body,
        "decoded_sha256": hashlib.sha256(decoded).hexdigest(),
        "source_sha256": hashlib.sha256(body).hexdigest(),
    }


def evaluate_profile(blueprint: dict, measured: list[dict], request: dict) -> dict:
    problem = request["tokenizer_request"]["problem"]
    promoted = promoted_vocabulary(measured, blueprint, problem, request)
    reserved = request["tokenizer_request"]["settings"]["reserved_token_count"]
    document_results = []
    total_tokens = 0
    total_promoted_tokens = 0
    total_promoted_bytes = 0
    exact = True
    for document in request["corpus"]["documents"]:
        body = document["text"].encode("utf-8")
        result = segment(body, promoted, reserved)
        exact = exact and result["exact_decode"]
        total_tokens += result["token_count"]
        total_promoted_tokens += result["promoted_token_count"]
        total_promoted_bytes += result["promoted_byte_count"]
        document_results.append({"document_id": document["document_id"], "byte_count": len(body), **result})
    total_bytes = request["corpus"]["total_bytes"]
    metrics = {
        "total_bytes": total_bytes,
        "encoded_token_count": total_tokens,
        "average_bytes_per_token": round(total_bytes / total_tokens, 12) if total_tokens else 0.0,
        "token_reduction_vs_byte_baseline": round(1.0 - total_tokens / total_bytes, 12) if total_bytes else 0.0,
        "promoted_token_usage_rate": round(total_promoted_tokens / total_tokens, 12) if total_tokens else 0.0,
        "promoted_byte_coverage": round(total_promoted_bytes / total_bytes, 12) if total_bytes else 0.0,
        "exact_decode_error_rate": 0.0 if exact else 1.0,
        "promoted_vocabulary_size": len(promoted),
        "active_vocabulary_size": reserved + 256 + len(promoted),
    }
    core = {
        "blueprint_id": blueprint["blueprint_id"],
        "blueprint_hash_sha256": blueprint["blueprint_hash_sha256"],
        "profile": blueprint["profile"],
        "promoted_vocabulary": promoted,
        "vocabulary_hash_sha256": stable_hash(promoted),
        "documents": document_results,
        "metrics": metrics,
        "validation_status": "PASS" if exact else "FAIL",
        "promotion_status": "EVALUATION_ONLY",
    }
    core["profile_evaluation_hash_sha256"] = stable_hash(core)
    return core


def evaluate(raw: Any, root: Path) -> dict:
    request = validate_request(raw, root)
    compiler = load_tokenizer_compiler(root)
    blueprint_set = compiler.compile_blueprints(request["tokenizer_request"], root)
    measured, inventory = enumerate_measurements(request)
    evaluations = [evaluate_profile(blueprint, measured, request) for blueprint in blueprint_set["blueprints"]]

    def comparison_key(item: dict) -> tuple:
        metrics = item["metrics"]
        return (
            0 if item["validation_status"] == "PASS" else 1,
            metrics["encoded_token_count"],
            -metrics["promoted_byte_coverage"],
            -metrics["average_bytes_per_token"],
            metrics["active_vocabulary_size"],
            item["blueprint_id"],
        )

    ranked = sorted(evaluations, key=comparison_key)
    for rank, item in enumerate(ranked, 1):
        item["comparative_rank"] = rank
    best_metrics = ranked[0]["metrics"] if ranked else {}
    tie_ids = [
        item["blueprint_id"] for item in ranked
        if item["validation_status"] == ranked[0]["validation_status"]
        and item["metrics"]["encoded_token_count"] == best_metrics.get("encoded_token_count")
        and item["metrics"]["promoted_byte_coverage"] == best_metrics.get("promoted_byte_coverage")
        and item["metrics"]["average_bytes_per_token"] == best_metrics.get("average_bytes_per_token")
    ] if ranked else []

    core = {
        "format": REPORT_FORMAT,
        "evaluator_id": EVALUATOR_ID,
        "evaluator_version": EVALUATOR_VERSION,
        "evaluation_id": request["evaluation_id"],
        "request_hash_sha256": stable_hash(request),
        "corpus": {
            "corpus_id": request["corpus"]["corpus_id"],
            "document_count": request["corpus"]["document_count"],
            "total_bytes": request["corpus"]["total_bytes"],
            "corpus_hash_sha256": stable_hash(request["corpus"]),
            "representativeness_claim": False,
        },
        "source_blueprint_set_hash_sha256": blueprint_set["blueprint_set_hash_sha256"],
        "measurement_inventory": inventory,
        "measurement_definitions": {
            "frequency": "span occurrence count divided by the maximum eligible span count",
            "compression_gain": "(byte_length-1)*occurrence_count divided by the maximum eligible gain",
            "boundary_stability": "mean dominant left-context and right-context shares",
            "semantic_continuity": "document frequency divided by corpus document count; this is a continuity proxy, not semantic truth",
            "reconstruction_error": "zero at span level; profile decode verification is measured after segmentation",
            "ambiguity_cost": "normalized entropy of observed left-right context pairs",
            "training_cost_proxy": "span byte length divided by maximum admitted span length",
        },
        "profile_count": len(ranked),
        "profile_evaluations": ranked,
        "evaluation_winner_blueprint_id": ranked[0]["blueprint_id"] if ranked else None,
        "evaluation_winner_tie_ids": tie_ids,
        "winner_status": "BOUNDED_FIXTURE_WINNER_ONLY",
        "validation_status": "PASS" if ranked and all(item["validation_status"] == "PASS" for item in ranked) else "FAIL",
        "claim_boundary": "The report measures only the embedded ordered corpus under declared bounds. It does not establish general tokenizer quality, semantic truth, production fitness, theorem status, or global optimality.",
    }
    core["evaluation_report_hash_sha256"] = stable_hash(core)
    return core


def sample_request(root: Path) -> dict:
    tokenizer_request = json.loads((root / "fixtures/tokenizer/tokenizer_math_request_v0.1.0.json").read_text(encoding="utf-8"))
    return {
        "format": REQUEST_FORMAT,
        "evaluation_id": "STSF-TOKENIZER-EVAL-001",
        "tokenizer_request": tokenizer_request,
        "corpus": {
            "corpus_id": "STSF-TOKENIZER-FUNCTIONAL-CORPUS-001",
            "encoding": "utf-8",
            "ordering": "listed",
            "representativeness_claim": False,
            "documents": [
                {"document_id": "DOC-EN-01", "text": "the model learns the token boundary; the model learns the token pattern.\n"},
                {"document_id": "DOC-EN-02", "text": "token boundary stability matters; token lineage stability matters.\n"},
                {"document_id": "DOC-FR-01", "text": "le modèle apprend le motif; le modèle apprend la frontière.\n"},
                {"document_id": "DOC-CODE-01", "text": "encode(bytes)->tokens; decode(tokens)->bytes; decode(encode(bytes))==bytes\n"},
                {"document_id": "DOC-MATH-01", "text": "Q(span)=frequency+compression-boundary; Q(span)=stable+reversible.\n"},
            ],
        },
        "settings": {
            "min_occurrences": 2,
            "promotion_limit": 24,
            "max_candidate_spans": 1024,
            "max_corpus_bytes": 65536,
            "context_width": 1,
            "evaluation_profile": "bounded_comparative",
        },
        "governance": {
            "external_corpus": False,
            "production_promotion": False,
            "optimality_claim": False,
            "theorem_claim": False,
        },
    }


def self_test(root: Path) -> dict:
    checks = []
    request = sample_request(root)
    first = evaluate(request, root)
    second = evaluate(request, root)
    checks.append({"check_id": "TOK-EVAL-DETERMINISTIC-REPLAY", "status": "PASS" if first == second else "FAIL"})
    checks.append({"check_id": "TOK-EVAL-FIVE-PROFILES", "status": "PASS" if first.get("profile_count") == 5 else "FAIL", "profile_count": first.get("profile_count")})
    exact = all(item["metrics"]["exact_decode_error_rate"] == 0.0 for item in first.get("profile_evaluations", []))
    checks.append({"check_id": "TOK-EVAL-EXACT-DECODE", "status": "PASS" if exact else "FAIL"})
    nonempty = all(item["metrics"]["promoted_vocabulary_size"] > 0 for item in first.get("profile_evaluations", []))
    checks.append({"check_id": "TOK-EVAL-NONEMPTY-VOCABULARIES", "status": "PASS" if nonempty else "FAIL"})
    winner = first.get("evaluation_winner_blueprint_id") in {item["blueprint_id"] for item in first.get("profile_evaluations", [])}
    checks.append({"check_id": "TOK-EVAL-WINNER-BOUND", "status": "PASS" if winner else "FAIL", "winner": first.get("evaluation_winner_blueprint_id")})

    duplicate = json.loads(json.dumps(request))
    duplicate["corpus"]["documents"][1]["document_id"] = duplicate["corpus"]["documents"][0]["document_id"]
    rejected = False
    try:
        evaluate(duplicate, root)
    except TokenizerEvaluationError:
        rejected = True
    checks.append({"check_id": "TOK-EVAL-DUPLICATE-DOCUMENT-REJECTED", "status": "PASS" if rejected else "FAIL"})

    prohibited = json.loads(json.dumps(request))
    prohibited["governance"]["production_promotion"] = True
    rejected = False
    try:
        evaluate(prohibited, root)
    except TokenizerEvaluationError:
        rejected = True
    checks.append({"check_id": "TOK-EVAL-PRODUCTION-PROMOTION-REJECTED", "status": "PASS" if rejected else "FAIL"})

    overflow = json.loads(json.dumps(request))
    overflow["settings"]["max_corpus_bytes"] = 1
    rejected = False
    try:
        evaluate(overflow, root)
    except TokenizerEvaluationError:
        rejected = True
    checks.append({"check_id": "TOK-EVAL-CORPUS-BOUND-ENFORCED", "status": "PASS" if rejected else "FAIL"})

    status = "PASS" if all(check["status"] == "PASS" for check in checks) else "FAIL"
    out = {"evaluator_id": EVALUATOR_ID, "evaluator_version": EVALUATOR_VERSION, "self_test_status": status, "checks": checks}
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
            out = validate_request(raw, root) if args.validate_only else evaluate(raw, root)
        else:
            raise TokenizerEvaluationError("--request or --self-test is required")
    except Exception as exc:
        out = {"evaluator_id": EVALUATOR_ID, "evaluator_version": EVALUATOR_VERSION, "validation_status": "FAIL", "failure_code": "ERR_TOKENIZER_EVALUATION", "reason": str(exc)}
        out["audit_hash_sha256"] = stable_hash(out)
    data = json.dumps(out, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(data, encoding="utf-8")
    print(data, end="")
    status = out.get("self_test_status") or out.get("validation_status") or ("PASS" if out.get("format") == REPORT_FORMAT else "FAIL")
    return 0 if status == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
