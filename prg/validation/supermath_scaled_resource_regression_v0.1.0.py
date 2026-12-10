"""Bounded regression for the scaled-search Cartesian iterator repair."""
import importlib.util, itertools, json, sys, tracemalloc
from pathlib import Path
sys.dont_write_bytecode=True

def load(root, path, name):
    spec=importlib.util.spec_from_file_location(name,root/path); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m

def run(root):
    old=load(root,'prg/engines/supermath_scaled_search_v0.1.0.py','old_scaled_regression')
    new=load(root,'prg/engines/supermath_scaled_search_v0.1.1.py','new_scaled_regression')
    checks=[]
    def check(name,ok,**extra): checks.append({'name':name,'passed':bool(ok),**extra})
    for sizes in [(2,),(2,3),(3,2,4),(2,2,2,2)]:
        expected=list(itertools.product(*(range(n) for n in sizes)))
        for cap in (0,1,3,len(expected),len(expected)+1):
            check('lex_order_and_limit',list(new.lexicographic_coordinates(sizes,cap))==expected[:cap],sizes=sizes,limit=cap)
    r=json.loads((root/'fixtures/construction/scaled_search_fallback_request_v0.1.0.json').read_text())
    tracemalloc.start()
    try:
        result=new.propose(r); _,peak=tracemalloc.get_traced_memory()
    finally: tracemalloc.stop()
    check('real_fallback_memory',result['candidate']['indices']==[0] and result['pool_evaluated']==1 and peak<2*1024*1024,peak_traced_bytes=peak)
    tracemalloc.start()
    try:
        points=list(new.lexicographic_coordinates([1000001]*64,4097)); _,peak=tracemalloc.get_traced_memory()
    finally: tracemalloc.stop()
    check('max_axis_bounded_iterator',len(points)==4097 and points[0]==(0,)*64 and points[-1]==(0,)*63+(4096,) and peak<4*1024*1024,peak_traced_bytes=peak)
    # Compare all result fields except the intentional version/digest change, over the native fixture and a small grid.
    def semantic(x):return {k:v for k,v in x.items() if k not in ('engine_version','audit_sha256')}
    sample=json.loads((root/'fixtures/construction/scaled_search_request_v0.1.0.json').read_text())
    check('fixture_equivalence',semantic(old.propose(sample))==semantic(new.propose(sample)))
    small={'format':'supermath-scaled-search-request/v1','axes':[{'name':'x','kind':'integer','lower':0,'upper':2,'points':3},{'name':'y','kind':'integer','lower':0,'upper':3,'points':4}],'objectives':[{'name':'loss','direction':'minimize','scale':1,'weight':1}],'constraints':[],'budget':12,'pool_size':16,'strategy':'balanced','observations':[]}
    for i in range(13):
        a=old.propose(small); b=new.propose(small);check('small_grid_replay',semantic(a)==semantic(b),trial=i)
        if a['candidate'] is not None:
            xy=a['candidate']['indices'];small['observations'].append({'indices':xy,'scores':[sum(x*x for x in xy)],'residuals':[]})
    return {'validation_status':'PASS' if all(c['passed'] for c in checks) else 'FAIL','check_count':len(checks),'checks':checks}
if __name__=='__main__':
    x=run(Path(sys.argv[1]).resolve());print(json.dumps(x,indent=2,sort_keys=True));raise SystemExit(0 if x['validation_status']=='PASS' else 2)
