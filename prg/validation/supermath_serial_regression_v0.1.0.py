"""Serial transport regression: actual pipe, closed envelopes, bounds and engine replay."""
import io,json,sys,subprocess,threading,queue,importlib.util,copy
from pathlib import Path
sys.dont_write_bytecode=True

def run(root):
    root=Path(root).resolve(); path=root/'prg/cli/supermath_serial_v0.1.0.py';spec=importlib.util.spec_from_file_location('serial_regression',path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    session=m.Session(root);checks=[]
    def ck(name,ok,**details):checks.append({'name':name,'passed':bool(ok),**details})
    def req(op,payload,rid='R1'):return {'format':m.REQUEST_FORMAT,'request_id':rid,'operation':op,'payload':payload}
    def frame(o):return m.encode(o)+b'\n'
    def serve(data):
        sink=io.BytesIO();rc=m.serve(io.BytesIO(data),sink,root);return rc,[json.loads(x) for x in sink.getvalue().splitlines()]
    cases={'construct':'fixtures/construction/tokenizer_problem_v0.1.0.json','validate_problem':'fixtures/construction/tokenizer_problem_v0.1.0.json','compile_tokenizer':'fixtures/tokenizer/tokenizer_math_request_v0.1.0.json','validate_tokenizer':'fixtures/tokenizer/tokenizer_math_request_v0.1.0.json','evaluate_tokenizer':'fixtures/tokenizer_eval/tokenizer_corpus_evaluation_request_v0.1.0.json','validate_evaluation':'fixtures/tokenizer_eval/tokenizer_corpus_evaluation_request_v0.1.0.json','adaptive_search':'fixtures/construction/adaptive_search_request_v0.1.0.json','scaled_search':'fixtures/construction/scaled_search_request_v0.1.0.json'}
    requests=[req(op,json.loads((root/p).read_text()),f'R{i}') for i,(op,p) in enumerate(cases.items())];data=b''.join(frame(x) for x in requests);rc,results=serve(data)
    ck('exactly eight fixed operations',set(cases)==set(session.router_module.OPERATIONS));ck('one response per frame',rc==0 and len(results)==len(requests))
    schema_module=m.load(root,'prg/validation/supermath_schema_validator_v0.1.2.py','serial_schema');sp=root/'schemas/interfaces/SupermathSerialRequest_v0.1.0.schema.json';rp=root/'schemas/interfaces/SupermathSerialResponse_v0.1.0.schema.json';ss=json.loads(sp.read_text());rs=json.loads(rp.read_text())
    for r,out in zip(requests,results):
        ck('engine result exact replay',out['request_id']==r['request_id'] and out['validation_status']=='PASS' and out['result']==session.router.dispatch(r['operation'],r['payload']),operation=r['operation'])
        ck('request and response schema',not schema_module.validate(r,ss,sp) and not schema_module.validate(out,rs,rp),operation=r['operation'])
    ck('authority always false',all(x['execution_authorized'] is False and x['mutation_authorized'] is False for x in results));ck('repeat deterministic',serve(data)==(rc,results));ck('clean EOF',serve(b'')==(0,[]))
    good=requests[-1];bad=[('duplicate',b'{"a":1,"a":2}\n','ERR_SERIAL_JSON'),('nested duplicate',b'{"x":{"k":1,"k":2}}\n','ERR_SERIAL_JSON'),('escaped duplicate',b'{"a":1,"\\u0061":2}\n','ERR_SERIAL_JSON'),('NaN',b'{"x":NaN}\n','ERR_SERIAL_JSON'),('overflow',b'{"x":1e999}\n','ERR_SERIAL_JSON'),('utf8',b'"\xff"\n','ERR_SERIAL_JSON'),('surrogate',b'"\\ud800"\n','ERR_SERIAL_JSON'),('syntax',b'{\n','ERR_SERIAL_JSON'),('empty line',b'\n','ERR_SERIAL_JSON'),('array',b'[]\n','ERR_SERIAL_ENVELOPE')]
    for name,changes,code in [('authority',{'mutation_authorized':True},'ERR_SERIAL_ENVELOPE'),('path',{'path':'/tmp/file'},'ERR_SERIAL_ENVELOPE'),('wrong format',{'format':'other'},'ERR_SERIAL_ENVELOPE'),('id newline',{'request_id':'x\n'},'ERR_SERIAL_ENVELOPE'),('id long',{'request_id':'x'*129},'ERR_SERIAL_ENVELOPE'),('unknown op',{'operation':'__import__'},'ERR_SERIAL_OPERATION'),('batch excluded',{'operation':'batch'},'ERR_SERIAL_OPERATION'),('bad op type',{'operation':[]},'ERR_SERIAL_OPERATION'),('payload type',{'payload':[]},'ERR_SERIAL_ENVELOPE'),('math invalid',{'payload':{}},'ERR_SERIAL_MATH')]:bad.append((name,frame({**good,**changes}),code))
    for name,raw,code in bad:
        rc,out=serve(raw+frame(good));ck('reject then recover',rc==0 and len(out)==2 and out[0]['failure_code']==code and out[0]['result'] is None and out[1]['validation_status']=='PASS' and not schema_module.validate(out[0],rs,rp),case=name)
    for op,limit in [('adaptive_search',262144),('scaled_search',8388608)]:
        rc,out=serve(frame(req(op,{'padding':'x'*limit})));ck('search payload budget',rc==0 and out[0]['failure_code']=='ERR_SERIAL_PAYLOAD_LIMIT',operation=op)
    rc,out=serve(frame(good)[:-1]);ck('truncated frame closes',rc==2 and len(out)==1 and out[0]['failure_code']=='ERR_SERIAL_TRUNCATED')
    # Exercise identical limit logic at the boundary without a 16 MiB CI allocation.
    original=m.MAX_FRAME_BYTES;m.MAX_FRAME_BYTES=128
    try:
        rc,out=serve(b' '*127+b'\n');ck('frame exact limit admitted to decoder',rc==0 and out[0]['failure_code']=='ERR_SERIAL_JSON')
        rc,out=serve(b' '*128+b'\n'+frame(good));ck('oversized frame closes without dispatch',rc==2 and len(out)==1 and out[0]['failure_code']=='ERR_SERIAL_FRAME_LIMIT')
    finally:m.MAX_FRAME_BYTES=original
    ck('wire limits',m.MAX_FRAME_BYTES==16777216 and m.MAX_RESPONSE_BYTES==33554432)
    original=m.MAX_RESPONSE_BYTES;m.MAX_RESPONSE_BYTES=512
    try:
        sink=io.BytesIO();m.emit(sink,m.response('R1',result={'data':'x'*1024}));ck('oversized result closed',json.loads(sink.getvalue())['failure_code']=='ERR_SERIAL_RESULT_LIMIT')
    finally:m.MAX_RESPONSE_BYTES=original
    cli=[sys.executable,str(root/'prg/cli/supermath_cli_v0.5.7.py'),'serial'];proc=subprocess.Popen(cli,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=root)
    try:
        # A daemon reader makes timeout failure bounded even on non-POSIX hosts.
        q=queue.Queue()
        def read():
            try:q.put(proc.stdout.readline())
            except Exception:q.put(b'')
        for r in [good,requests[-2]]:
            proc.stdin.write(frame(r));proc.stdin.flush();threading.Thread(target=read,daemon=True).start();line=q.get(timeout=15);out=json.loads(line);ck('live flushed response before EOF',out['request_id']==r['request_id'] and out['validation_status']=='PASS' and proc.poll() is None)
        proc.stdin.close();ck('CLI clean exit and no extra stdout',proc.wait(timeout=15)==0 and not proc.stdout.read() and not proc.stderr.read())
    except Exception as exc:ck('live pipe',False,error=type(exc).__name__)
    finally:
        if proc.poll() is None:proc.kill();proc.wait(timeout=5)
        for stream in (proc.stdin,proc.stdout,proc.stderr):stream.close()
    return {'validation_status':'PASS' if all(x['passed'] for x in checks) else 'FAIL','check_count':len(checks),'passed_count':sum(x['passed'] for x in checks),'checks':checks}
if __name__=='__main__':
    r=run(Path(sys.argv[1]));print(json.dumps(r,indent=2,sort_keys=True));raise SystemExit(r['validation_status']!='PASS')
