#!/usr/bin/env python3
"""Bounded deterministic proposal-only mathematical construction engine.

The engine preserves the five canonical Supermath profiles and also supports a
closed operator grammar for bounded synthesis. It never evaluates generated
expressions, proves claims, or authorizes mutation/execution.
"""
from __future__ import annotations
import argparse
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN
import hashlib
import json
from pathlib import Path
import re
from typing import Any

ENGINE_ID = "supermath_construction_engine"
ENGINE_VERSION = "0.2.2"
PROBLEM_FORMAT = "supermath-problem/v1"
CANDIDATE_SET_FORMAT = "supermath-candidate-set/v1"
ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{0,127}$")
PROFILES = ("weighted_sum", "gated_weighted_sum", "lexicographic", "pareto", "robust_floor")
SYNTH_OPERATORS = ("arithmetic_mean", "geometric_mean", "harmonic_mean", "maximin", "product")
MAX_PRIMITIVES = 256
MAX_MEASURES = 32
MAX_CONSTRAINTS = 64
MAX_ASSUMPTIONS = 64
MAX_TEXT_LENGTH = 4096
MIN_POSITIVE_DECIMAL = Decimal("0.000000000001")
MAX_DECIMAL = Decimal("1000000000000")
TOP_FIELDS = frozenset({
    "format", "problem_id", "domain", "goal", "primitives", "measures",
    "constraints", "assumptions", "candidate_limit", "profiles", "governance",
    "construction_grammar",
})
MEASURE_FIELDS = frozenset({"id", "description", "direction", "weight", "priority", "normalization"})
CONSTRAINT_FIELDS = frozenset({"id", "statement", "kind", "penalty_weight"})
GOV_FIELDS = frozenset({"protected_action", "theorem_claim", "external_execution"})
GRAMMAR_FIELDS = frozenset({"operators", "max_depth", "candidate_count"})

class ConstructionError(ValueError):
    pass

def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")

def stable_hash(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()

def text(value: Any, field: str, maximum: int = MAX_TEXT_LENGTH) -> str:
    if not isinstance(value, str) or not value.strip() or "\x00" in value:
        raise ConstructionError(f"{field} must be non-empty UTF-8 text")
    value.encode("utf-8", "strict")
    value = value.strip()
    if len(value) > maximum:
        raise ConstructionError(f"{field} exceeds maximum length {maximum}")
    return value

def ident(value: Any, field: str) -> str:
    value = text(value, field)
    if not ID_RE.fullmatch(value):
        raise ConstructionError(f"{field} is not a valid identifier")
    return value

def boolean(value: Any, field: str) -> bool:
    if not isinstance(value, bool):
        raise ConstructionError(f"{field} must be a JSON Boolean")
    return value

def integer(value: Any, field: str, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise ConstructionError(f"{field} must be an integer in [{minimum}, {maximum}]")
    return value

def decimal_value(value: Any, field: str, *, positive: bool = False, nonnegative: bool = False) -> Decimal:
    if isinstance(value, bool):
        raise ConstructionError(f"{field} must be numeric")
    try:
        d = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise ConstructionError(f"{field} must be numeric")
    if not d.is_finite():
        raise ConstructionError(f"{field} must be finite")
    if positive and d < MIN_POSITIVE_DECIMAL:
        raise ConstructionError(f"{field} must be at least {MIN_POSITIVE_DECIMAL}")
    if nonnegative and d < 0:
        raise ConstructionError(f"{field} must be nonnegative")
    if abs(d) > MAX_DECIMAL:
        raise ConstructionError(f"{field} exceeds maximum magnitude {MAX_DECIMAL}")
    return d

def fmt(d: Decimal) -> str:
    try:
        q = d.quantize(MIN_POSITIVE_DECIMAL, rounding=ROUND_HALF_EVEN)
    except InvalidOperation as exc:
        raise ConstructionError("numeric value cannot be represented by the bounded decimal profile") from exc
    s = format(q, "f").rstrip("0").rstrip(".")
    return s or "0"

def json_number(d: Decimal) -> int | float:
    s=fmt(d)
    return int(s) if re.fullmatch(r"-?[0-9]+",s) else float(s)

def closed(obj: dict, allowed: frozenset[str], scope: str) -> None:
    extra = sorted(set(obj) - allowed)
    if extra:
        raise ConstructionError(f"{scope} contains unsupported fields: {extra}")

def validate_grammar(raw: Any) -> dict | None:
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ConstructionError("construction_grammar must be an object")
    closed(raw, GRAMMAR_FIELDS, "construction_grammar")
    operators = raw.get("operators")
    if not isinstance(operators, list) or not operators:
        raise ConstructionError("construction_grammar.operators must be a non-empty list")
    operators = [text(v, f"construction_grammar.operators[{i}]") for i, v in enumerate(operators)]
    if len(set(operators)) != len(operators) or any(v not in SYNTH_OPERATORS for v in operators):
        raise ConstructionError("construction_grammar.operators must be unique supported operators")
    max_depth = integer(raw.get("max_depth", 1), "construction_grammar.max_depth", 1, 3)
    candidate_count = integer(raw.get("candidate_count", len(operators)), "construction_grammar.candidate_count", 1, 16)
    return {"operators": operators, "max_depth": max_depth, "candidate_count": candidate_count}

def validate_problem(raw: Any) -> dict:
    if not isinstance(raw, dict):
        raise ConstructionError("problem must be an object")
    closed(raw, TOP_FIELDS, "problem")
    if raw.get("format") != PROBLEM_FORMAT:
        raise ConstructionError(f"format must be {PROBLEM_FORMAT}")
    problem_id = ident(raw.get("problem_id"), "problem_id")
    domain = text(raw.get("domain"), "domain")
    goal = text(raw.get("goal"), "goal")
    primitives = raw.get("primitives")
    if not isinstance(primitives, list) or not 1 <= len(primitives) <= MAX_PRIMITIVES:
        raise ConstructionError(f"primitives must contain 1..{MAX_PRIMITIVES} items")
    primitives = [ident(v, f"primitives[{i}]") for i, v in enumerate(primitives)]
    if len(set(primitives)) != len(primitives):
        raise ConstructionError("primitive identifiers must be unique")
    measures = raw.get("measures")
    if not isinstance(measures, list) or not 1 <= len(measures) <= MAX_MEASURES:
        raise ConstructionError(f"measures must contain 1..{MAX_MEASURES} items")
    normalized = []
    for i, m in enumerate(measures):
        if not isinstance(m, dict):
            raise ConstructionError(f"measures[{i}] must be an object")
        closed(m, MEASURE_FIELDS, f"measures[{i}]")
        mid = ident(m.get("id"), f"measures[{i}].id")
        direction = m.get("direction")
        if direction not in {"maximize", "minimize"}:
            raise ConstructionError(f"measures[{i}].direction must be maximize or minimize")
        normalized.append({
            "id": mid,
            "description": text(m.get("description", mid), f"measures[{i}].description"),
            "direction": direction,
            "weight": json_number(decimal_value(m.get("weight", 1), f"measures[{i}].weight", positive=True)),
            "priority": integer(m.get("priority", i + 1), f"measures[{i}].priority", 0, 1_000_000),
            "normalization": text(m.get("normalization"), f"measures[{i}].normalization"),
        })
    if len({m["id"] for m in normalized}) != len(normalized):
        raise ConstructionError("measure identifiers must be unique")
    if any(m["normalization"] != "unit_interval" for m in normalized):
        raise ConstructionError("all measures must use the supported unit_interval normalization")
    constraints = raw.get("constraints", [])
    if not isinstance(constraints, list) or len(constraints) > MAX_CONSTRAINTS:
        raise ConstructionError(f"constraints must be a list with at most {MAX_CONSTRAINTS} items")
    norm_constraints = []
    for i, c in enumerate(constraints):
        if not isinstance(c, dict):
            raise ConstructionError(f"constraints[{i}] must be an object")
        closed(c, CONSTRAINT_FIELDS, f"constraints[{i}]")
        kind = c.get("kind", "hard")
        if kind not in {"hard", "soft"}:
            raise ConstructionError(f"constraints[{i}].kind must be hard or soft")
        norm_constraints.append({
            "id": ident(c.get("id"), f"constraints[{i}].id"),
            "statement": text(c.get("statement"), f"constraints[{i}].statement"),
            "kind": kind,
            "penalty_weight": json_number(decimal_value(c.get("penalty_weight", 1), f"constraints[{i}].penalty_weight", nonnegative=True)),
        })
    if len({c["id"] for c in norm_constraints}) != len(norm_constraints):
        raise ConstructionError("constraint identifiers must be unique")
    assumptions = raw.get("assumptions", [])
    if not isinstance(assumptions, list) or len(assumptions) > MAX_ASSUMPTIONS:
        raise ConstructionError(f"assumptions must be a list with at most {MAX_ASSUMPTIONS} items")
    assumptions = [text(v, f"assumptions[{i}]") for i, v in enumerate(assumptions)]
    grammar = validate_grammar(raw.get("construction_grammar"))
    profiles = raw.get("profiles", list(PROFILES))
    if not isinstance(profiles, list):
        raise ConstructionError("profiles must be a list")
    profiles = [text(v, f"profiles[{i}]") for i, v in enumerate(profiles)]
    if len(set(profiles)) != len(profiles) or any(v not in PROFILES for v in profiles):
        raise ConstructionError("profiles must be unique supported profile names")
    if not profiles and grammar is None:
        raise ConstructionError("at least one canonical profile or construction_grammar is required")
    maximum = len(profiles) + (grammar["candidate_count"] if grammar else 0)
    limit = integer(raw.get("candidate_limit", maximum), "candidate_limit", 1, min(maximum, 32))
    gov = raw.get("governance", {})
    if not isinstance(gov, dict):
        raise ConstructionError("governance must be an object")
    closed(gov, GOV_FIELDS, "governance")
    governance = {k: boolean(gov.get(k, False), f"governance.{k}") for k in sorted(GOV_FIELDS)}
    prohibited = [k for k, v in governance.items() if v]
    if prohibited:
        raise ConstructionError(f"proposal construction prohibits enabled governance actions: {prohibited}")
    return {
        "format": PROBLEM_FORMAT,
        "problem_id": problem_id,
        "domain": domain,
        "goal": goal,
        "primitives": primitives,
        "measures": normalized,
        "constraints": norm_constraints,
        "assumptions": assumptions,
        "candidate_limit": limit,
        "profiles": profiles,
        "construction_grammar": grammar,
        "governance": governance,
    }

def desirability_atom(measure: dict, variable: str = "x") -> str:
    if measure["direction"] == "maximize":
        return f"{measure['id']}({variable})"
    return f"(1-{measure['id']}({variable}))"

def weighted_terms(problem: dict) -> list[dict]:
    total = sum(Decimal(str(m["weight"])) for m in problem["measures"])
    terms = []
    for m in problem["measures"]:
        coefficient = Decimal(str(m["weight"])) / total
        terms.append({
            "measure_id": m["id"],
            "direction": m["direction"],
            "normalized_weight": fmt(coefficient),
            "desirability_expression": desirability_atom(m),
        })
    return terms

def linear_expression(terms: list[dict]) -> str:
    return " + ".join(f"{t['normalized_weight']}*{t['desirability_expression']}" for t in terms)

def canonical_candidate(problem: dict, profile: str, index: int) -> dict:
    terms = weighted_terms(problem)
    hard = [c for c in problem["constraints"] if c["kind"] == "hard"]
    soft = [c for c in problem["constraints"] if c["kind"] == "soft"]
    base = linear_expression(terms)
    feasibility = " and ".join(f"{c['id']}(x)" for c in hard) or "true"
    if profile == "weighted_sum":
        objective = f"Q(x) = {base}"
        rule = "discard infeasible candidates, then maximize Q(x)"
    elif profile == "gated_weighted_sum":
        objective = f"Q_g(x) = Q(x) if F(x)=1 else -infinity; F(x)=I[{feasibility}]"
        rule = "exclude every F(x)=0 candidate before maximizing Q(x)"
    elif profile == "lexicographic":
        ordered = sorted(problem["measures"], key=lambda m: (m["priority"], m["id"]))
        objective = "L(x) = <" + ", ".join(desirability_atom(m) for m in ordered) + ">"
        rule = "discard infeasible candidates, then maximize the lexicographic desirability tuple"
    elif profile == "pareto":
        objective = "P(x) = <" + ", ".join(desirability_atom(m) for m in problem["measures"]) + ">"
        rule = "discard infeasible candidates, retain non-dominated candidates, then apply declared priorities"
    elif profile == "robust_floor":
        penalties = " + ".join(f"{c['penalty_weight']}*violation_{c['id']}(x)" for c in soft) or "0"
        objective = "R(x) = min(" + ", ".join(desirability_atom(m) for m in problem["measures"]) + f") - ({penalties})"
        rule = "discard infeasible candidates, then maximize R(x)"
    else:
        raise ConstructionError(f"unsupported profile {profile}")
    graph = {
        "mode": "canonical_profile",
        "nodes": [
            {"node_id": f"M-{i+1:03d}", "operator": "desirability", "measure_id": m["id"], "direction": m["direction"]}
            for i, m in enumerate(problem["measures"])
        ] + [{"node_id": "ROOT", "operator": profile, "inputs": [f"M-{i+1:03d}" for i in range(len(problem["measures"]))]}],
        "root_node_id": "ROOT",
        "max_depth": 2,
    }
    return emit_candidate(problem, profile, index, objective, rule, terms, hard, soft, graph)

def synth_expression(operator: str, atoms: list[str]) -> str:
    if operator == "arithmetic_mean":
        return "(" + " + ".join(atoms) + f")/{len(atoms)}"
    if operator == "geometric_mean":
        return "(" + " * ".join(atoms) + f")^(1/{len(atoms)})"
    if operator == "harmonic_mean":
        return f"{len(atoms)}/(" + " + ".join(f"1/max(epsilon,{a})" for a in atoms) + ")"
    if operator == "maximin":
        return "min(" + ", ".join(atoms) + ")"
    if operator == "product":
        return " * ".join(atoms)
    raise ConstructionError(f"unsupported synthesis operator {operator}")

def enumerate_synthesized_expressions(grammar: dict, atoms: list[str]) -> list[tuple[str,int,str]]:
    unique=[]; seen=set()
    for depth in range(1, grammar["max_depth"] + 1):
        for operator in grammar["operators"]:
            expr=synth_expression(operator,atoms)
            for _ in range(1,depth):
                if operator=="maximin":
                    expr=synth_expression(operator,atoms)
                else:
                    expr=synth_expression(operator,[expr]+atoms)
            canonical=re.sub(r"\s+","",expr)
            if canonical not in seen:
                seen.add(canonical);unique.append((operator,depth,expr))
    return unique

def synthesized_candidates(problem: dict, start_index: int) -> list[dict]:
    grammar = problem.get("construction_grammar")
    if not grammar:
        return []
    atoms = [desirability_atom(m) for m in problem["measures"]]
    available=enumerate_synthesized_expressions(grammar,atoms)
    if grammar["candidate_count"]>len(available):
        raise ConstructionError(f"construction_grammar requests {grammar['candidate_count']} candidates but only {len(available)} materially unique expressions are available")
    hard = [c for c in problem["constraints"] if c["kind"] == "hard"]
    soft = [c for c in problem["constraints"] if c["kind"] == "soft"]
    out = []
    for operator,depth,expr in available[:grammar["candidate_count"]]:
        profile = f"synthesized.{operator}.d{depth}"
        objective = f"S_{len(out)+1}(x) = {expr}"
        rule = "discard infeasible candidates, then maximize the synthesized bounded operator expression"
        graph = {"mode":"bounded_operator_grammar","operator":operator,"depth":depth,"inputs":[m["id"] for m in problem["measures"]],"goal_binding_sha256":stable_hash({"domain":problem["domain"],"goal":problem["goal"]}),"root_node_id":"ROOT","canonical_expression_sha256":hashlib.sha256(re.sub(r"\s+","",expr).encode()).hexdigest()}
        out.append(emit_candidate(problem, profile, start_index + len(out), objective, rule, weighted_terms(problem), hard, soft, graph))
    return out

def emit_candidate(problem: dict, profile: str, index: int, objective: str, rule: str, terms: list[dict], hard: list[dict], soft: list[dict], graph: dict) -> dict:
    seed = {"problem_hash": stable_hash(problem), "profile": profile, "index": index, "objective": objective, "rule": rule, "operator_graph": graph}
    cid = "CAND-" + stable_hash(seed)[:16].upper()
    record = {
        "candidate_id": cid,
        "profile": profile,
        "status": "PROPOSAL_ONLY",
        "objective": objective,
        "selection_rule": rule,
        "primitive_bindings": problem["primitives"],
        "goal_binding": {"domain": problem["domain"], "goal": problem["goal"]},
        "measure_terms": terms,
        "hard_constraints": hard,
        "soft_constraints": soft,
        "operator_graph": graph,
        "derivation_steps": [
            {"step": 1, "operation": "bind_goal_domain_and_primitives", "result": {"domain": problem["domain"], "goal": problem["goal"], "primitives": problem["primitives"]}},
            {"step": 2, "operation": "normalize_measure_desirability", "result": terms},
            {"step": 3, "operation": "synthesize_operator_graph", "result": graph},
            {"step": 4, "operation": "bind_constraints", "result": {"hard": [c["id"] for c in hard], "soft": [c["id"] for c in soft]}},
            {"step": 5, "operation": "emit_symbolic_candidate", "result": objective},
        ],
        "validation": {
            "structural_status": "PASS",
            "numeric_evaluation_status": "NOT_EVALUATED",
            "theorem_status": "NOT_CLAIMED",
            "external_validation_required": True,
        },
    }
    record["candidate_hash_sha256"] = stable_hash(record)
    return record

def construct_candidates(raw: Any) -> dict:
    problem = validate_problem(raw)
    candidates = [canonical_candidate(problem, p, i + 1) for i, p in enumerate(problem["profiles"])]
    candidates.extend(synthesized_candidates(problem, len(candidates) + 1))
    candidates = candidates[:problem["candidate_limit"]]
    result = {
        "format": CANDIDATE_SET_FORMAT,
        "engine_id": ENGINE_ID,
        "engine_version": ENGINE_VERSION,
        "problem_id": problem["problem_id"],
        "problem_hash_sha256": stable_hash(problem),
        "domain": problem["domain"],
        "goal": problem["goal"],
        "candidate_count": len(candidates),
        "candidates": candidates,
        "assumptions": problem["assumptions"],
        "governance": {
            "status": "PROPOSAL_ONLY",
            "protected_action_executed": False,
            "external_execution": False,
            "claim_boundary": "Candidates are deterministic symbolic proposals; correctness and domain fitness require external evidence.",
        },
        "replay": {
            "canonical_input_sha256": stable_hash(problem),
            "profile_order": [c["profile"] for c in candidates],
            "deterministic": True,
        },
    }
    result["audit_hash_sha256"] = stable_hash(result)
    return result

def sample_problem() -> dict:
    return {
        "format": PROBLEM_FORMAT,
        "problem_id": "TOKENIZER-SELFTEST",
        "domain": "tokenization",
        "goal": "Construct reversible token promotion objectives",
        "primitives": ["utf8_byte", "codepoint", "candidate_span"],
        "measures": [
            {"id": "frequency", "description": "Corpus frequency", "direction": "maximize", "weight": 2, "priority": 1, "normalization": "unit_interval"},
            {"id": "compression_gain", "description": "Compression benefit", "direction": "maximize", "weight": 3, "priority": 2, "normalization": "unit_interval"},
            {"id": "ambiguity_cost", "description": "Ambiguity cost", "direction": "minimize", "weight": 1, "priority": 3, "normalization": "unit_interval"},
        ],
        "constraints": [{"id": "exact_decode", "statement": "Decoding reconstructs original bytes", "kind": "hard"}],
        "candidate_limit": 5,
        "profiles": list(PROFILES),
        "governance": {"protected_action": False, "theorem_claim": False, "external_execution": False},
    }

def self_test() -> dict:
    sample = sample_problem()
    tests = []
    a = construct_candidates(sample)
    b = construct_candidates(sample)
    tests.append({"test": "deterministic_replay", "passed": a == b and a["candidate_count"] == 5})
    tests.append({"test": "gated_exclusion_semantics", "passed": "-infinity" in a["candidates"][1]["objective"]})
    tests.append({"test": "robust_desirability_semantics", "passed": "1-ambiguity_cost" in a["candidates"][4]["objective"]})
    for name, mutate in [
        ("theorem_claim_blocked", lambda x: x["governance"].__setitem__("theorem_claim", True)),
        ("protected_action_blocked", lambda x: x["governance"].__setitem__("protected_action", True)),
        ("boolean_coercion_blocked", lambda x: x["governance"].__setitem__("protected_action", "false")),
        ("fractional_priority_blocked", lambda x: x["measures"][0].__setitem__("priority", 1.9)),
        ("boolean_priority_blocked", lambda x: x["measures"][0].__setitem__("priority", True)),
    ]:
        bad = json.loads(json.dumps(sample))
        mutate(bad)
        try:
            construct_candidates(bad)
            passed = False
        except ConstructionError:
            passed = True
        tests.append({"test": name, "passed": passed})
    for name, mutate in [
        ("unsupported_normalization_blocked", lambda x: x["measures"][0].__setitem__("normalization", "declared_by_caller")),
        ("underflow_weight_blocked", lambda x: x["measures"][0].__setitem__("weight", 1e-20)),
        ("overflow_weight_blocked", lambda x: x["measures"][0].__setitem__("weight", 1e20)),
        ("measure_count_bound", lambda x: x.__setitem__("measures", x["measures"] * 11)),
    ]:
        bad = json.loads(json.dumps(sample))
        mutate(bad)
        try:
            construct_candidates(bad)
            passed = False
        except ConstructionError:
            passed = True
        tests.append({"test": name, "passed": passed})
    synth = json.loads(json.dumps(sample))
    synth["profiles"] = []
    synth["candidate_limit"] = 3
    synth["construction_grammar"] = {"operators": ["arithmetic_mean", "maximin", "product"], "max_depth": 2, "candidate_count": 3}
    s = construct_candidates(synth)
    tests.append({"test": "bounded_operator_grammar", "passed": s["candidate_count"] == 3 and all(c["operator_graph"]["mode"] == "bounded_operator_grammar" for c in s["candidates"])})
    tests.append({"test": "candidate_hashes_unique", "passed": len({c["candidate_hash_sha256"] for c in a["candidates"]}) == 5})
    numeric=validate_problem(sample_problem())
    tests.append({"test":"normalized_numbers_remain_numeric","passed":all(isinstance(m["weight"],(int,float)) and not isinstance(m["weight"],bool) for m in numeric["measures"]) and all(isinstance(c["penalty_weight"],(int,float)) and not isinstance(c["penalty_weight"],bool) for c in numeric["constraints"])})
    over=sample_problem();over["profiles"]=[];over["candidate_limit"]=16;over["construction_grammar"]={"operators":["maximin"],"max_depth":3,"candidate_count":16}
    try:construct_candidates(over);blocked=False
    except ConstructionError:blocked=True
    tests.append({"test":"grammar_capacity_fail_closed","passed":blocked})
    status = "PASS" if all(t["passed"] for t in tests) else "FAIL"
    out = {"engine_id": ENGINE_ID, "engine_version": ENGINE_VERSION, "self_test_status": status, "tests": tests}
    out["audit_hash_sha256"] = stable_hash(out)
    return out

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
            raw = json.loads(Path(args.problem).read_text(encoding="utf-8"))
            if args.validate_only:
                problem = validate_problem(raw)
                out = {"engine_id": ENGINE_ID, "engine_version": ENGINE_VERSION, "problem_id": problem["problem_id"], "validation_status": "PASS", "problem_hash_sha256": stable_hash(problem)}
                out["audit_hash_sha256"] = stable_hash(out)
            else:
                out = construct_candidates(raw)
        else:
            raise ConstructionError("--problem or --self-test is required")
    except (ConstructionError, OSError, json.JSONDecodeError) as exc:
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
