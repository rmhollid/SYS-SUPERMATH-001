#!/usr/bin/env python3
"""Small deterministic JSON Schema 2020-12 subset validator for Supermath."""
from __future__ import annotations

# Versioned byte-admission dependency; parsed exactly once before semantic admission.
import importlib.util as _strict_import, sys as _strict_sys
from pathlib import Path as _StrictPath
_strict_sys.dont_write_bytecode=True
_strict_spec=_strict_import.spec_from_file_location('supermath_strict_json_v010',_StrictPath(__file__).resolve().parents[2]/'prg/validation/supermath_strict_json_v0.1.0.py')
_strict_module=_strict_import.module_from_spec(_strict_spec)
_strict_spec.loader.exec_module(_strict_module)
strict_loads=_strict_module.loads
strict_read=_strict_module.read
import argparse, json, math, re, sys
from pathlib import Path
from typing import Any
sys.dont_write_bytecode=True
VERSION="0.1.2"
class SchemaError(ValueError): pass

def type_ok(v:Any,t:str)->bool:
    return {"object":lambda:isinstance(v,dict),"array":lambda:isinstance(v,list),"string":lambda:isinstance(v,str),"integer":lambda:isinstance(v,int) and not isinstance(v,bool),"number":lambda:(isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v)),"boolean":lambda:isinstance(v,bool),"null":lambda:v is None}[t]()

def resolve_ref(ref:str,base:Path)->tuple[dict,Path]:
    if ref.startswith('#'): raise SchemaError('fragment-only references are not supported')
    p=(base.parent/ref).resolve()
    try:d=strict_read(p)
    except Exception as e:raise SchemaError(f'unresolved $ref {ref}: {e}')
    return d,p

def validate(v:Any,s:dict,base:Path,path:str='$')->list[str]:
    errors=[]
    if '$ref' in s:
        try:rs,rp=resolve_ref(s['$ref'],base);return validate(v,rs,rp,path)
        except Exception as e:return [f'{path}: {e}']
    if 'allOf' in s:
        for part in s['allOf']:errors+=validate(v,part,base,path)
    if 'oneOf' in s:
        matches=[]
        for i,part in enumerate(s['oneOf']):
            part_errors=validate(v,part,base,path)
            if not part_errors:matches.append(i)
        if len(matches)!=1:errors.append(f'{path}: expected exactly one oneOf branch, matched {len(matches)}')
    if 'const' in s and v!=s['const']:errors.append(f'{path}: expected const {s["const"]!r}')
    if 'enum' in s and v not in s['enum']:errors.append(f'{path}: value not in enum')
    typ=s.get('type')
    if typ is not None:
        ts=typ if isinstance(typ,list) else [typ]
        if not any(type_ok(v,t) for t in ts):return errors+[f'{path}: expected type {typ}']
    if isinstance(v,dict):
        if len(v)<s.get('minProperties',0):errors.append(f'{path}: too few properties')
        if 'maxProperties' in s and len(v)>s['maxProperties']:errors.append(f'{path}: too many properties')
        req=s.get('required',[])
        for k in req:
            if k not in v:errors.append(f'{path}: missing required field {k}')
        props=s.get('properties',{})
        if s.get('additionalProperties') is False:
            for k in v:
                if k not in props:errors.append(f'{path}: unsupported field {k}')
        for k,sub in props.items():
            if k in v:errors+=validate(v[k],sub,base,f'{path}.{k}')
    if isinstance(v,list):
        if len(v)<s.get('minItems',0):errors.append(f'{path}: too few items')
        if 'maxItems' in s and len(v)>s['maxItems']:errors.append(f'{path}: too many items')
        if s.get('uniqueItems'):
            enc=[json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False) for x in v]
            if len(enc)!=len(set(enc)):errors.append(f'{path}: items are not unique')
        if isinstance(s.get('items'),dict):
            for i,x in enumerate(v):errors+=validate(x,s['items'],base,f'{path}[{i}]')
    if isinstance(v,str):
        if len(v)<s.get('minLength',0):errors.append(f'{path}: string too short')
        if 'maxLength' in s and len(v)>s['maxLength']:errors.append(f'{path}: string too long')
        if 'pattern' in s and re.search(s['pattern'],v) is None:errors.append(f'{path}: pattern mismatch')
    if isinstance(v,(int,float)) and not isinstance(v,bool):
        if 'minimum' in s and v<s['minimum']:errors.append(f'{path}: below minimum')
        if 'maximum' in s and v>s['maximum']:errors.append(f'{path}: above maximum')
        if 'exclusiveMinimum' in s and v<=s['exclusiveMinimum']:errors.append(f'{path}: not above exclusiveMinimum')
    if 'if' in s:
        if not validate(v,s['if'],base,path) and 'then' in s:errors+=validate(v,s['then'],base,path)
    return errors

def semantic(instance:Any,title:str)->list[str]:
    e=[]
    if not isinstance(instance,dict):return e
    if title=='MathematicalCandidateSet' and instance.get('candidate_count')!=len(instance.get('candidates',[])):e.append('$.candidate_count: must equal candidates length')
    if title=='TokenizerMathBlueprintSet' and instance.get('blueprint_count')!=len(instance.get('blueprints',[])):e.append('$.blueprint_count: must equal blueprints length')
    if title=='TokenizerCorpusEvaluationReport':
        if instance.get('profile_count')!=5:e.append('$.profile_count: must equal 5')
        if len(instance.get('profile_evaluations',[]))!=5:e.append('$.profile_evaluations: must contain 5 records')
    return e

def run(schema_path:Path,instance_path:Path)->dict:
    schema=strict_read(schema_path);instance=strict_read(instance_path)
    errors=validate(instance,schema,schema_path)+semantic(instance,schema.get('title',''))
    return {'validator_id':'supermath_schema_validator','validator_version':VERSION,'schema':schema_path.name,'instance':instance_path.name,'validation_status':'PASS' if not errors else 'FAIL','errors':errors}

def self_test(root:Path)->dict:
    pairs=[
      ('schemas/construction/MathematicalProblemRecord.schema.json','fixtures/construction/tokenizer_problem_v0.1.0.json'),
      ('schemas/construction/MathematicalCandidateSet.schema.json','examples/construction/tokenizer_candidate_set_v0.1.0.json'),
      ('schemas/tokenizer/TokenizerMathRequest.schema.json','fixtures/tokenizer/tokenizer_math_request_v0.1.0.json'),
      ('schemas/tokenizer/TokenizerMathBlueprintSet.schema.json','examples/tokenizer/tokenizer_math_blueprint_set_v0.1.0.json'),
      ('schemas/tokenizer_eval/TokenizerCorpusEvaluationRequest.schema.json','fixtures/tokenizer_eval/tokenizer_corpus_evaluation_request_v0.1.0.json'),
      ('schemas/tokenizer_eval/TokenizerCorpusEvaluationReport.schema.json','examples/tokenizer_eval/tokenizer_corpus_evaluation_report_v0.1.0.json')]
    checks=[]
    for s,i in pairs:
      r=run(root/s,root/i);checks.append({'schema':s,'instance':i,'status':r['validation_status'],'errors':r['errors']})
    status='PASS' if all(x['status']=='PASS' for x in checks) else 'FAIL'
    return {'validator_id':'supermath_schema_validator','validator_version':VERSION,'self_test_status':status,'checks':checks}

def main(argv=None):
    p=argparse.ArgumentParser();p.add_argument('--root',default=str(Path(__file__).resolve().parents[2]));p.add_argument('--schema');p.add_argument('--instance');p.add_argument('--self-test',action='store_true');p.add_argument('--out');a=p.parse_args(argv);root=Path(a.root).resolve()
    try:
      if a.self_test and (a.schema or a.instance):raise ValueError('--self-test cannot be combined with --schema or --instance')
      if not a.self_test and (not a.schema or not a.instance):raise ValueError('--schema and --instance are required together')
      out=self_test(root) if a.self_test else run(Path(a.schema).resolve(),Path(a.instance).resolve())
    except Exception as e:out={'validator_id':'supermath_schema_validator','validator_version':VERSION,'validation_status':'FAIL','errors':[str(e)]}
    data=json.dumps(out,indent=2,sort_keys=True,ensure_ascii=False)+'\n';print(data,end='')
    if a.out:Path(a.out).parent.mkdir(parents=True,exist_ok=True);Path(a.out).write_text(data,encoding='utf-8')
    status=out.get('self_test_status') or out.get('validation_status');return 0 if status=='PASS' else 2
if __name__=='__main__':raise SystemExit(main())
