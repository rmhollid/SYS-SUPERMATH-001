#!/usr/bin/env python3
"""Deterministic proposal-only tokenizer mathematics compiler v0.1.3."""
from __future__ import annotations
import argparse, hashlib, importlib.util, json, re, sys
from pathlib import Path
from typing import Any
sys.dont_write_bytecode = True

COMPILER_ID="supermath_tokenizer_math_compiler"; COMPILER_VERSION="0.1.3"
REQUEST_FORMAT="supermath-tokenizer-request/v1"; BLUEPRINT_SET_FORMAT="supermath-tokenizer-blueprint-set/v1"
ID_RE=re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{0,127}$")
TOP_FIELDS=frozenset({"format","request_id","problem","settings","governance"})
SETTING_FIELDS=frozenset({"base_alphabet","max_span_bytes","vocabulary_limit","reserved_token_count","context_window_bytes","normalization_policy","segmentation_profile","tie_break_policy","lineage_policy","update_policy"})
GOV_FIELDS=frozenset({"protected_action","theorem_claim","external_execution","training_execution"})
CANONICAL_PROFILES=("weighted_sum","gated_weighted_sum","lexicographic","pareto","robust_floor")
class TokenizerMathError(ValueError): pass

def canonical_bytes(v:Any)->bytes: return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()
def stable_hash(v:Any)->str: return hashlib.sha256(canonical_bytes(v)).hexdigest()
def closed(o:dict,a:frozenset[str],s:str)->None:
    x=sorted(set(o)-a)
    if x: raise TokenizerMathError(f"{s} contains unsupported fields: {x}")
def text(v:Any,f:str)->str:
    if not isinstance(v,str) or not v.strip() or "\x00" in v: raise TokenizerMathError(f"{f} must be non-empty UTF-8 text")
    v.encode("utf-8","strict"); return v.strip()
def ident(v:Any,f:str)->str:
    v=text(v,f)
    if not ID_RE.fullmatch(v): raise TokenizerMathError(f"{f} is not a valid identifier")
    return v
def integer(v:Any,f:str,lo:int,hi:int)->int:
    if isinstance(v,bool) or not isinstance(v,int) or not lo<=v<=hi: raise TokenizerMathError(f"{f} must be an integer in [{lo}, {hi}]")
    return v
def boolean(v:Any,f:str)->bool:
    if not isinstance(v,bool): raise TokenizerMathError(f"{f} must be a JSON Boolean")
    return v

def load_engine(root:Path):
    p=root/"prg/engines/cpog_construction/supermath_construction_engine_v0.2.2.py"
    if not p.is_file(): raise TokenizerMathError(f"construction engine missing: {p}")
    s=importlib.util.spec_from_file_location("supermath_construction_engine_v022",p); m=importlib.util.module_from_spec(s); assert s.loader; s.loader.exec_module(m); return m

def validate_request(raw:Any,root:Path)->dict:
    if not isinstance(raw,dict): raise TokenizerMathError("request must be an object")
    closed(raw,TOP_FIELDS,"request")
    if raw.get("format")!=REQUEST_FORMAT: raise TokenizerMathError(f"format must be {REQUEST_FORMAT}")
    request_id=ident(raw.get("request_id"),"request_id")
    problem=load_engine(root).validate_problem(raw.get("problem"))
    if problem.get("construction_grammar") is not None: raise TokenizerMathError("tokenizer compiler accepts canonical profiles only; construction_grammar is for generic Supermath construction")
    if tuple(problem["profiles"])!=CANONICAL_PROFILES or problem["candidate_limit"]!=5:
        raise TokenizerMathError("tokenizer compiler requires the five canonical profiles in canonical order")
    settings=raw.get("settings")
    if not isinstance(settings,dict): raise TokenizerMathError("settings must be an object")
    closed(settings,SETTING_FIELDS,"settings")
    if settings.get("base_alphabet")!="utf8_bytes": raise TokenizerMathError("settings.base_alphabet must be utf8_bytes")
    max_span=integer(settings.get("max_span_bytes"),"settings.max_span_bytes",2,64)
    vocab=integer(settings.get("vocabulary_limit"),"settings.vocabulary_limit",512,1_000_000)
    reserved=integer(settings.get("reserved_token_count"),"settings.reserved_token_count",0,4096)
    context=integer(settings.get("context_window_bytes"),"settings.context_window_bytes",2,8192)
    if max_span>context: raise TokenizerMathError("max_span_bytes cannot exceed context_window_bytes")
    if vocab<=reserved+256: raise TokenizerMathError("vocabulary_limit must exceed reserved_token_count + 256")
    enums={"normalization_policy":"raw_utf8_bytes","segmentation_profile":"dynamic_programming","tie_break_policy":"anchor_length_bytes","lineage_policy":"content_addressed_recursive","update_policy":"append_retire"}
    ns={"base_alphabet":"utf8_bytes","max_span_bytes":max_span,"vocabulary_limit":vocab,"reserved_token_count":reserved,"context_window_bytes":context}
    for k,e in enums.items():
        if settings.get(k)!=e: raise TokenizerMathError(f"settings.{k} must be {e}")
        ns[k]=e
    gov=raw.get("governance",{})
    if not isinstance(gov,dict): raise TokenizerMathError("governance must be an object")
    closed(gov,GOV_FIELDS,"governance")
    ng={k:boolean(gov.get(k,False),f"governance.{k}") for k in sorted(GOV_FIELDS)}
    bad=[k for k,v in ng.items() if v]
    if bad: raise TokenizerMathError(f"proposal compiler prohibits enabled governance actions: {bad}")
    return {"format":REQUEST_FORMAT,"request_id":request_id,"problem":problem,"settings":ns,"governance":ng}

def profile_order(c:dict)->dict:
    p=c["profile"]; tie="ascending anchor_sha256(span), then descending byte_length(span), then ascending bytes_hex(span)"
    if p=="weighted_sum": primary="descending Q(span) over feasible spans"
    elif p=="gated_weighted_sum": primary="exclude F(span)=0, then descending Q(span)"
    elif p=="lexicographic": primary="descending candidate-declared desirability tuple"
    elif p=="pareto": primary="ascending nondominated layer, then descending priority desirability tuple"
    elif p=="robust_floor": primary="descending R(span) over feasible spans"
    else: raise TokenizerMathError(f"unsupported profile {p}")
    return {"primary":primary,"tie_break":tie,"total_order":primary+"; "+tie}

def mathematical_objects(req:dict,c:dict)->list[dict]:
    s=req["settings"]; cap=s["vocabulary_limit"]-s["reserved_token_count"]-256; order=profile_order(c)
    hard=[x["id"] for x in c["hard_constraints"]]
    return [
      {"object_id":"BASE_ALPHABET","symbol":"B0","definition":"B0={byte(v)|v in {0,...,255}}","operational_meaning":"Every source remains representable by permanent byte tokens."},
      {"object_id":"CANDIDATE_SPAN_SET","symbol":"S_L(C)","definition":f"S_L(C)={{C[i:j]|2<=j-i<={s['max_span_bytes']}}}","operational_meaning":"Enumerate bounded contiguous byte spans."},
      {"object_id":"EVIDENCE_VECTOR","symbol":"e(span)","definition":"e(span)=<"+", ".join(m["id"]+"(span)" for m in req["problem"]["measures"])+">","operational_meaning":"Bind normalized measured evidence to each span."},
      {"object_id":"FEASIBILITY_GATE","symbol":"F(span)","definition":"F(span)=1 iff all hard constraints hold: "+", ".join(hard),"operational_meaning":"Infeasible spans are excluded, never assigned a neutral score."},
      {"object_id":"PROMOTION_FUNCTION","symbol":"Phi_p(span)","definition":c["objective"].replace("(x)","(span)"),"operational_meaning":"Use the exact source candidate mathematics."},
      {"object_id":"PROMOTION_ORDER","symbol":"prec_p","definition":order["total_order"],"operational_meaning":"Create a deterministic total order after feasibility filtering."},
      {"object_id":"VOCABULARY_CONSTRUCTION","symbol":"V_p","definition":f"V_p=R_reserved union B0 union First_{cap}(sort({{span in S_L(C)|F(span)=1}},prec_p))","operational_meaning":f"Promote at most {cap} spans while retaining all bytes."},
      {"object_id":"SEMANTIC_ANCHOR","symbol":"anchor(span)","definition":"byte_anchor(b)=SHA256('STSF_BYTE_V1'||b); anchor(span)=SHA256('STSF_TOKEN_V2'||byte_length(span)||bytes(span)||normalization_policy||sort(anchor(left(span)),anchor(right(span)))) with midpoint recursive split and byte anchors as base cases","operational_meaning":"Bind every promoted token to deterministic recursive parent lineage."},
      {"object_id":"TOKEN_ID_ASSIGNMENT","symbol":"id_p(token)","definition":"reserved IDs first; byte IDs by byte value; promoted IDs by prec_p; retired IDs never reused","operational_meaning":"Keep runtime IDs deterministic and separate from semantic anchors."},
      {"object_id":"SEGMENTATION","symbol":"Encode_p(C)","definition":"argmin over valid paths of <token_count,rank_sum,anchor_sequence,token_id_sequence>","operational_meaning":"Choose one exact deterministic segmentation by dynamic programming."},
      {"object_id":"EXACT_DECODE","symbol":"Decode_p(T)","definition":"Decode_p(T)=concatenate(stored_bytes(token) for token in T); Decode_p(Encode_p(C))=C","operational_meaning":"Reconstruct the original byte sequence exactly."},
      {"object_id":"VOCABULARY_EVOLUTION","symbol":"V^(t+1)","definition":"append newly admitted anchors, retain surviving anchors, retire removed anchors, preserve parent lineage, never reuse retired IDs","operational_meaning":"Make vocabulary changes auditable and non-destructive."},
    ]

def compile_blueprints(raw:Any,root:Path)->dict:
    req=validate_request(raw,root); eng=load_engine(root); cs=eng.construct_candidates(req["problem"])
    if cs["candidate_count"]!=5: raise TokenizerMathError("construction engine did not emit five canonical candidates")
    bps=[]
    for i,c in enumerate(cs["candidates"],1):
        payload={"request_hash_sha256":stable_hash(req),"candidate_hash_sha256":c["candidate_hash_sha256"],"profile":c["profile"],"settings":req["settings"],"mathematical_objects":mathematical_objects(req,c),"invariants":["all 256 byte tokens remain active","infeasible spans are excluded","decode(encode(bytes)) equals bytes","semantic anchors recursively bind parent lineage","retired token IDs are never reused"],"algorithm_steps":["convert text to UTF-8 bytes","enumerate bounded spans","measure the closed evidence set","exclude infeasible spans","order spans by exact profile semantics","construct bounded vocabulary","assign recursive anchors and deterministic IDs","segment by dynamic programming","decode by byte concatenation","record append-retire lineage"],"complexity_bounds":{"span_enumeration":f"O(n*{req['settings']['max_span_bytes']})","vocabulary_ordering":"O(M log M) for scalar/lexicographic profiles; O(M^2*K) for bounded Pareto with M<=1024 and K measures","segmentation":f"O(n*{req['settings']['max_span_bytes']} + n log n) time and O(n) state using ranked backpointers","decode":"O(n)"},"measurement_requirements":[{"measure_id":m["id"],"direction":m["direction"],"normalization":m["normalization"],"status":"EXTERNAL_MEASUREMENT_REQUIRED"} for m in req["problem"]["measures"]],"validation_boundary":{"structural_compilation":"PASS","corpus_measurement":"NOT_PERFORMED","numeric_evaluation":"NOT_PERFORMED","tokenizer_training":"NOT_PERFORMED","optimality":"NOT_CLAIMED","theorem_status":"NOT_CLAIMED","status":"PROPOSAL_ONLY"}}
        d=stable_hash(payload); payload["blueprint_id"]=f"TOK-BP-{i:02d}-{d[:12].upper()}"; payload["blueprint_hash_sha256"]=stable_hash(payload); bps.append(payload)
    core={"format":BLUEPRINT_SET_FORMAT,"compiler_id":COMPILER_ID,"compiler_version":COMPILER_VERSION,"request_id":req["request_id"],"request_hash_sha256":stable_hash(req),"source_problem_id":req["problem"]["problem_id"],"source_problem_hash_sha256":cs["problem_hash_sha256"],"source_candidate_set_hash_sha256":stable_hash(cs),"settings":req["settings"],"blueprint_count":len(bps),"blueprints":bps,"claim_boundary":"Deterministic tokenizer mathematics only; no corpus quality, training, theorem, or production claim.","status":"PROPOSAL_ONLY"}; core["blueprint_set_hash_sha256"]=stable_hash(core); return core

def sample_request()->dict:
    return {"format":REQUEST_FORMAT,"request_id":"STSF-TOKENIZER-BLUEPRINT-001","problem":{"format":"supermath-problem/v1","problem_id":"STSF-TOKENIZER-MATH-001","domain":"reversible hierarchical tokenization","goal":"Construct candidate token-promotion objectives preserving exact bytes and lineage.","primitives":["utf8_byte","unicode_codepoint","candidate_span","context_window","semantic_anchor"],"measures":[{"id":"frequency","description":"Observed corpus frequency","direction":"maximize","weight":2,"priority":1,"normalization":"unit_interval"},{"id":"compression_gain","description":"Bytes saved","direction":"maximize","weight":3,"priority":2,"normalization":"unit_interval"},{"id":"boundary_stability","description":"Boundary persistence","direction":"maximize","weight":2,"priority":3,"normalization":"unit_interval"},{"id":"semantic_continuity","description":"Cross-document continuity proxy","direction":"maximize","weight":2,"priority":4,"normalization":"unit_interval"},{"id":"reconstruction_error","description":"Exact decode error","direction":"minimize","weight":5,"priority":0,"normalization":"unit_interval"},{"id":"ambiguity_cost","description":"Context ambiguity","direction":"minimize","weight":1,"priority":5,"normalization":"unit_interval"}],"constraints":[{"id":"exact_decode","statement":"Exact byte reconstruction","kind":"hard"},{"id":"finite_vocabulary","statement":"Vocabulary remains bounded","kind":"hard"},{"id":"deterministic_replay","statement":"Identical inputs replay identically","kind":"hard"},{"id":"training_cost","statement":"Prefer lower measured training cost","kind":"soft","penalty_weight":1}],"assumptions":["Measures are normalized to [0,1]."],"candidate_limit":5,"profiles":list(CANONICAL_PROFILES),"governance":{"protected_action":False,"theorem_claim":False,"external_execution":False}},"settings":{"base_alphabet":"utf8_bytes","max_span_bytes":16,"vocabulary_limit":32768,"reserved_token_count":16,"context_window_bytes":64,"normalization_policy":"raw_utf8_bytes","segmentation_profile":"dynamic_programming","tie_break_policy":"anchor_length_bytes","lineage_policy":"content_addressed_recursive","update_policy":"append_retire"},"governance":{"protected_action":False,"theorem_claim":False,"external_execution":False,"training_execution":False}}

def self_test(root:Path)->dict:
    req=sample_request(); checks=[]; a=compile_blueprints(req,root); b=compile_blueprints(req,root)
    checks.append({"check_id":"TOK-MATH-DETERMINISTIC-REPLAY","status":"PASS" if a==b else "FAIL"})
    checks.append({"check_id":"TOK-MATH-FIVE-BLUEPRINTS","status":"PASS" if a.get("blueprint_count")==5 else "FAIL"})
    checks.append({"check_id":"TOK-MATH-RECURSIVE-LINEAGE","status":"PASS" if all("recursive" in next(o["definition"] for o in x["mathematical_objects"] if o["object_id"]=="SEMANTIC_ANCHOR") for x in a["blueprints"]) else "FAIL"})
    for cid,mut in [("TOK-MATH-BOOLEAN-COERCION-REJECTED",lambda x:x["governance"].__setitem__("training_execution",0)),("TOK-MATH-PROTECTED-REJECTED",lambda x:x["governance"].__setitem__("protected_action",True)),("TOK-MATH-PROFILE-CONTRACT",lambda x:x["problem"].__setitem__("candidate_limit",1))]:
        bad=json.loads(json.dumps(req)); mut(bad)
        try: compile_blueprints(bad,root); ok=False
        except TokenizerMathError: ok=True
        checks.append({"check_id":cid,"status":"PASS" if ok else "FAIL"})
    status="PASS" if all(c["status"]=="PASS" for c in checks) else "FAIL"; out={"compiler_id":COMPILER_ID,"compiler_version":COMPILER_VERSION,"self_test_status":status,"checks":checks}; out["audit_hash_sha256"]=stable_hash(out); return out

def main(argv=None)->int:
    p=argparse.ArgumentParser(); p.add_argument("--root",default=str(Path(__file__).resolve().parents[3])); p.add_argument("--request"); p.add_argument("--validate-only",action="store_true"); p.add_argument("--self-test",action="store_true"); p.add_argument("--out"); a=p.parse_args(argv); root=Path(a.root).resolve()
    try:
        if a.self_test and a.request: raise TokenizerMathError("--self-test cannot be combined with --request")
        if a.validate_only and not a.request: raise TokenizerMathError("--validate-only requires --request")
        if a.self_test: out=self_test(root)
        elif a.request:
            raw=json.loads(Path(a.request).read_text(encoding="utf-8")); out=validate_request(raw,root) if a.validate_only else compile_blueprints(raw,root)
        else: raise TokenizerMathError("--request or --self-test is required")
    except Exception as e: out={"compiler_id":COMPILER_ID,"compiler_version":COMPILER_VERSION,"validation_status":"FAIL","failure_code":"ERR_TOKENIZER_MATH","reason":str(e)}; out["audit_hash_sha256"]=stable_hash(out)
    data=json.dumps(out,indent=2,sort_keys=True,ensure_ascii=False)+"\n"; print(data,end="")
    if a.out: Path(a.out).parent.mkdir(parents=True,exist_ok=True); Path(a.out).write_text(data,encoding="utf-8")
    status=out.get("self_test_status") or out.get("validation_status") or ("PASS" if out.get("format")==BLUEPRINT_SET_FORMAT else "FAIL"); return 0 if status=="PASS" else 2
if __name__=="__main__": raise SystemExit(main())
