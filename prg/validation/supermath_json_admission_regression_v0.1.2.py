#!/usr/bin/env python3
"""Operational entrypoint JSON byte-admission differential regression, v0.1.2."""
import json, sys, subprocess, tempfile, importlib.util, io, runpy, contextlib
from unittest.mock import patch
sys.dont_write_bytecode=True
from pathlib import Path

def run(root):
    ep=json.loads((root/'indexes/RUNTIME_ENTRYPOINT_MAP_v0.5.5.json').read_text())['entrypoints']
    prefix=lambda name:[sys.executable,str(root/ep[name]['path'])]
    cli=prefix('cli');runtime=prefix('runtime')
    rows=[]
    # Every externally supplied file/inline/stream JSON boundary, including schema definitions and references.
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/'input.json'; good_schema=Path(td)/'schema.json';good_schema.write_text('{"type":"object"}'); good_instance=Path(td)/'instance.json';good_instance.write_text('{}');ref_schema=Path(td)/'ref.json';ref_schema.write_text('{"$ref":"input.json"}')
        path=str(p)
        routes=[('runtime-record',runtime+['--record',path]),('runtime-construct',runtime+['--problem',path]),('runtime-validate-problem',runtime+['--problem',path,'--validate-problem']),('runtime-compile',runtime+['--tokenizer-request',path]),('runtime-validate-tokenizer',runtime+['--tokenizer-request',path,'--validate-tokenizer-request']),('runtime-evaluate',runtime+['--evaluation-request',path]),('runtime-validate-evaluation',runtime+['--evaluation-request',path,'--validate-evaluation-request']),('runtime-adaptive',runtime+['--adaptive-request',path]),('runtime-scaled',runtime+['--scaled-request',path]),('batch',prefix('batch')+['--job',path]),('schema-instance',prefix('schema_validator')+['--schema',str(good_schema),'--instance',path]),('schema-definition',prefix('schema_validator')+['--schema',path,'--instance',str(good_instance)]),('schema-ref',prefix('schema_validator')+['--schema',str(ref_schema),'--instance',str(good_instance)]),('hook-file',prefix('ai_hook')+['--request',path]),('governance-hook',prefix('ai_batch_governance')+['--ai-hook',path]),('governance-batch',prefix('ai_batch_governance')+['--batch-job',path]),('direct-construction',prefix('construction')+['--problem',path]),('direct-compiler',prefix('tokenizer_compiler')+['--request',path]),('direct-evaluator',prefix('tokenizer_evaluator')+['--request',path]),('direct-adaptive',prefix('adaptive_search')+['--request',path]),('direct-scaled',prefix('scaled_search')+['--request',path]),('generator-record',prefix('generator_flow')+['--record',path]),('generator-vectors',prefix('generator_flow')+['--vectors',path]),('protected-action-file',prefix('math_governance')+['--request-file',path])]
        cases=[('duplicate_nested',b'{"a":{"x":1,"x":2}}','duplicate JSON key'),('duplicate_escaped',b'{"a":1,"\\u0061":2}','duplicate JSON key'),('nonfinite',b'{"a":NaN}','nonfinite JSON number'),('infinity',b'{"a":Infinity}','nonfinite JSON number'),('overflow',b'{"a":1e999}','nonfinite JSON number'),('invalid_utf8',b'{"a":"\xff"}','utf-8'),('lone_surrogate',b'{"a":"\\ud800"}','surrogates not allowed'),('malformed',b'{"a":','Expecting value')]
        def check(route,case,cmd,raw,needle,stdin=None):
            if route.startswith('cli-'):
                r=subprocess.run(cmd,cwd=root,input=stdin,capture_output=True,timeout=20);rc,stdout,stderr=r.returncode,r.stdout.decode('utf-8','replace'),r.stderr.decode('utf-8','replace')
            else:
                out=io.StringIO();err=io.StringIO();inp=io.TextIOWrapper(io.BytesIO(stdin or b''),encoding='utf-8');rc=0
                with patch.object(sys,'argv',cmd[1:]),patch.object(sys,'stdin',inp),contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):
                    try:runpy.run_path(cmd[1],run_name='__main__')
                    except SystemExit as exc:rc=exc.code if isinstance(exc.code,int) else 1
                    except Exception as exc:rc=1;err.write(type(exc).__name__+': '+str(exc))
                stdout,stderr=out.getvalue(),err.getvalue()
            try:
                o=json.loads(stdout);failed=o.get('validation_status')=='FAIL' or o.get('decision')=='DENY';ok=rc!=0 and failed and needle.lower() in stdout.lower() and not stderr
            except Exception:ok=False
            rows.append({'surface':route,'case':case,'passed':ok,'returncode':rc,'mode':'subprocess' if route.startswith('cli-') else 'entrypoint_in_process',**({'stdout':stdout[:400],'stderr':stderr[:400]} if not ok else {})})
        # Exhaustive malformed syntax checks at the common decoder; one duplicate test per actual public route.
        spec=importlib.util.spec_from_file_location('strict_json_regression_decoder',root/'prg/validation/supermath_strict_json_v0.1.0.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        for case,raw,needle in cases:
            try:module.loads(raw);ok=False
            except (ValueError,UnicodeError,RecursionError) as exc:ok=needle.lower() in str(exc).lower()
            rows.append({'surface':'shared-decoder','case':case,'passed':ok})
        case,raw,needle=cases[0];p.write_bytes(raw)
        for route,cmd in routes:check(route,case,cmd,raw,needle)
        check('hook-stdin',case,prefix('ai_hook'),raw,needle,stdin=raw)
        for route,name,flag in [('protected-action-inline','math_governance','--request-json'),('continuity-inline','semantic_continuity','--json')]:check(route,case,prefix(name)+[flag,raw.decode('utf-8')],raw,needle)
        # Representative process-level byte and numeric failure pathways.
        for n,route,cmd in [(4,'runtime-record',runtime+['--record',path]),(5,'hook-stdin',prefix('ai_hook')),(6,'runtime-construct',runtime+['--problem',path])]:
            case,raw,needle=cases[n];p.write_bytes(raw);check(route,case,cmd,raw,needle,stdin=raw if route=='hook-stdin' else None)
        # Valid Unicode/numerical input at a schema boundary (including escaped surrogate pair).
        p.write_bytes(b'{"message":"\\ud83d\\ude00","n":1.25e2,"int":7}')
        r=subprocess.run(cli+['validate-schema','--schema',str(good_schema),'--instance',path],cwd=root,capture_output=True,timeout=20);rows.append({'surface':'cli-schema-instance','case':'valid_unicode_and_finite_numbers','passed':r.returncode==0 and json.loads(r.stdout).get('validation_status')=='PASS','returncode':r.returncode})
        # Real formerly accepted inputs; verify duplicate fields are caught before semantic logic.
        for label,fixture,args in [('construct','fixtures/construction/tokenizer_problem_v0.1.0.json',['construct','--problem']),('compile','fixtures/tokenizer/tokenizer_math_request_v0.1.0.json',['compile-tokenizer','--request']),('evaluate','fixtures/tokenizer_eval/tokenizer_corpus_evaluation_request_v0.1.0.json',['evaluate-tokenizer','--request']),('batch','fixtures/batch/sample_batch_job_v0.1.1.json',['batch','--job'])]:
            raw=(root/fixture).read_text();key=next(iter(json.loads(raw)));p.write_text('{'+json.dumps(key)+':null,'+raw.lstrip()[1:]);check('cli-'+label,'previously_accepted_duplicate',cli+args+[path],p.read_bytes(),'duplicate JSON key')
    return {'validation_status':'PASS' if all(x['passed'] for x in rows) else 'FAIL','check_count':len(rows),'passed_count':sum(x['passed'] for x in rows),'checks':rows}
if __name__=='__main__':
    root=Path(sys.argv[1]).resolve();r=run(root);print(json.dumps(r,sort_keys=True,indent=2));raise SystemExit(0 if r['validation_status']=='PASS' else 2)
