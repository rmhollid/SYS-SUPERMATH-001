#!/usr/bin/env python3
"""Strict JSON entrypoint v0.1.0 for the unchanged mathematical engine."""

# Versioned byte-admission dependency; parsed exactly once before semantic admission.
import importlib.util as _strict_import, sys as _strict_sys
from pathlib import Path as _StrictPath
_strict_sys.dont_write_bytecode=True
_strict_spec=_strict_import.spec_from_file_location('supermath_strict_json_v010',_StrictPath(__file__).resolve().parents[2]/'prg/validation/supermath_strict_json_v0.1.0.py')
_strict_module=_strict_import.module_from_spec(_strict_spec)
_strict_spec.loader.exec_module(_strict_module)
strict_loads=_strict_module.loads
strict_read=_strict_module.read

import argparse, json, sys
from pathlib import Path
_engine_spec=_strict_import.spec_from_file_location('supermath_adaptive_search_algorithm',Path(__file__).resolve().parents[2]/'prg/engines/supermath_adaptive_search_v0.1.0.py')
_engine=_strict_import.module_from_spec(_engine_spec)
sys.modules[_engine_spec.name]=_engine
_engine_spec.loader.exec_module(_engine)
self_test=_engine.self_test
propose=_engine.propose
MAX_BYTES=_engine.MAX_BYTES

def main(argv=None):
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True);g.add_argument('--request');g.add_argument('--self-test',action='store_true');a=p.parse_args(argv)
    try:out=self_test() if a.self_test else propose(strict_read(Path(a.request),MAX_BYTES))
    except (ValueError,OSError,RecursionError,UnicodeError) as e:out={'validation_status':'FAIL','failure_code':'ERR_ADAPTIVE_SEARCH_INPUT','reason':str(e)}
    print(json.dumps(out,sort_keys=True,indent=2,allow_nan=False));return 0 if out.get('self_test_status',out.get('validation_status'))=='PASS' else 2
if __name__=='__main__':raise SystemExit(main())
