#!/usr/bin/env python3
"""Deterministic proposal-only mathematical construction engine.

The engine converts an explicit problem record into multiple reproducible
candidate formulations. It does not execute arbitrary expressions, prove
claims, or certify candidate correctness.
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
ENGINE_VERSION = "0.1.0"
PROBLEM_FORMAT = "supermath-problem/v1"
CANDIDATE_SET_FORMAT = "supermath-candidate-set/v1"
ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{0,127}$")
PROFILES = ("weighted_sum", "gated_weighted_sum", "lexicographic", "pareto", "robust_floor")
TOP_FIELDS = frozenset({"format","problem_id","domain","goal","primitives","measures","constraints","assumptions","candidate_limit","profiles","governance"})
MEASURE_FIELDS = frozenset({"id","description","direction","weight","priority","normalization"})
CONSTRAINT_FIELDS = frozenset({"id","statement","kind","penalty_weight"})
GOV_FIELDS = frozenset({"protected_action","theorem_claim","external_execution"})

class ConstructionError(ValueError):
    pass

def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",",":"), ensure_ascii=False, allow_nan=False).encode("utf-8")

def stable_hash(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()

def text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip() or "\x00" in value:
        raise ConstructionError(f"{field} must be non-empty UTF-8 text")
    value.encode("utf-8", "strict")
    return value.strip()

def ident(value: Any, field: str) -> str:
    value=text(value, field)
    if not ID_RE.fullmatch(value):
        raise ConstructionError(f"{field} is not a valid identifier")
    return value

def decimal_value(value: Any, field: str, *, positive: bool=False, nonnegative: bool=False) -> Decimal:
    if isinstance(value, bool): raise ConstructionError(f"{field} must be numeric")
    try: d=Decimal(str(value))
    except (InvalidOperation, ValueError): raise ConstructionError(f"{field} must be numeric")
    if not d.is_finite(): raise ConstructionError(f"{field} must be finite")
    if positive and d <= 0: raise ConstructionError(f"{field} must be positive")
    if nonnegative and d < 0: raise ConstructionError(f"{field} must be nonnegative")
    return d

def fmt(d: Decimal) -> str:
    q=d.quantize(Decimal("0.000000000001"), rounding=ROUND_HALF_EVEN)
    s=format(q, "f").rstrip("0").rstrip(".")
    return s or "0"

def closed(obj: dict, allowed: frozenset[str], scope: str):
    extra=sorted(set(obj)-allowed)
    if extra: raise ConstructionError(f"{scope} contains unsupported fields: {extra}")

def validate_problem(raw: Any) -> dict:
    if not isinstance(raw, dict): raise ConstructionError("problem must be an object")
    closed(raw, TOP_FIELDS, "problem")
    if raw.get("format") != PROBLEM_FORMAT: raise ConstructionError(f"format must be {PROBLEM_FORMAT}")
    problem_id=ident(raw.get("problem_id"), "problem_id")
    domain=text(raw.get("domain"), "domain")
    goal=text(raw.get("goal"), "goal")
    primitives=raw.get("primitives")
    if not isinstance(primitives, list) or not primitives: raise ConstructionError("primitives must be a non-empty list")
    primitives=[ident(v, f"primitives[{i}]") for i,v in enumerate(primitives)]
    if len(set(primitives)) != len(primitives): raise ConstructionError("primitive identifiers must be unique")
    measures=raw.get("measures")
    if not isinstance(measures, list) or not measures: raise ConstructionError("measures must be a non-empty list")
    normalized=[]
    for i,m in enumerate(measures):
        if not isinstance(m,dict): raise ConstructionError(f"measures[{i}] must be an object")
        closed(m,MEASURE_FIELDS,f"measures[{i}]")
        mid=ident(m.get("id"),f"measures[{i}].id")
        direction=m.get("direction")
        if direction not in {"maximize","minimize"}: raise ConstructionError(f"measures[{i}].direction must be maximize or minimize")
        normalized.append({
            "id":mid,
            "description":text(m.get("description",mid),f"measures[{i}].description"),
            "direction":direction,
            "weight":fmt(decimal_value(m.get("weight",1),f"measures[{i}].weight",positive=True)),
            "priority":int(m.get("priority",i+1)),
            "normalization":text(m.get("normalization","declared_by_caller"),f"measures[{i}].normalization"),
        })
    if len({m['id'] for m in normalized}) != len(normalized): raise ConstructionError("measure identifiers must be unique")
    constraints=raw.get("constraints",[])
    if not isinstance(constraints,list): raise ConstructionError("constraints must be a list")
    norm_constraints=[]
    for i,c in enumerate(constraints):
        if not isinstance(c,dict): raise ConstructionError(f"constraints[{i}] must be an object")
        closed(c,CONSTRAINT_FIELDS,f"constraints[{i}]")
        kind=c.get("kind","hard")
        if kind not in {"hard","soft"}: raise ConstructionError(f"constraints[{i}].kind must be hard or soft")
        norm_constraints.append({
            "id":ident(c.get("id"),f"constraints[{i}].id"),
            "statement":text(c.get("statement"),f"constraints[{i}].statement"),
            "kind":kind,
            "penalty_weight":fmt(decimal_value(c.get("penalty_weight",1),f"constraints[{i}].penalty_weight",nonnegative=True)),
        })
    if len({c['id'] for c in norm_constraints}) != len(norm_constraints): raise ConstructionError("constraint identifiers must be unique")
    assumptions=raw.get("assumptions",[])
    if not isinstance(assumptions,list): raise ConstructionError("assumptions must be a list")
    assumptions=[text(v,f"assumptions[{i}]") for i,v in enumerate(assumptions)]
    limit=raw.get("candidate_limit",5)
    if isinstance(limit,bool) or not isinstance(limit,int) or not 1 <= limit <= len(PROFILES): raise ConstructionError(f"candidate_limit must be 1..{len(PROFILES)}")
    profiles=raw.get("profiles",list(PROFILES))
    if not isinstance(profiles,list) or not profiles: raise ConstructionError("profiles must be a non-empty list")
    profiles=[text(v,f"profiles[{i}]") for i,v in enumerate(profiles)]
    if len(set(profiles)) != len(profiles) or any(v not in PROFILES for v in profiles): raise ConstructionError("profiles must be unique supported profile names")
    gov=raw.get("governance",{})
    if not isinstance(gov,dict): raise ConstructionError("governance must be an object")
    closed(gov,GOV_FIELDS,"governance")
    governance={k:bool(gov.get(k,False)) for k in GOV_FIELDS}
    if governance["theorem_claim"]: raise ConstructionError("theorem_claim must be false for proposal construction")
    if governance["external_execution"]: raise ConstructionError("external_execution must be false for local construction")
    return {"format":PROBLEM_FORMAT,"problem_id":problem_id,"domain":domain,"goal":goal,"primitives":primitives,"measures":normalized,"constraints":norm_constraints,"assumptions":assumptions,"candidate_limit":limit,"profiles":profiles,"governance":governance}

def weighted_terms(problem: dict) -> list[dict]:
    total=sum(Decimal(m['weight']) for m in problem['measures'])
    terms=[]
    for m in problem['measures']:
        coefficient=Decimal(m['weight'])/total
        sign=Decimal(1) if m['direction']=="maximize" else Decimal(-1)
        terms.append({"measure_id":m['id'],"direction":m['direction'],"normalized_weight":fmt(coefficient),"signed_coefficient":fmt(sign*coefficient)})
    return terms

def linear_expression(terms: list[dict]) -> str:
    parts=[]
    for i,t in enumerate(terms):
        c=Decimal(t['signed_coefficient']); atom=f"{fmt(abs(c))}*{t['measure_id']}(x)"
        if i==0: parts.append(("-" if c<0 else "")+atom)
        else: parts.append((" - " if c<0 else " + ")+atom)
    return "".join(parts)

def candidate(problem: dict, profile: str, index: int) -> dict:
    terms=weighted_terms(problem)
    hard=[c for c in problem['constraints'] if c['kind']=="hard"]
    soft=[c for c in problem['constraints'] if c['kind']=="soft"]
    base=linear_expression(terms)
    if profile=="weighted_sum":
        objective=f"Q(x) = {base}"; rule="maximize Q(x) subject to all hard constraints"
    elif profile=="gated_weighted_sum":
        gates=" * ".join(f"I[{c['id']}(x)]" for c in hard) or "1"
        objective=f"Q(x) = ({gates}) * ({base})"; rule="maximize Q(x); infeasible items receive a zero gate"
    elif profile=="lexicographic":
        ordered=sorted(problem['measures'],key=lambda m:(m['priority'],m['id']))
        signed=[("max" if m['direction']=="maximize" else "min")+f" {m['id']}(x)" for m in ordered]
        objective="L(x) = <"+", ".join(signed)+">"; rule="select by lexicographic priority subject to all hard constraints"
    elif profile=="pareto":
        signed=[("+" if m['direction']=="maximize" else "-")+f"{m['id']}(x)" for m in problem['measures']]
        objective="P(x) = <"+", ".join(signed)+">"; rule="retain the non-dominated feasible candidate set"
    elif profile=="robust_floor":
        signed=[("+" if m['direction']=="maximize" else "-")+f"{m['id']}(x)" for m in problem['measures']]
        penalties=" + ".join(f"{c['penalty_weight']}*violation_{c['id']}(x)" for c in soft) or "0"
        objective="R(x) = min("+", ".join(signed)+f") - ({penalties})"; rule="maximize the weakest normalized objective while penalizing soft-constraint violations"
    else: raise ConstructionError(f"unsupported profile {profile}")
    seed={"problem_hash":stable_hash(problem),"profile":profile,"index":index,"objective":objective,"rule":rule}
    cid="CAND-"+stable_hash(seed)[:16].upper()
    record={
        "candidate_id":cid,"profile":profile,"status":"PROPOSAL_ONLY","objective":objective,"selection_rule":rule,
        "primitive_bindings":problem['primitives'],"measure_terms":terms,"hard_constraints":hard,"soft_constraints":soft,
        "derivation_steps":[
            {"step":1,"operation":"bind_primitives","result":problem['primitives']},
            {"step":2,"operation":"normalize_measure_weights","result":terms},
            {"step":3,"operation":"compose_profile","result":profile},
            {"step":4,"operation":"bind_constraints","result":{"hard":[c['id'] for c in hard],"soft":[c['id'] for c in soft]}},
            {"step":5,"operation":"emit_symbolic_candidate","result":objective},
        ],
        "validation":{"structural_status":"PASS","numeric_evaluation_status":"NOT_EVALUATED","theorem_status":"NOT_CLAIMED","external_validation_required":True},
    }
    record['candidate_hash_sha256']=stable_hash(record)
    return record

def construct_candidates(raw: Any) -> dict:
    problem=validate_problem(raw)
    selected=problem['profiles'][:problem['candidate_limit']]
    candidates=[candidate(problem,p,i) for i,p in enumerate(selected,1)]
    result={
        "format":CANDIDATE_SET_FORMAT,"engine_id":ENGINE_ID,"engine_version":ENGINE_VERSION,
        "problem_id":problem['problem_id'],"problem_hash_sha256":stable_hash(problem),"domain":problem['domain'],"goal":problem['goal'],
        "candidate_count":len(candidates),"candidates":candidates,"assumptions":problem['assumptions'],
        "governance":{"status":"PROPOSAL_ONLY","protected_action_executed":False,"external_execution":False,"claim_boundary":"Candidates are deterministic symbolic proposals; correctness and domain fitness require external evidence."},
        "replay":{"canonical_input_sha256":stable_hash(problem),"profile_order":selected,"deterministic":True},
    }
    result['audit_hash_sha256']=stable_hash(result)
    return result

def self_test() -> dict:
    sample={"format":PROBLEM_FORMAT,"problem_id":"TOKENIZER-SELFTEST","domain":"tokenization","goal":"Construct reversible token promotion objectives","primitives":["utf8_byte","codepoint","candidate_span"],"measures":[{"id":"frequency","description":"Corpus frequency","direction":"maximize","weight":2,"priority":1},{"id":"compression_gain","description":"Compression benefit","direction":"maximize","weight":3,"priority":2},{"id":"ambiguity_cost","description":"Ambiguity cost","direction":"minimize","weight":1,"priority":3}],"constraints":[{"id":"exact_decode","statement":"Decoding reconstructs original bytes","kind":"hard"}],"candidate_limit":5,"governance":{"theorem_claim":False,"external_execution":False}}
    tests=[]
    a=construct_candidates(sample); b=construct_candidates(sample)
    tests.append({"test":"deterministic_replay","passed":a==b and a['candidate_count']==5})
    bad=dict(sample); bad['governance']={"theorem_claim":True}
    try: construct_candidates(bad); passed=False
    except ConstructionError: passed=True
    tests.append({"test":"theorem_claim_blocked","passed":passed})
    bad=json.loads(json.dumps(sample)); bad['measures'][1]['id']='frequency'
    try: construct_candidates(bad); passed=False
    except ConstructionError: passed=True
    tests.append({"test":"duplicate_measure_blocked","passed":passed})
    tests.append({"test":"candidate_hashes_unique","passed":len({c['candidate_hash_sha256'] for c in a['candidates']})==5})
    status="PASS" if all(t['passed'] for t in tests) else "FAIL"
    out={"engine_id":ENGINE_ID,"engine_version":ENGINE_VERSION,"self_test_status":status,"tests":tests}
    out['audit_hash_sha256']=stable_hash(out); return out

def main(argv=None):
    ap=argparse.ArgumentParser(description="Supermath deterministic mathematical construction engine")
    ap.add_argument('--problem'); ap.add_argument('--out'); ap.add_argument('--validate-only',action='store_true'); ap.add_argument('--self-test',action='store_true')
    a=ap.parse_args(argv)
    try:
        if a.self_test:
            out=self_test()
        elif a.problem:
            raw=json.loads(Path(a.problem).read_text(encoding='utf-8'))
            if a.validate_only:
                p=validate_problem(raw); out={"engine_id":ENGINE_ID,"engine_version":ENGINE_VERSION,"problem_id":p['problem_id'],"validation_status":"PASS","problem_hash_sha256":stable_hash(p)}; out['audit_hash_sha256']=stable_hash(out)
            else: out=construct_candidates(raw)
        else: raise ConstructionError('--problem or --self-test is required')
    except (ConstructionError,OSError,json.JSONDecodeError) as exc:
        out={"engine_id":ENGINE_ID,"engine_version":ENGINE_VERSION,"validation_status":"FAIL","failure_code":"ERR_CONSTRUCTION_INPUT","reason":str(exc)}; out['audit_hash_sha256']=stable_hash(out)
        print(json.dumps(out,indent=2,sort_keys=True)); return 2
    data=json.dumps(out,indent=2,sort_keys=True,ensure_ascii=False)+"\n"
    if a.out:
        Path(a.out).parent.mkdir(parents=True,exist_ok=True); Path(a.out).write_text(data,encoding='utf-8')
    print(data,end='')
    status=out.get('self_test_status') or out.get('validation_status') or 'PASS'
    return 0 if status=='PASS' or out.get('format')==CANDIDATE_SET_FORMAT else 2

if __name__=='__main__': raise SystemExit(main())
