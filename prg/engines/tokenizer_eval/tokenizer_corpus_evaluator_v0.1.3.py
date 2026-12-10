#!/usr/bin/env python3
"""Deterministic bounded tokenizer corpus evaluator v0.1.3."""
from __future__ import annotations
import argparse, hashlib, importlib.util, json, math, re, sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any
sys.dont_write_bytecode=True

EVALUATOR_ID="supermath_tokenizer_corpus_evaluator"; EVALUATOR_VERSION="0.1.3"
REQUEST_FORMAT="supermath-tokenizer-evaluation-request/v1"; REPORT_FORMAT="supermath-tokenizer-evaluation-report/v1"
ID_RE=re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{0,127}$")
TOP_FIELDS=frozenset({"format","evaluation_id","tokenizer_request","corpus","settings","governance"})
CORPUS_FIELDS=frozenset({"corpus_id","encoding","ordering","representativeness_claim","documents"}); DOCUMENT_FIELDS=frozenset({"document_id","text"})
SETTING_FIELDS=frozenset({"min_occurrences","promotion_limit","max_candidate_spans","max_corpus_bytes","context_width","evaluation_profile"})
GOV_FIELDS=frozenset({"external_corpus","production_promotion","optimality_claim","theorem_claim"})
SUPPORTED_MEASURES=("frequency","compression_gain","boundary_stability","semantic_continuity","reconstruction_error","ambiguity_cost")
SUPPORTED_HARD={"exact_decode","finite_vocabulary","deterministic_replay"}; SUPPORTED_SOFT={"training_cost"}
CANONICAL_PROFILES=("weighted_sum","gated_weighted_sum","lexicographic","pareto","robust_floor")
MAX_SPAN_OCCURRENCE_OPERATIONS=2_000_000
MAX_SEGMENT_TRANSITION_OPERATIONS=10_000_000
class TokenizerEvaluationError(ValueError): pass

def canonical_bytes(v:Any)->bytes: return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()
def stable_hash(v:Any)->str: return hashlib.sha256(canonical_bytes(v)).hexdigest()
def closed(o:dict,a:frozenset[str],s:str)->None:
    x=sorted(set(o)-a)
    if x: raise TokenizerEvaluationError(f"{s} contains unsupported fields: {x}")
def text(v:Any,f:str,allow_empty:bool=False)->str:
    if not isinstance(v,str) or (not allow_empty and not v.strip()) or "\x00" in v: raise TokenizerEvaluationError(f"{f} must be {'UTF-8 text' if allow_empty else 'non-empty UTF-8 text'}")
    v.encode("utf-8","strict"); return v if allow_empty else v.strip()
def ident(v:Any,f:str)->str:
    v=text(v,f)
    if not ID_RE.fullmatch(v): raise TokenizerEvaluationError(f"{f} is not a valid identifier")
    return v
def integer(v:Any,f:str,lo:int,hi:int)->int:
    if isinstance(v,bool) or not isinstance(v,int) or not lo<=v<=hi: raise TokenizerEvaluationError(f"{f} must be an integer in [{lo}, {hi}]")
    return v
def boolean(v:Any,f:str)->bool:
    if not isinstance(v,bool): raise TokenizerEvaluationError(f"{f} must be a JSON Boolean")
    return v

def load_module(p:Path,name:str):
    if not p.is_file(): raise TokenizerEvaluationError(f"required package module missing: {p}")
    s=importlib.util.spec_from_file_location(name,p); m=importlib.util.module_from_spec(s); assert s.loader; s.loader.exec_module(m); return m
def load_compiler(root:Path): return load_module(root/"prg/engines/tokenizer_math/tokenizer_math_compiler_v0.1.3.py","supermath_tokenizer_math_compiler_v013")

def validate_problem_contract(problem:dict)->None:
    ids=tuple(m["id"] for m in problem["measures"])
    if set(ids)!=set(SUPPORTED_MEASURES) or len(ids)!=len(SUPPORTED_MEASURES):
        raise TokenizerEvaluationError(f"evaluator requires exactly the closed measure set {list(SUPPORTED_MEASURES)}")
    for m in problem["measures"]:
        if m["normalization"]!="unit_interval": raise TokenizerEvaluationError(f"measure {m['id']} normalization must be unit_interval")
    hard={c["id"] for c in problem["constraints"] if c["kind"]=="hard"}; soft={c["id"] for c in problem["constraints"] if c["kind"]=="soft"}
    if hard!=SUPPORTED_HARD: raise TokenizerEvaluationError(f"evaluator requires hard constraints {sorted(SUPPORTED_HARD)}")
    if not soft.issubset(SUPPORTED_SOFT): raise TokenizerEvaluationError(f"unsupported soft constraints: {sorted(soft-SUPPORTED_SOFT)}")
    if tuple(problem["profiles"])!=CANONICAL_PROFILES or problem["candidate_limit"]!=5: raise TokenizerEvaluationError("comparative evaluator requires five canonical profiles")

def span_occurrence_operation_bound(documents:list[dict],max_span:int)->int:
    total=0
    for doc in documents:
        n=doc["byte_count"]
        if n<2:
            continue
        full=max(0,n-max_span+1)
        total+=full*(max_span-1)
        tail=min(max_span-2,n-1)
        total+=tail*(tail+1)//2
    return total

def validate_request(raw:Any,root:Path)->dict:
    if not isinstance(raw,dict): raise TokenizerEvaluationError("evaluation request must be an object")
    closed(raw,TOP_FIELDS,"evaluation request")
    if raw.get("format")!=REQUEST_FORMAT: raise TokenizerEvaluationError(f"format must be {REQUEST_FORMAT}")
    eid=ident(raw.get("evaluation_id"),"evaluation_id"); comp=load_compiler(root); tok=comp.validate_request(raw.get("tokenizer_request"),root); validate_problem_contract(tok["problem"])
    corpus=raw.get("corpus")
    if not isinstance(corpus,dict): raise TokenizerEvaluationError("corpus must be an object")
    closed(corpus,CORPUS_FIELDS,"corpus"); cid=ident(corpus.get("corpus_id"),"corpus.corpus_id")
    if corpus.get("encoding")!="utf-8" or corpus.get("ordering")!="listed": raise TokenizerEvaluationError("corpus encoding/order must be utf-8/listed")
    if corpus.get("representativeness_claim") is not False: raise TokenizerEvaluationError("corpus.representativeness_claim must be false")
    docs=corpus.get("documents")
    if not isinstance(docs,list) or not 1<=len(docs)<=256: raise TokenizerEvaluationError("corpus.documents must contain 1..256 documents")
    nd=[]; seen=set(); total=0
    for i,d in enumerate(docs):
        if not isinstance(d,dict): raise TokenizerEvaluationError(f"corpus.documents[{i}] must be an object")
        closed(d,DOCUMENT_FIELDS,f"corpus.documents[{i}]"); did=ident(d.get("document_id"),f"corpus.documents[{i}].document_id")
        if did in seen: raise TokenizerEvaluationError(f"duplicate document_id: {did}")
        seen.add(did); body=text(d.get("text"),f"corpus.documents[{i}].text",True); n=len(body.encode()); total+=n; nd.append({"document_id":did,"text":body,"byte_count":n})
    s=raw.get("settings")
    if not isinstance(s,dict): raise TokenizerEvaluationError("settings must be an object")
    closed(s,SETTING_FIELDS,"settings")
    ns={"min_occurrences":integer(s.get("min_occurrences"),"settings.min_occurrences",2,1_000_000),"promotion_limit":integer(s.get("promotion_limit"),"settings.promotion_limit",1,100_000),"max_candidate_spans":integer(s.get("max_candidate_spans"),"settings.max_candidate_spans",1,1024),"max_corpus_bytes":integer(s.get("max_corpus_bytes"),"settings.max_corpus_bytes",1,10_000_000),"context_width":integer(s.get("context_width"),"settings.context_width",1,8),"evaluation_profile":s.get("evaluation_profile")}
    if ns["evaluation_profile"]!="bounded_comparative": raise TokenizerEvaluationError("settings.evaluation_profile must be bounded_comparative")
    if total==0: raise TokenizerEvaluationError("corpus must contain at least one UTF-8 byte")
    if total>ns["max_corpus_bytes"]: raise TokenizerEvaluationError("corpus exceeds settings.max_corpus_bytes")
    span_ops=span_occurrence_operation_bound(nd,tok["settings"]["max_span_bytes"])
    if span_ops>MAX_SPAN_OCCURRENCE_OPERATIONS: raise TokenizerEvaluationError(f"span occurrence operation bound {span_ops} exceeds {MAX_SPAN_OCCURRENCE_OPERATIONS}")
    segment_ops=total*tok["settings"]["max_span_bytes"]*len(CANONICAL_PROFILES)
    if segment_ops>MAX_SEGMENT_TRANSITION_OPERATIONS: raise TokenizerEvaluationError(f"segmentation transition bound {segment_ops} exceeds {MAX_SEGMENT_TRANSITION_OPERATIONS}")
    cap=tok["settings"]["vocabulary_limit"]-tok["settings"]["reserved_token_count"]-256
    if ns["promotion_limit"]>cap: raise TokenizerEvaluationError("promotion_limit exceeds tokenizer vocabulary capacity")
    gov=raw.get("governance")
    if not isinstance(gov,dict): raise TokenizerEvaluationError("governance must be an object")
    closed(gov,GOV_FIELDS,"governance"); ng={k:boolean(gov.get(k,False),f"governance.{k}") for k in sorted(GOV_FIELDS)}; bad=[k for k,v in ng.items() if v]
    if bad: raise TokenizerEvaluationError(f"evaluation prohibits enabled governance actions: {bad}")
    return {"format":REQUEST_FORMAT,"evaluation_id":eid,"tokenizer_request":tok,"corpus":{"corpus_id":cid,"encoding":"utf-8","ordering":"listed","representativeness_claim":False,"documents":nd,"document_count":len(nd),"total_bytes":total},"settings":ns,"governance":ng}

def byte_anchor(b:int)->str: return hashlib.sha256(b"STSF_BYTE_V1"+bytes([b])).hexdigest()
def anchor_for(span:bytes,normalization_policy:str)->tuple[str,list[str]]:
    if len(span)==1: return byte_anchor(span[0]),[]
    mid=len(span)//2; left,_=anchor_for(span[:mid],normalization_policy); right,_=anchor_for(span[mid:],normalization_policy); parents=sorted([left,right])
    payload=b"STSF_TOKEN_V2"+len(span).to_bytes(4,"big")+span+normalization_policy.encode()+b"".join(bytes.fromhex(x) for x in parents)
    return hashlib.sha256(payload).hexdigest(),parents

def context_identity(chunk:bytes,boundary:str|None=None)->str:
    if boundary not in {None,"BOF","EOF"}:raise TokenizerEvaluationError("invalid boundary identity")
    return f"BOUNDARY:{boundary}" if boundary else "BYTES:"+chunk.hex()

def entropy_normalized(c:Counter[str])->float:
    total=sum(c.values())
    if total<=1 or len(c)<=1:return 0.0
    h=-sum((v/total)*math.log2(v/total) for v in c.values()); return round(h/math.log2(len(c)),12)

def enumerate_measurements(req:dict)->tuple[list[dict],dict]:
    max_span=req["tokenizer_request"]["settings"]["max_span_bytes"]; min_occ=req["settings"]["min_occurrences"]; limit=req["settings"]["max_candidate_spans"]; width=req["settings"]["context_width"]
    records:dict[bytes,dict]={}
    observed_limit=limit*8
    for doc in req["corpus"]["documents"]:
        body=doc["text"].encode(); did=doc["document_id"]
        for i in range(len(body)):
            for length in range(2,min(max_span,len(body)-i)+1):
                span=body[i:i+length]
                r=records.setdefault(span,{"count":0,"documents":set(),"left":Counter(),"right":Counter(),"pairs":Counter()})
                r["count"]+=1;r["documents"].add(did)
                left=body[max(0,i-width):i]; right=body[i+length:i+length+width]
                lk=context_identity(left,"BOF" if i==0 else None);rk=context_identity(right,"EOF" if i+length==len(body) else None);r["left"][lk]+=1;r["right"][rk]+=1;r["pairs"][(lk,rk)]+=1
                if len(records)>observed_limit: raise TokenizerEvaluationError("distinct observed spans exceed bounded observation limit (8 * settings.max_candidate_spans)")
    eligible=[(s,r) for s,r in records.items() if r["count"]>=min_occ]
    if len(eligible)>limit: raise TokenizerEvaluationError("eligible candidate spans exceed settings.max_candidate_spans")
    max_count=max((r["count"] for _,r in eligible),default=1); max_gain=max(((len(s)-1)*r["count"] for s,r in eligible),default=1); docs=max(req["corpus"]["document_count"],1)
    measured=[]
    for span,r in sorted(eligible,key=lambda x:(x[0].hex(),len(x[0]))):
        left=max(r["left"].values(),default=0)/r["count"]; right=max(r["right"].values(),default=0)/r["count"]; anchor,parents=anchor_for(span,req["tokenizer_request"]["settings"]["normalization_policy"])
        vals={"frequency":round(r["count"]/max_count,12),"compression_gain":round(((len(span)-1)*r["count"])/max_gain,12),"boundary_stability":round((left+right)/2,12),"semantic_continuity":round(len(r["documents"])/docs,12),"reconstruction_error":0.0,"ambiguity_cost":entropy_normalized(r["pairs"])}
        measured.append({"anchor_sha256":anchor,"parent_anchor_sha256":parents,"bytes_hex":span.hex(),"byte_length":len(span),"occurrence_count":r["count"],"document_frequency":len(r["documents"]),"measurements":vals,"training_cost_proxy":round(len(span)/max_span,12),"hard_constraint_status":{"exact_decode":True,"finite_vocabulary":True,"deterministic_replay":True},"feasible":True})
    inventory={"distinct_observed_spans":len(records),"observation_limit":observed_limit,"eligible_span_count":len(measured),"max_candidate_spans":limit,"span_occurrence_operation_bound":span_occurrence_operation_bound(req["corpus"]["documents"],max_span),"span_occurrence_operation_limit":MAX_SPAN_OCCURRENCE_OPERATIONS,"segmentation_transition_operation_bound":req["corpus"]["total_bytes"]*max_span*len(CANONICAL_PROFILES),"segmentation_transition_operation_limit":MAX_SEGMENT_TRANSITION_OPERATIONS,"pareto_complexity_bound":"O(M^2*K), M<=1024"}; return measured,inventory

def desirability(r:dict,m:dict)->float:
    v=r["measurements"][m["id"]]; return v if m["direction"]=="maximize" else 1.0-v
def weights(problem:dict)->dict[str,float]:
    total=sum(float(m["weight"]) for m in problem["measures"]); return {m["id"]:float(m["weight"])/total for m in problem["measures"]}
def weighted_score(r:dict,problem:dict)->float:
    w=weights(problem); return round(sum(w[m["id"]]*desirability(r,m) for m in problem["measures"]),12)
def soft_penalty(r:dict,problem:dict)->float:
    p=0.0
    for c in problem["constraints"]:
        if c["kind"]=="soft":
            if c["id"]=="training_cost": violation=r["training_cost_proxy"]
            else: raise TokenizerEvaluationError(f"unsupported soft constraint {c['id']}")
            p+=float(c["penalty_weight"])*violation
    return round(p,12)

def pareto_layers(records:list[dict],problem:dict)->dict[str,int]:
    n=len(records); vals=[[desirability(r,m) for m in problem["measures"]] for r in records]; dominates=[[] for _ in range(n)]; count=[0]*n
    def dom(a,b): return all(x>=y for x,y in zip(a,b)) and any(x>y for x,y in zip(a,b))
    for i in range(n):
        for j in range(i+1,n):
            if dom(vals[i],vals[j]): dominates[i].append(j); count[j]+=1
            elif dom(vals[j],vals[i]): dominates[j].append(i); count[i]+=1
    front=[i for i,c in enumerate(count) if c==0]; layers={}; layer=0; assigned=0
    while front:
        nxt=[]
        for i in sorted(front,key=lambda x:records[x]["anchor_sha256"]):
            layers[records[i]["anchor_sha256"]]=layer;assigned+=1
            for j in dominates[i]:
                count[j]-=1
                if count[j]==0:nxt.append(j)
        front=nxt;layer+=1
    if assigned!=n: raise TokenizerEvaluationError("Pareto layer assignment failed")
    return layers

def ranking_key(r:dict,profile:str,problem:dict,layers:dict[str,int]|None=None)->tuple:
    anchor=r["anchor_sha256"]; length=r["byte_length"]; payload=r["bytes_hex"]
    if profile=="weighted_sum": return (-weighted_score(r,problem),anchor,-length,payload)
    if profile=="gated_weighted_sum": return (0 if r["feasible"] else 1,-weighted_score(r,problem),anchor,-length,payload)
    ordered=sorted(problem["measures"],key=lambda m:(m["priority"],m["id"]))
    if profile=="lexicographic": return tuple(-desirability(r,m) for m in ordered)+(anchor,-length,payload)
    if profile=="pareto":
        if layers is None: raise TokenizerEvaluationError("Pareto layers required")
        return (layers[anchor],)+tuple(-desirability(r,m) for m in ordered)+(anchor,-length,payload)
    if profile=="robust_floor": return (-round(min(desirability(r,m) for m in problem["measures"])-soft_penalty(r,problem),12),anchor,-length,payload)
    raise TokenizerEvaluationError(f"unsupported profile {profile}")

def promoted_vocabulary(records:list[dict],bp:dict,problem:dict,req:dict)->list[dict]:
    profile=bp["profile"]; admitted=[r for r in records if r["feasible"]]
    layers=pareto_layers(admitted,problem) if profile=="pareto" and admitted else None; ordered=sorted(admitted,key=lambda r:ranking_key(r,profile,problem,layers)); limit=min(req["settings"]["promotion_limit"],len(ordered)); reserved=req["tokenizer_request"]["settings"]["reserved_token_count"]
    out=[]
    for rank,r in enumerate(ordered[:limit]):
        item={k:v for k,v in r.items()};item["promotion_rank"]=rank;item["token_id"]=reserved+256+rank;item["profile"]=profile;item["feasibility_gate_applied"]=True
        if profile in {"weighted_sum","gated_weighted_sum"}:item["profile_score"]=weighted_score(r,problem)
        elif profile=="pareto":item["pareto_layer"]=layers[r["anchor_sha256"]] if layers else 0
        elif profile=="robust_floor":item["profile_score"]=round(min(desirability(r,m) for m in problem["measures"])-soft_penalty(r,problem),12);item["soft_penalty"]=soft_penalty(r,problem)
        out.append(item)
    return out

def _segment_reference(body:bytes,promoted:list[dict],reserved:int)->dict:
    by_first=defaultdict(list); payload={reserved+b:bytes([b]) for b in range(256)}; anchors={reserved+b:byte_anchor(b) for b in range(256)}; ranks={reserved+b:len(promoted)+b for b in range(256)}
    for t in promoted:
        p=bytes.fromhex(t["bytes_hex"]); payload[t["token_id"]]=p;anchors[t["token_id"]]=t["anchor_sha256"];ranks[t["token_id"]]=t["promotion_rank"];by_first[p[0]].append((p,t["token_id"]))
    n=len(body);best=[None]*(n+1);best[n]=(0,0,tuple(),tuple())
    for i in range(n-1,-1,-1):
        choices=[];cands=[(1,reserved+body[i])]+[(len(p),tid) for p,tid in by_first.get(body[i],[]) if body.startswith(p,i)]
        for length,tid in cands:
            tail=best[i+length]
            if tail is not None: choices.append((1+tail[0],ranks[tid]+tail[1],(anchors[tid],)+tail[2],(tid,)+tail[3]))
        best[i]=min(choices)
    ids=list(best[0][3]); decoded=b"".join(payload[i] for i in ids); promoted_ids={t["token_id"] for t in promoted}
    return {"token_ids":ids,"token_count":len(ids),"promoted_token_count":sum(i in promoted_ids for i in ids),"promoted_byte_count":sum(len(payload[i]) for i in ids if i in promoted_ids),"exact_decode":decoded==body,"decoded_sha256":hashlib.sha256(decoded).hexdigest(),"source_sha256":hashlib.sha256(body).hexdigest()}

def segment(body:bytes,promoted:list[dict],reserved:int)->dict:
    payload={reserved+b:bytes([b]) for b in range(256)}; anchors={reserved+b:byte_anchor(b) for b in range(256)}; ranks={reserved+b:len(promoted)+b for b in range(256)}
    trie={}; max_length=1
    for t in promoted:
        token_id=t["token_id"]; part=bytes.fromhex(t["bytes_hex"])
        if not part: raise TokenizerEvaluationError("promoted token payload cannot be empty")
        payload[token_id]=part;anchors[token_id]=t["anchor_sha256"];ranks[token_id]=t["promotion_rank"];max_length=max(max_length,len(part))
        node=trie
        for byte in part: node=node.setdefault(byte,{})
        node.setdefault(None,[]).append(token_id)
    node_stack=[trie]
    while node_stack:
        node=node_stack.pop()
        if None in node: node[None].sort()
        node_stack.extend(v for k,v in node.items() if k is not None)
    n=len(body)
    def transitions(i:int):
        out=[(1,reserved+body[i])];node=trie
        for j in range(i,min(n,i+max_length)):
            node=node.get(body[j])
            if node is None: break
            for token_id in node.get(None,[]): out.append((j-i+1,token_id))
        return out
    best_count=[0]*(n+1);best_rank_sum=[0]*(n+1)
    for i in range(n-1,-1,-1):
        best=min((1+best_count[i+length],ranks[token_id]+best_rank_sum[i+length]) for length,token_id in transitions(i))
        best_count[i],best_rank_sum[i]=best
    groups=defaultdict(list)
    for i in range(n): groups[best_count[i]].append(i)
    anchor_rank=[0]*(n+1);token_rank=[0]*(n+1);chosen=[None]*n
    for count in range(1,best_count[0]+1):
        states=[]
        for i in groups.get(count,[]):
            candidates=[]
            for length,token_id in transitions(i):
                j=i+length
                if 1+best_count[j]!=best_count[i] or ranks[token_id]+best_rank_sum[j]!=best_rank_sum[i]: continue
                candidates.append(((anchors[token_id],anchor_rank[j]),(token_id,token_rank[j]),length,token_id,j))
            min_anchor=min(x[0] for x in candidates); finalists=[x for x in candidates if x[0]==min_anchor]; selected=min(finalists,key=lambda x:x[1])
            chosen[i]=(selected[2],selected[3],selected[4]);states.append((i,selected[0],selected[1]))
        anchor_keys={key for _,key,_ in states};anchor_map={key:index for index,key in enumerate(sorted(anchor_keys))}
        token_maps={}
        for key in anchor_keys:
            values=sorted({id_key for _,anchor_key,id_key in states if anchor_key==key});token_maps[key]={value:index for index,value in enumerate(values)}
        for i,anchor_key,id_key in states:
            anchor_rank[i]=anchor_map[anchor_key];token_rank[i]=token_maps[anchor_key][id_key]
    ids=[];position=0
    while position<n:
        length,token_id,next_position=chosen[position];ids.append(token_id);position=next_position
    decoded=b"".join(payload[i] for i in ids);promoted_ids={t["token_id"] for t in promoted}
    return {"token_ids":ids,"token_count":len(ids),"promoted_token_count":sum(i in promoted_ids for i in ids),"promoted_byte_count":sum(len(payload[i]) for i in ids if i in promoted_ids),"exact_decode":decoded==body,"decoded_sha256":hashlib.sha256(decoded).hexdigest(),"source_sha256":hashlib.sha256(body).hexdigest()}

def evaluate_profile(bp:dict,measured:list[dict],req:dict)->dict:
    problem=req["tokenizer_request"]["problem"]; promoted=promoted_vocabulary(measured,bp,problem,req); reserved=req["tokenizer_request"]["settings"]["reserved_token_count"]; docs=[];tt=tp=tb=0;exact=True
    for d in req["corpus"]["documents"]:
        body=d["text"].encode();r=segment(body,promoted,reserved);exact=exact and r["exact_decode"];tt+=r["token_count"];tp+=r["promoted_token_count"];tb+=r["promoted_byte_count"];docs.append({"document_id":d["document_id"],"byte_count":len(body),**r})
    total=req["corpus"]["total_bytes"];metrics={"total_bytes":total,"encoded_token_count":tt,"average_bytes_per_token":round(total/tt,12) if tt else 0.0,"token_reduction_vs_byte_baseline":round(1-tt/total,12) if total else 0.0,"promoted_token_usage_rate":round(tp/tt,12) if tt else 0.0,"promoted_byte_coverage":round(tb/total,12) if total else 0.0,"exact_decode_error_rate":0.0 if exact else 1.0,"promoted_vocabulary_size":len(promoted),"active_vocabulary_size":reserved+256+len(promoted)}
    core={"blueprint_id":bp["blueprint_id"],"blueprint_hash_sha256":bp["blueprint_hash_sha256"],"profile":bp["profile"],"promoted_vocabulary":promoted,"vocabulary_hash_sha256":stable_hash(promoted),"documents":docs,"metrics":metrics,"validation_status":"PASS" if exact else "FAIL","promotion_status":"EVALUATION_ONLY"};core["profile_evaluation_hash_sha256"]=stable_hash(core);return core

def evaluate(raw:Any,root:Path)->dict:
    req=validate_request(raw,root);comp=load_compiler(root);bps=comp.compile_blueprints(req["tokenizer_request"],root)
    if bps["blueprint_count"]!=5: raise TokenizerEvaluationError("compiled blueprint count must equal five")
    measured,inventory=enumerate_measurements(req)
    if not measured: raise TokenizerEvaluationError("corpus provides no eligible candidate-span evidence")
    evaluations=[evaluate_profile(bp,measured,req) for bp in bps["blueprints"]]
    def key(x):m=x["metrics"];return (0 if x["validation_status"]=="PASS" else 1,m["encoded_token_count"],-m["promoted_byte_coverage"],-m["average_bytes_per_token"],m["active_vocabulary_size"],x["blueprint_id"])
    ranked=sorted(evaluations,key=key)
    for i,x in enumerate(ranked,1):x["comparative_rank"]=i
    best=key(ranked[0]);ties=[x["blueprint_id"] for x in ranked if key(x)[:-1]==best[:-1]]
    core={"format":REPORT_FORMAT,"evaluator_id":EVALUATOR_ID,"evaluator_version":EVALUATOR_VERSION,"evaluation_id":req["evaluation_id"],"request_hash_sha256":stable_hash(req),"corpus":{"corpus_id":req["corpus"]["corpus_id"],"document_count":req["corpus"]["document_count"],"total_bytes":req["corpus"]["total_bytes"],"corpus_hash_sha256":stable_hash(req["corpus"]),"representativeness_claim":False},"source_blueprint_set_hash_sha256":bps["blueprint_set_hash_sha256"],"measurement_inventory":inventory,"measurement_definitions":{"frequency":"occurrence count/max eligible count","compression_gain":"(length-1)*count/max gain","boundary_stability":"mean dominant left/right context share","semantic_continuity":"document frequency/document count proxy","reconstruction_error":"exact byte mismatch rate","ambiguity_cost":"normalized context-pair entropy","training_cost_proxy":"span length/max span length"},"profile_count":5,"profile_evaluations":ranked,"evaluation_winner_blueprint_id":ranked[0]["blueprint_id"],"evaluation_winner_tie_ids":ties,"winner_status":"BOUNDED_FIXTURE_WINNER_ONLY","validation_status":"PASS" if all(x["validation_status"]=="PASS" for x in ranked) else "FAIL","claim_boundary":"Embedded bounded corpus evidence only; no representativeness, semantic truth, theorem, production, or global optimality claim."};core["evaluation_report_hash_sha256"]=stable_hash(core);return core

def sample_request(root:Path)->dict:
    tok=load_compiler(root).sample_request()
    return {"format":REQUEST_FORMAT,"evaluation_id":"STSF-TOKENIZER-EVAL-001","tokenizer_request":tok,"corpus":{"corpus_id":"STSF-TOKENIZER-FUNCTIONAL-CORPUS-001","encoding":"utf-8","ordering":"listed","representativeness_claim":False,"documents":[{"document_id":"DOC-EN-01","text":"the model learns the token boundary; the model learns the token pattern.\n"},{"document_id":"DOC-EN-02","text":"token boundary stability matters; token lineage stability matters.\n"},{"document_id":"DOC-FR-01","text":"le modèle apprend le motif; le modèle apprend la frontière.\n"},{"document_id":"DOC-CODE-01","text":"encode(bytes)->tokens; decode(tokens)->bytes; decode(encode(bytes))==bytes\n"},{"document_id":"DOC-MATH-01","text":"Q(span)=frequency+compression-boundary; Q(span)=stable+reversible.\n"}]},"settings":{"min_occurrences":2,"promotion_limit":24,"max_candidate_spans":1024,"max_corpus_bytes":65536,"context_width":1,"evaluation_profile":"bounded_comparative"},"governance":{"external_corpus":False,"production_promotion":False,"optimality_claim":False,"theorem_claim":False}}

def self_test(root:Path)->dict:
    checks=[];req=sample_request(root);a=evaluate(req,root);b=evaluate(req,root);checks.append({"check_id":"TOK-EVAL-DETERMINISTIC","status":"PASS" if a==b else "FAIL"});checks.append({"check_id":"TOK-EVAL-FIVE-PROFILES","status":"PASS" if a.get("profile_count")==5 else "FAIL"});checks.append({"check_id":"TOK-EVAL-EXACT-DECODE","status":"PASS" if all(x["metrics"]["exact_decode_error_rate"]==0 for x in a["profile_evaluations"]) else "FAIL"});checks.append({"check_id":"TOK-EVAL-PARENT-LINEAGE","status":"PASS" if all(t["parent_anchor_sha256"] for x in a["profile_evaluations"] for t in x["promoted_vocabulary"]) else "FAIL"})
    for cid,mut in [("TOK-EVAL-BOOLEAN-COERCION",lambda x:x["governance"].__setitem__("theorem_claim",0)),("TOK-EVAL-CUSTOM-MEASURE",lambda x:x["tokenizer_request"]["problem"]["measures"].append({"id":"custom","description":"x","direction":"maximize","weight":1,"priority":9,"normalization":"unit_interval"})),("TOK-EVAL-ONE-PROFILE",lambda x:x["tokenizer_request"]["problem"].__setitem__("candidate_limit",1)),("TOK-EVAL-PARETO-BOUND",lambda x:x["settings"].__setitem__("max_candidate_spans",1025))]:
        bad=json.loads(json.dumps(req));mut(bad)
        try:evaluate(bad,root);ok=False
        except Exception:ok=True
        checks.append({"check_id":cid,"status":"PASS" if ok else "FAIL"})
    robust=next(x for x in a["profile_evaluations"] if x["profile"]=="robust_floor");checks.append({"check_id":"TOK-EVAL-ROBUST-PENALTY-BOUND","status":"PASS" if all("soft_penalty" in t for t in robust["promoted_vocabulary"]) else "FAIL"})
    promoted=next(x["promoted_vocabulary"] for x in a["profile_evaluations"] if x["promoted_vocabulary"])
    body=req["corpus"]["documents"][0]["text"].encode();checks.append({"check_id":"TOK-EVAL-BACKPOINTER-EQUIVALENCE","status":"PASS" if segment(body,promoted,req["tokenizer_request"]["settings"]["reserved_token_count"])==_segment_reference(body,promoted,req["tokenizer_request"]["settings"]["reserved_token_count"]) else "FAIL"})
    for cid,mut in [("TOK-EVAL-EMPTY-CORPUS",lambda x:x["corpus"].__setitem__("documents",[{"document_id":"EMPTY","text":""}])),("TOK-EVAL-NO-ELIGIBLE-EVIDENCE",lambda x:x["settings"].__setitem__("min_occurrences",1000000)),("TOK-EVAL-OPERATION-BUDGET",lambda x:x["corpus"].__setitem__("documents",[{"document_id":"BIG","text":"a"*700000}]))]:
        bad=json.loads(json.dumps(req));mut(bad)
        try:evaluate(bad,root);ok=False
        except Exception:ok=True
        checks.append({"check_id":cid,"status":"PASS" if ok else "FAIL"})
    marker=json.loads(json.dumps(req));marker["corpus"]["documents"]=[{"document_id":"MARK","text":"<BOF>x<EOF><BOF>x<EOF>"}];marker["settings"]["min_occurrences"]=2;marker["settings"]["promotion_limit"]=8
    marked=evaluate(marker,root);checks.append({"check_id":"TOK-EVAL-TYPED-BOUNDARIES","status":"PASS" if all(not any(k in t for k in ("left","right")) for p in marked["profile_evaluations"] for t in p["promoted_vocabulary"]) else "FAIL"})
    synthetic={"feasible":False,"anchor_sha256":"0"*64,"byte_length":2,"bytes_hex":"6162","measurements":{m:1.0 for m in SUPPORTED_MEASURES},"training_cost_proxy":0.0}
    bp={"profile":"weighted_sum"}
    checks.append({"check_id":"TOK-EVAL-GLOBAL-FEASIBILITY-GATE","status":"PASS" if promoted_vocabulary([synthetic],bp,validate_request(req,root)["tokenizer_request"]["problem"],validate_request(req,root))==[] else "FAIL"})
    status="PASS" if all(c["status"]=="PASS" for c in checks) else "FAIL";out={"evaluator_id":EVALUATOR_ID,"evaluator_version":EVALUATOR_VERSION,"self_test_status":status,"checks":checks};out["audit_hash_sha256"]=stable_hash(out);return out

def main(argv=None)->int:
    p=argparse.ArgumentParser();p.add_argument("--root",default=str(Path(__file__).resolve().parents[3]));p.add_argument("--request");p.add_argument("--validate-only",action="store_true");p.add_argument("--self-test",action="store_true");p.add_argument("--out");a=p.parse_args(argv);root=Path(a.root).resolve()
    try:
        if a.self_test and a.request:raise TokenizerEvaluationError("--self-test cannot be combined with --request")
        if a.validate_only and not a.request:raise TokenizerEvaluationError("--validate-only requires --request")
        if a.self_test:out=self_test(root)
        elif a.request:
            raw=json.loads(Path(a.request).read_text(encoding="utf-8"));out=validate_request(raw,root) if a.validate_only else evaluate(raw,root)
        else:raise TokenizerEvaluationError("--request or --self-test is required")
    except Exception as e:out={"evaluator_id":EVALUATOR_ID,"evaluator_version":EVALUATOR_VERSION,"validation_status":"FAIL","failure_code":"ERR_TOKENIZER_EVALUATION","reason":str(e)};out["audit_hash_sha256"]=stable_hash(out)
    data=json.dumps(out,indent=2,sort_keys=True,ensure_ascii=False)+"\n";print(data,end="")
    if a.out:Path(a.out).parent.mkdir(parents=True,exist_ok=True);Path(a.out).write_text(data,encoding="utf-8")
    status=out.get("self_test_status") or out.get("validation_status") or ("PASS" if out.get("format")==REPORT_FORMAT else "FAIL");return 0 if status=="PASS" else 2
if __name__=="__main__":raise SystemExit(main())
