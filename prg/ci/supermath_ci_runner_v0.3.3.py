#!/usr/bin/env python3
"""Fresh-extraction CI for STD-SUPERMATH-001 v0.3.3."""
from __future__ import annotations
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
PACKAGE_ID='STD-SUPERMATH-001'; PACKAGE_VERSION='0.3.3'; RUNNER_ID='supermath_ci_runner'; RUNNER_VERSION='0.3.3'
def hbytes(value): return hashlib.sha256(value).hexdigest()
def stable(value): return hbytes(json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode())
def check(name,passed,**detail): return {'check_id':name,'status':'PASS' if passed else 'FAIL',**detail}
def runpy(root,relative,args):
    process=subprocess.run([sys.executable,str(root/relative),*args],cwd=root,text=True,capture_output=True); parsed=None
    try: parsed=json.loads(process.stdout)
    except Exception: pass
    return check('CI-RUN:'+relative+' '+' '.join(args),process.returncode==0,exit_code=process.returncode,stdout_json=parsed,stderr=process.stderr)

def run(root):
    checks=[]
    required=[
        'spec/STD-SUPERMATH-001_v0.3.3.txt','spec/runtime/SUPERMATH_CONSTRUCTION_ENGINE_v0.1.0.txt','spec/runtime/SUPERMATH_TOKENIZER_MATH_COMPILER_v0.1.0.txt','spec/runtime/SUPERMATH_TOKENIZER_CORPUS_EVALUATOR_v0.1.0.txt',
        'prg/engines/cpog_construction/supermath_construction_engine_v0.1.0.py','prg/engines/tokenizer_math/tokenizer_math_compiler_v0.1.0.py','prg/engines/tokenizer_eval/tokenizer_corpus_evaluator_v0.1.0.py',
        'prg/supermath_runtime_v0.3.3.py','prg/cli/supermath_cli_v0.3.1.py','prg/batch/supermath_batch_runner_v0.3.3.py',
        'schemas/tokenizer_eval/TokenizerCorpusEvaluationRequest.schema.json','schemas/tokenizer_eval/TokenizerCorpusEvaluationReport.schema.json',
        'fixtures/tokenizer_eval/tokenizer_corpus_evaluation_request_v0.1.0.json','fixtures/tokenizer_eval/tokenizer_corpus_evaluator_behavior_vectors_v0.1.0.json',
        'examples/tokenizer_eval/tokenizer_corpus_evaluation_report_v0.1.0.json','reports/validation/SUPERMATH_TOKENIZER_CORPUS_EVALUATOR_SELF_TEST_v0.3.3.json',
        'indexes/ARTIFACT_INDEX_v0.3.3.json','indexes/REPORT_INDEX_v0.3.3.json','indexes/RUNTIME_ENTRYPOINT_MAP_v0.3.3.json','indexes/SCHEMA_INDEX_v0.3.3.json','indexes/VALIDATION_INDEX_v0.3.3.json',
        'manifest/MANIFEST.json','manifest/MANIFEST.sha256','manifest/MANIFEST_FILE_HASHES_v0.3.3.sha256',
    ]
    missing=[item for item in required if not (root/item).is_file()]; checks.append(check('CI-REQUIRED-ARTIFACTS',not missing,missing=missing))
    bad=[]
    for path in (root/'schemas').rglob('*.json'):
        try: value=json.loads(path.read_text(encoding='utf-8')); valid=isinstance(value,dict) and value.get('type') in {'object','array'}
        except Exception: valid=False
        if not valid: bad.append(str(path.relative_to(root)))
    checks.append(check('CI-SCHEMAS-PARSE',not bad,offenders=bad))
    documents=[]; badspec=[]
    for path in (root/'spec').rglob('*.txt'):
        body=path.read_text(encoding='utf-8'); section_count=sum(1 for index in range(1,16) if f'# {index}.' in body); documents.append({'path':str(path.relative_to(root)),'sections':section_count})
        if section_count!=15: badspec.append(str(path.relative_to(root)))
    checks.append(check('CI-STSF-15-SECTIONS',not badspec,documents=documents,offenders=badspec))
    cache=[str(path.relative_to(root)) for path in root.rglob('*') if path.name=='__pycache__' or path.suffix=='.pyc']; checks.append(check('CI-NO-CACHE',not cache,offenders=cache))
    entry=json.loads((root/'indexes/RUNTIME_ENTRYPOINT_MAP_v0.3.3.json').read_text()); missing_entry=[value for value in entry['entrypoints'].values() if not (root/value).is_file()]; checks.append(check('CI-ENTRYPOINTS',not missing_entry,missing=missing_entry))
    artifact_index=json.loads((root/'indexes/ARTIFACT_INDEX_v0.3.3.json').read_text()); actual=sorted(str(path.relative_to(root)) for path in root.rglob('*') if path.is_file()); checks.append(check('CI-ARTIFACT-INDEX',artifact_index.get('artifacts')==actual and artifact_index.get('artifact_count')==len(actual),index_count=artifact_index.get('artifact_count'),actual_count=len(actual)))
    manifest=json.loads((root/'manifest/MANIFEST.json').read_text()); exclusions=set(manifest.get('hash_exclusions',[])); expected=sorted(item for item in actual if item not in exclusions); listed=[item['path'] for item in manifest.get('artifacts',[])]; hash_bad=[]
    for record in manifest.get('artifacts',[]):
        path=root/record['path']
        if not path.is_file() or hbytes(path.read_bytes())!=record['sha256']: hash_bad.append(record['path'])
    checks.append(check('CI-MANIFEST-PAYLOAD',listed==expected and not hash_bad,expected_count=len(expected),listed_count=len(listed),hash_mismatches=hash_bad,exclusions=sorted(exclusions)))
    line=(root/'manifest/MANIFEST.sha256').read_text().strip().split(); manifest_hash=hbytes((root/'manifest/MANIFEST.json').read_bytes()); checks.append(check('CI-MANIFEST-OBJECT',len(line)>=2 and line[0]==manifest_hash and line[-1]=='MANIFEST.json',observed=line[0] if line else None,expected=manifest_hash))
    file_hashes={line.split(None,1)[1].strip():line.split(None,1)[0] for line in (root/'manifest/MANIFEST_FILE_HASHES_v0.3.3.sha256').read_text().splitlines() if line.strip()}; checks.append(check('CI-FILE-HASH-LIST',sorted(file_hashes)==expected and all(file_hashes[path]==hbytes((root/path).read_bytes()) for path in expected),entry_count=len(file_hashes)))
    checks += [
        runpy(root,'prg/engines/cpog_construction/supermath_construction_engine_v0.1.0.py',['--self-test']),
        runpy(root,'prg/engines/tokenizer_math/tokenizer_math_compiler_v0.1.0.py',['--root',str(root),'--self-test']),
        runpy(root,'prg/engines/tokenizer_eval/tokenizer_corpus_evaluator_v0.1.0.py',['--root',str(root),'--self-test']),
        runpy(root,'prg/supermath_runtime_v0.3.3.py',['--root',str(root),'--self-test']),
        runpy(root,'prg/batch/supermath_batch_runner_v0.3.3.py',['--self-test']),
        runpy(root,'prg/cli/supermath_cli_v0.3.1.py',['compile-tokenizer','--request',str(root/'fixtures/tokenizer/tokenizer_math_request_v0.1.0.json')]),
        runpy(root,'prg/cli/supermath_cli_v0.3.1.py',['evaluate-tokenizer','--request',str(root/'fixtures/tokenizer_eval/tokenizer_corpus_evaluation_request_v0.1.0.json')]),
    ]
    process=subprocess.run([sys.executable,str(root/'prg/engines/cpog_construction/supermath_construction_engine_v0.1.0.py'),'--problem',str(root/'fixtures/construction/tokenizer_problem_v0.1.0.json')],text=True,capture_output=True); generated=json.loads(process.stdout) if process.returncode==0 else {}; canonical=json.loads((root/'examples/construction/tokenizer_candidate_set_v0.1.0.json').read_text()); checks.append(check('CI-GENERIC-TOKENIZER-REPLAY',process.returncode==0 and generated==canonical and generated.get('candidate_count')==5,candidate_count=generated.get('candidate_count')))
    process=subprocess.run([sys.executable,str(root/'prg/engines/tokenizer_math/tokenizer_math_compiler_v0.1.0.py'),'--root',str(root),'--request',str(root/'fixtures/tokenizer/tokenizer_math_request_v0.1.0.json')],text=True,capture_output=True); generated=json.loads(process.stdout) if process.returncode==0 else {}; canonical=json.loads((root/'examples/tokenizer/tokenizer_math_blueprint_set_v0.1.0.json').read_text()); object_counts=[len(item.get('mathematical_objects',[])) for item in generated.get('blueprints',[])]; checks.append(check('CI-TOKENIZER-BLUEPRINT-REPLAY',process.returncode==0 and generated==canonical and generated.get('blueprint_count')==5 and object_counts==[12]*5,blueprint_count=generated.get('blueprint_count'),object_counts=object_counts))
    process=subprocess.run([sys.executable,str(root/'prg/engines/tokenizer_eval/tokenizer_corpus_evaluator_v0.1.0.py'),'--root',str(root),'--request',str(root/'fixtures/tokenizer_eval/tokenizer_corpus_evaluation_request_v0.1.0.json')],text=True,capture_output=True); generated=json.loads(process.stdout) if process.returncode==0 else {}; canonical=json.loads((root/'examples/tokenizer_eval/tokenizer_corpus_evaluation_report_v0.1.0.json').read_text()); exact=all(item.get('metrics',{}).get('exact_decode_error_rate')==0.0 for item in generated.get('profile_evaluations',[])); checks.append(check('CI-TOKENIZER-EVALUATION-REPLAY',process.returncode==0 and generated==canonical and generated.get('profile_count')==5 and exact and bool(generated.get('evaluation_winner_blueprint_id')),profile_count=generated.get('profile_count'),winner=generated.get('evaluation_winner_blueprint_id'),exact_decode=exact))
    status='PASS' if all(item['status']=='PASS' for item in checks) else 'FAIL'; out={'package_id':PACKAGE_ID,'package_version':PACKAGE_VERSION,'runner_id':RUNNER_ID,'runner_version':RUNNER_VERSION,'ci_status':status,'checks':checks}; out['audit_hash_sha256']=stable(out); return out

def main(argv=None):
    parser=argparse.ArgumentParser(); parser.add_argument('--root',default=str(Path(__file__).resolve().parents[2])); parser.add_argument('--out'); args=parser.parse_args(argv); out=run(Path(args.root).resolve()); data=json.dumps(out,indent=2,sort_keys=True,ensure_ascii=False)+'\n'
    if args.out: Path(args.out).parent.mkdir(parents=True,exist_ok=True); Path(args.out).write_text(data,encoding='utf-8')
    print(data,end=''); return 0 if out['ci_status']=='PASS' else 2
if __name__=='__main__': raise SystemExit(main())
