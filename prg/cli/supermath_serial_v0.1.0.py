#!/usr/bin/env python3
"""Supermath serial v0.1.0: bounded, sequential local JSON-lines transport."""
import argparse, importlib.util, json, re, sys
from pathlib import Path
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[2]
VERSION='0.1.0'
REQUEST_FORMAT='supermath-serial-request/v1'
RESPONSE_FORMAT='supermath-serial-response/v1'
MAX_FRAME_BYTES=16*1024*1024  # includes newline
MAX_RESPONSE_BYTES=32*1024*1024  # includes newline; wire limit, not RSS limit
ID=re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}')

def load(root,path,name):
    spec=importlib.util.spec_from_file_location(name,root/path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module

def encode(obj):
    return json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode('utf-8','strict')

def response(rid,result=None,code=None):
    return {'format':RESPONSE_FORMAT,'serial_version':VERSION,'request_id':rid,'validation_status':'FAIL' if code else 'PASS','result':result,'failure_code':code,'execution_authorized':False,'mutation_authorized':False}

class Session:
    def __init__(self,root=ROOT):
        root=Path(root).resolve()
        self.decoder=load(root,'prg/validation/supermath_strict_json_v0.1.0.py','serial_decoder')
        self.router_module=load(root,'prg/routing/supermath_program_router_v0.1.0.py','serial_router')
        self.router=self.router_module.Router(root)
    def handle(self,raw):
        try:obj=self.decoder.loads(raw)
        except (ValueError,TypeError,RecursionError,UnicodeError):return response(None,code='ERR_SERIAL_JSON')
        if not isinstance(obj,dict):return response(None,code='ERR_SERIAL_ENVELOPE')
        rid=obj.get('request_id')
        if not isinstance(rid,str) or not ID.fullmatch(rid):return response(None,code='ERR_SERIAL_ENVELOPE')
        if set(obj)!={'format','request_id','operation','payload'} or obj['format']!=REQUEST_FORMAT or not isinstance(obj['payload'],dict):return response(rid,code='ERR_SERIAL_ENVELOPE')
        op=obj['operation']
        if not isinstance(op,str) or op not in self.router_module.OPERATIONS:return response(rid,code='ERR_SERIAL_OPERATION')
        payload=obj['payload'];key,_,_,limit=self.router_module.OPERATIONS[op]
        try:
            if limit is not None:
                if self.router.engine(key).MAX_BYTES!=limit:return response(rid,code='ERR_SERIAL_BINDING')
                if len(encode(payload))>limit:return response(rid,code='ERR_SERIAL_PAYLOAD_LIMIT')
            result=self.router.dispatch(op,payload)
            if not isinstance(result,dict) or result.get('validation_status','PASS')!='PASS':return response(rid,code='ERR_SERIAL_MATH')
            return response(rid,result=result)
        except (ValueError,TypeError,KeyError,OverflowError,RecursionError,UnicodeError):return response(rid,code='ERR_SERIAL_MATH')
        except Exception:return response(rid,code='ERR_SERIAL_INTERNAL')

def emit(sink,record):
    try:data=encode(record)+b'\n'
    except (ValueError,TypeError,RecursionError,UnicodeError,OverflowError):data=encode(response(record['request_id'],code='ERR_SERIAL_RESULT'))+b'\n'
    if len(data)>MAX_RESPONSE_BYTES:data=encode(response(record['request_id'],code='ERR_SERIAL_RESULT_LIMIT'))+b'\n'
    sink.write(data);sink.flush()

def serve(source,sink,root=ROOT):
    session=Session(root)
    try:
        while True:
            raw=source.readline(MAX_FRAME_BYTES+1)
            if not raw:return 0
            if len(raw)>MAX_FRAME_BYTES:
                emit(sink,response(None,code='ERR_SERIAL_FRAME_LIMIT'));return 2
            if not raw.endswith(b'\n'):
                emit(sink,response(None,code='ERR_SERIAL_TRUNCATED'));return 2
            emit(sink,session.handle(raw));del raw
    except OSError:return 2

def main(argv=None):
    p=argparse.ArgumentParser(description='Sequential JSON-lines stdin/stdout. One request, one response; EOF ends the session. See STD-SUPERMATH-SERIAL-001 v0.1.0.')
    p.parse_args(argv)
    return serve(sys.stdin.buffer,sys.stdout.buffer)
if __name__=='__main__':raise SystemExit(main())
