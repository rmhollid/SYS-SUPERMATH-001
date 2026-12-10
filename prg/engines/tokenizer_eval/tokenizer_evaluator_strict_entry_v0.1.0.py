#!/usr/bin/env python3
"""Strict JSON entrypoint v0.1.0 for the unchanged mathematical engine."""

# Versioned byte-admission dependency; parsed exactly once before semantic admission.
import importlib.util as _strict_import, sys as _strict_sys
from pathlib import Path as _StrictPath
_strict_sys.dont_write_bytecode=True
_strict_spec=_strict_import.spec_from_file_location('supermath_strict_json_v010',_StrictPath(__file__).resolve().parents[3]/'prg/validation/supermath_strict_json_v0.1.0.py')
_strict_module=_strict_import.module_from_spec(_strict_spec)
_strict_spec.loader.exec_module(_strict_module)
strict_loads=_strict_module.loads
strict_read=_strict_module.read

import argparse, json, sys
from pathlib import Path
_engine_spec=_strict_import.spec_from_file_location('supermath_tokenizer_evaluator_algorithm',Path(__file__).resolve().parents[3]/'prg/engines/tokenizer_eval/tokenizer_corpus_evaluator_v0.1.3.py')
_engine=_strict_import.module_from_spec(_engine_spec)
sys.modules[_engine_spec.name]=_engine
_engine_spec.loader.exec_module(_engine)
TokenizerEvaluationError=_engine.TokenizerEvaluationError
self_test=_engine.self_test
validate_request=_engine.validate_request
evaluate=_engine.evaluate
EVALUATOR_ID=_engine.EVALUATOR_ID
EVALUATOR_VERSION=_engine.EVALUATOR_VERSION
stable_hash=_engine.stable_hash
REPORT_FORMAT=_engine.REPORT_FORMAT

def main(argv=None)->int:
    p=argparse.ArgumentParser();p.add_argument("--root",default=str(Path(__file__).resolve().parents[3]));p.add_argument("--request");p.add_argument("--validate-only",action="store_true");p.add_argument("--self-test",action="store_true");p.add_argument("--out");a=p.parse_args(argv);root=Path(a.root).resolve()
    try:
        if a.self_test and a.request:raise TokenizerEvaluationError("--self-test cannot be combined with --request")
        if a.validate_only and not a.request:raise TokenizerEvaluationError("--validate-only requires --request")
        if a.self_test:out=self_test(root)
        elif a.request:
            raw=strict_read(Path(a.request));out=validate_request(raw,root) if a.validate_only else evaluate(raw,root)
        else:raise TokenizerEvaluationError("--request or --self-test is required")
    except Exception as e:out={"evaluator_id":EVALUATOR_ID,"evaluator_version":EVALUATOR_VERSION,"validation_status":"FAIL","failure_code":"ERR_TOKENIZER_EVALUATION","reason":str(e)};out["audit_hash_sha256"]=stable_hash(out)
    data=json.dumps(out,indent=2,sort_keys=True,ensure_ascii=False)+"\n";print(data,end="")
    if a.out:Path(a.out).parent.mkdir(parents=True,exist_ok=True);Path(a.out).write_text(data,encoding="utf-8")
    status=out.get("self_test_status") or out.get("validation_status") or ("PASS" if out.get("format")==REPORT_FORMAT else "FAIL");return 0 if status=="PASS" else 2
if __name__=="__main__":raise SystemExit(main())
