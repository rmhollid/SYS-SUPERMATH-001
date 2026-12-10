#!/usr/bin/env python3
"""Supermath bounded adaptive search; no external objectives are executed."""
import argparse, hashlib, itertools, json, math
from pathlib import Path
VERSION='0.1.0'
MAX_BYTES=262144
MAX_POINTS=4096
MAX_OBSERVATIONS=128
MAX_AXES=8

def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode('utf-8')

def digest(obj):
    return hashlib.sha256(canonical(obj)).hexdigest()

def unique_pairs(pairs):
    out={}
    for key,value in pairs:
        if key in out: raise ValueError('duplicate JSON key')
        out[key]=value
    return out

def read_request(path):
    with path.open('rb') as f: data=f.read(MAX_BYTES+1)
    if len(data)>MAX_BYTES: raise ValueError('request byte budget exceeded')
    return json.loads(data.decode('utf-8'), object_pairs_hook=unique_pairs, parse_constant=lambda _: (_ for _ in ()).throw(ValueError('nonfinite JSON')))

def fields(x,keys):
    if type(x) is not dict or set(x)!=set(keys): raise ValueError('closed record fields required')

def number(x):
    if type(x) not in (int,float) or not -1e12<=x<=1e12 or not math.isfinite(x): raise ValueError('bounded finite numeric value required')
    return float(x)

def validate(r):
    fields(r,('format','axes','direction','budget','observations'))
    if r['format']!='supermath-adaptive-search-request/v1' or r['direction'] not in ('minimize','maximize'): raise ValueError('unsupported format or objective direction')
    axes=r['axes']
    if type(axes) is not list or not 1<=len(axes)<=MAX_AXES: raise ValueError('axis count')
    names=set(); sizes=[]; count=1
    for a in axes:
        fields(a,('name','values')); name=a['name']; vs=a['values']
        if type(name) is not str or not 1<=len(name)<=64 or not name.isascii() or not name.isidentifier() or name in names: raise ValueError('axis identity')
        names.add(name)
        if type(vs) is not list or not 1<=len(vs)<=MAX_POINTS: raise ValueError('axis value count')
        v=[number(x) for x in vs]
        if any(x>=y for x,y in zip(v,v[1:])): raise ValueError('axis values must strictly increase')
        sizes.append(len(v));count*=len(v)
        if count>MAX_POINTS: raise ValueError('grid budget exceeded')
    budget=r['budget']
    if type(budget) is not int or not 1<=budget<=min(count,MAX_OBSERVATIONS): raise ValueError('observation budget')
    obs=r['observations']
    if type(obs) is not list or len(obs)>budget: raise ValueError('observation count')
    seen=set(); samples=[]
    for row in obs:
        fields(row,('indices','score')); idx=row['indices']
        if type(idx) is not list or len(idx)!=len(sizes) or any(type(i) is not int or not 0<=i<n for i,n in zip(idx,sizes)): raise ValueError('invalid lattice coordinate')
        t=tuple(idx)
        if t in seen: raise ValueError('duplicate observation')
        seen.add(t);samples.append((t,number(row['score'])))
    return sizes,count,samples,seen

def propose(r):
    sizes,count,samples,seen=validate(r); n=len(samples); sign=1 if r['direction']=='maximize' else -1
    axes=r['axes']; d=len(sizes)
    def values(idx): return {a['name']:a['values'][i] for a,i in zip(axes,idx)}
    def dist2(a,b): return sum(((i-j)/max(1,k-1))**2 for i,j,k in zip(a,b,sizes))/d
    best=min(samples,key=lambda p:(-sign*p[1],p[0])) if samples else None
    out={'format':'supermath-adaptive-search-result/v1','engine_version':VERSION,'request_sha256':digest(r),'validation_status':'PASS','grid_points':count,'observed_count':n,'remaining_budget':r['budget']-n,'best_observed':None if best is None else {'indices':list(best[0]),'values':values(best[0]),'score':best[1]},'candidate':None,'claim_boundary':'Proposal only; predictions are heuristic, no global optimum or execution authority.'}
    if n>=r['budget'] or n==count:
        out.update(status='COMPLETE',selection='BUDGET_EXHAUSTED' if n>=r['budget'] else 'GRID_EXHAUSTED')
    elif not n:
        idx=tuple((k-1)//2 for k in sizes);out.update(status='PROPOSED',selection='CENTER',candidate={'indices':list(idx),'values':values(idx),'predicted_score':None,'distance2':None})
    else:
        scores=[sign*s for _,s in samples]; lo=min(scores); hi=max(scores); span=hi-lo
        explore=n<2 or n%4==0 or span==0
        # Stable lexicographic traversal, at most MAX_POINTS * MAX_OBSERVATIONS * MAX_AXES distance operations.
        winner=None
        for idx in itertools.product(*(range(k) for k in sizes)):
            if idx in seen: continue
            near=sorted((dist2(idx,p),p,s) for p,s in samples)[:4]; nearest=near[0][0]
            weights=[1/max(dd,1e-12) for dd,_,_ in near]
            pred=sum(w*s for w,(_,_,s) in zip(weights,near))/sum(weights)
            merit=nearest if explore else ((sign*pred-lo)/span + 0.15*math.sqrt(nearest))
            key=(merit,nearest,tuple(-i for i in idx))
            if winner is None or key>winner[0]:winner=(key,idx,pred,nearest)
        _,idx,pred,nearest=winner
        out.update(status='PROPOSED',selection='EXPLORE' if explore else 'REFINE',candidate={'indices':list(idx),'values':values(idx),'predicted_score':pred,'distance2':nearest})
    out['audit_sha256']=digest(out);return out

def self_test():
    checks=[]
    def check(name,ok): checks.append({'id':name,'status':'PASS' if ok else 'FAIL'})
    def request(direction='minimize',budget=12):return {'format':'supermath-adaptive-search-request/v1','axes':[{'name':'x','values':list(range(21))}],'direction':direction,'budget':budget,'observations':[]}
    for direction in ('minimize','maximize'):
        r=request(direction); sign=1 if direction=='minimize' else -1; first=propose(r);check(direction+'_center',first['candidate']['indices']==[10]); replay=True
        for _ in range(r['budget']):
            a=propose(r);replay &= a==propose(r);i=a['candidate']['indices'][0];r['observations'].append({'indices':[i],'score':sign*(i-15)**2})
        final=propose(r);check(direction+'_replay',replay);check(direction+'_budget',final['status']=='COMPLETE' and final['candidate'] is None);check(direction+'_improvement',abs(final['best_observed']['score'])<=1);check(direction+'_unique',len({tuple(x['indices']) for x in r['observations']})==r['budget'])
    r=request();r['axes']=[{'name':'x','values':list(range(9))},{'name':'y','values':list(range(9))}];r['budget']=20
    for _ in range(r['budget']):
        p=propose(r)['candidate']['indices'];r['observations'].append({'indices':p,'score':(p[0]-6)**2+(p[1]-2)**2})
    check('two_dimensions',propose(r)['best_observed']['score']<=2)
    invalid=[]
    for patch in ({'extra':0},{'budget':True},{'budget':129},{'direction':'unknown'},{'axes':[{'name':'x','values':[0,0]}]},{'axes':[{'name':'x','values':[0,1]},{'name':'x','values':[0,1]}]},{'observations':[{'indices':[True],'score':0}]},{'observations':[{'indices':[21],'score':0}]},{'observations':[{'indices':[0],'score':float('nan')}]},{'observations':[{'indices':[0],'score':0},{'indices':[0],'score':1}]},{'axes':[{'name':'x','values':list(range(65))},{'name':'y','values':list(range(65))}]}):
        x=request();x.update(patch);invalid.append(x)
    for i,x in enumerate(invalid):
        try:propose(x);ok=False
        except ValueError:ok=True
        check('reject_'+str(i),ok)
    try:json.loads('{"x":1,"x":2}',object_pairs_hook=unique_pairs);ok=False
    except ValueError:ok=True
    check('duplicate_json_key',ok)
    return {'engine_version':VERSION,'self_test_status':'PASS' if all(c['status']=='PASS' for c in checks) else 'FAIL','check_count':len(checks),'checks':checks}

def main(argv=None):
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True);g.add_argument('--request');g.add_argument('--self-test',action='store_true');a=p.parse_args(argv)
    try:out=self_test() if a.self_test else propose(read_request(Path(a.request)))
    except (ValueError,OSError,RecursionError,UnicodeError) as e:out={'validation_status':'FAIL','failure_code':'ERR_ADAPTIVE_SEARCH_INPUT','reason':str(e)}
    print(json.dumps(out,sort_keys=True,indent=2,allow_nan=False));return 0 if out.get('self_test_status',out.get('validation_status'))=='PASS' else 2
if __name__=='__main__':raise SystemExit(main())
