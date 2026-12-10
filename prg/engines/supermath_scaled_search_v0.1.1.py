#!/usr/bin/env python3
"""Bounded implicit-lattice numerical proposal engine. No external objectives execute."""
import argparse, hashlib, heapq, json, math, random
from pathlib import Path
VERSION = '0.1.1'
MAX_BYTES = 8 * 1024 * 1024
MAX_AXES, MAX_POINTS_PER_AXIS, MAX_OBS = 64, 1_000_001, 4096
MAX_OBJECTIVES, MAX_CONSTRAINTS, MAX_POOL, MAX_REFERENCE = 8, 8, 512, 128

def canonical(x):
    return json.dumps(x, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode('utf-8')
def digest(x): return hashlib.sha256(canonical(x)).hexdigest()
def require(ok, reason):
    if not ok: raise ValueError(reason)
def fields(x, keys): require(type(x) is dict and set(x) == set(keys), 'closed record fields required')
def integer(x, lo, hi):
    require(type(x) is int and lo <= x <= hi, 'bounded integer required'); return x
def number(x, lo=-1e12, hi=1e12):
    require(type(x) in (float, int) and lo <= x <= hi and math.isfinite(x), 'bounded finite number required'); return float(x)
def vector(x, n):
    require(type(x) is list and len(x) == n, 'vector size'); return tuple(number(y) for y in x)
def pairs(items):
    out = {}
    for k,v in items:
        require(k not in out, 'duplicate JSON key'); out[k] = v
    return out
def reject_constant(x): raise ValueError('nonfinite JSON')
def read_request(path):
    import importlib.util, sys
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location('scaled_strict_json', Path(__file__).resolve().parents[2]/'prg/validation/supermath_strict_json_v0.1.0.py')
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module.read(path, MAX_BYTES)
def name(x, names):
    require(type(x) is str and 1 <= len(x) <= 64 and x.isascii() and x.isidentifier() and x not in names, 'unique ASCII identity'); names.add(x)

def validate(r):
    fields(r, ('format','axes','objectives','constraints','budget','pool_size','strategy','observations'))
    require(r['format']=='supermath-scaled-search-request/v1', 'format')
    require(r['strategy'] in ('balanced','explore','refine'), 'strategy')
    axes = r['axes']; require(type(axes) is list and 1<=len(axes)<=MAX_AXES, 'axis count')
    sizes=[]; names=set()
    for a in axes:
        fields(a,('name','kind','lower','upper','points')); name(a['name'],names)
        n=integer(a['points'],2,MAX_POINTS_PER_AXIS); lo=number(a['lower']); hi=number(a['upper']); require(lo<hi,'axis bounds')
        if a['kind']=='integer':
            require(type(a['lower']) is int and type(a['upper']) is int and (a['upper']-a['lower'])%(n-1)==0, 'integer lattice must have integral positive stride')
        elif a['kind']=='real':
            require((hi-lo)/(n-1)>2*math.ulp(max(abs(lo),abs(hi))), 'real lattice spacing is not distinguishable')
        else: raise ValueError('axis kind')
        sizes.append(n)
    total=math.prod(sizes); budget=integer(r['budget'],1,min(total,MAX_OBS)); pool=integer(r['pool_size'],16,MAX_POOL)
    objectives=r['objectives']; require(type(objectives) is list and 1<=len(objectives)<=MAX_OBJECTIVES,'objective count')
    names=set(); signs=[]; scales=[]; weights=[]
    for o in objectives:
        fields(o,('name','direction','scale','weight')); name(o['name'],names); require(o['direction'] in ('minimize','maximize'),'direction')
        signs.append(1 if o['direction']=='minimize' else -1); scales.append(number(o['scale'],1e-12,1e12)); weights.append(number(o['weight'],1e-12,1e6))
    constraints=r['constraints']; require(type(constraints) is list and len(constraints)<=MAX_CONSTRAINTS,'constraint count')
    cs=[]
    for c in constraints:
        fields(c,('name','scale')); name(c['name'],names); cs.append(number(c['scale'],1e-12,1e12))
    obs=r['observations']; require(type(obs) is list and len(obs)<=budget,'observation count'); seen=set(); rows=[]
    wsum=math.fsum(weights); normalized=[w/wsum for w in weights]
    for row in obs:
        fields(row,('indices','scores','residuals')); idx=row['indices']; require(type(idx) is list and len(idx)==len(sizes),'coordinate size')
        t=tuple(integer(i,0,n-1) for i,n in zip(idx,sizes)); require(t not in seen,'duplicate coordinate'); seen.add(t)
        scores=vector(row['scores'],len(objectives)); residuals=vector(row['residuals'],len(cs))
        loss=math.fsum(w*s*x/k for w,s,x,k in zip(normalized,signs,scores,scales)); violation=math.fsum(max(math.ulp(0.0),x/k) for x,k in zip(residuals,cs) if x>0)
        rows.append((t,loss,violation,scores,residuals))
    return sizes,total,budget,pool,rows,seen

def coordinate_values(axes,idx):
    out={}
    for a,i in zip(axes,idx):
        lo,hi,n=a['lower'],a['upper'],a['points']
        if a['kind']=='integer': out[a['name']]=lo+i*((hi-lo)//(n-1))
        else: out[a['name']]=lo if i==0 else hi if i==n-1 else lo+(hi-lo)*(i/(n-1))
    return out

def rank(row): return (row[2]>0,row[2],row[1],row[0])
def public(row,axes):
    return None if row is None else {'indices':list(row[0]),'values':coordinate_values(axes,row[0]),'weighted_loss':row[1],'violation':row[2],'feasible':row[2]==0,'scores':list(row[3]),'residuals':list(row[4])}
def reference_rows(rows):
    # Preserve the best 32, latest 32 and up to 64 evenly spaced observations.
    ids={r[0]:r for r in heapq.nsmallest(32,rows,key=rank)+rows[-32:]}
    for i in range(min(64,len(rows))):
        j=i*(len(rows)-1)//max(1,min(64,len(rows))-1); ids[rows[j][0]]=rows[j]
    return sorted(ids.values(),key=lambda r:r[0])
def lexicographic_coordinates(sizes, limit):
    """Yield at most limit coordinates; O(axis count) iterator state, no axis pools."""
    if not sizes or limit <= 0:
        return
    coord = [0] * len(sizes)
    for _ in range(limit):
        yield tuple(coord)
        for j in range(len(sizes)-1, -1, -1):
            coord[j] += 1
            if coord[j] < sizes[j]:
                break
            coord[j] = 0
        else:
            return

def candidates(r,sizes,total,pool,rows,seen,best):
    if total<=pool: return [p for p in lexicographic_coordinates(sizes,total) if p not in seen]
    config={k:v for k,v in r.items() if k!='observations'}
    rng=random.Random(int(digest({'config':config,'step':len(rows)}),16)); found={}
    def add(p):
        if len(found)<pool and p not in seen: found[p]=None
    center=tuple((n-1)//2 for n in sizes); add(center)
    if not rows: return list(found)
    # Global points consume at least a quarter of the proposal pool when available.
    for _ in range(pool):
        if len(found)>=max(1,pool//4):break
        add(tuple(rng.randrange(n) for n in sizes))
    base=best[0]; d=len(sizes); order=list(range(d)); rng.shuffle(order)
    # Cycle through radii; test both signs on each axis before joint perturbations.
    radii=(0.25,0.0625,0.015625,0.00390625,0.0); offset=len(rows)%len(radii)
    for radius in radii[offset:]+radii[:offset]:
        for j in order:
            step=max(1,round((sizes[j]-1)*radius))
            for sign in (-1,1):
                p=list(base);p[j]=min(sizes[j]-1,max(0,p[j]+sign*step));add(tuple(p))
        if len(found)>=pool:break
    for k in range(pool*2):
        if len(found)>=pool:break
        p=list(base); radius=(0.25,0.0625,0.015625,0.00390625)[k%4]
        for j in rng.sample(order,rng.randint(1,d)):
            step=max(1,round((sizes[j]-1)*radius));p[j]=min(sizes[j]-1,max(0,p[j]+rng.randint(-step,step)))
        add(tuple(p))
    # Guaranteed progress without materializing the grid; at most observed_count+1 iterations.
    if not found:
        for p in lexicographic_coordinates(sizes,len(seen)+1):
            if p not in seen:add(p);break
    return list(found)

def propose(r):
    sizes,total,budget,pool,rows,seen=validate(r); n=len(rows); axes=r['axes']; best=min(rows,key=rank) if rows else None
    feasible=sum(x[2]==0 for x in rows); last_improvement=None; incumbent=None
    for j,row in enumerate(rows):
        # A tie in score does not count as an improvement.
        quality=rank(row)[:3]
        if incumbent is None or quality<incumbent: incumbent=quality;last_improvement=j+1
    out={'format':'supermath-scaled-search-result/v1','engine_version':VERSION,'validation_status':'PASS','request_sha256':digest(r),'grid_points':total,'observed_count':n,'remaining_budget':budget-n,'feasible_observed_count':feasible,'best_observed':public(best,axes),'last_improvement_trial':last_improvement,'trials_since_improvement':None if last_improvement is None else n-last_improvement,'candidate':None,'pool_evaluated':0,'reference_count':0,'distance_component_evaluations':0,'claim_boundary':'Bounded proposal only; weighted preference and heuristic predictions, not global optimum, convergence certificate or execution authority.'}
    if n>=budget or n==total:
        out.update(status='COMPLETE',selection='GRID_EXHAUSTED' if n==total else 'BUDGET_EXHAUSTED')
    elif not rows:
        idx=tuple((s-1)//2 for s in sizes);out.update(status='PROPOSED',selection='CENTER',candidate={'indices':list(idx),'values':coordinate_values(axes,idx),'predicted_loss':None,'predicted_violation':None,'distance2':None})
    else:
        ref=reference_rows(rows); ps=candidates(r,sizes,total,pool,rows,seen,best); require(bool(ps),'candidate generation invariant')
        denom=[1/(s-1) for s in sizes]; d=len(sizes)
        span=max(x[1] for x in rows)-min(x[1] for x in rows); vspan=max(x[2] for x in rows)
        explore=r['strategy']=='explore' or (r['strategy']=='balanced' and (n<2 or n%5==0))
        # Inverse-distance interpolation over at most four of a bounded reference subset.
        def assess(p):
            near=heapq.nsmallest(4,((math.fsum(((a-b)*z)**2 for a,b,z in zip(p,q[0],denom))/d,q[0],q[1],q[2]) for q in ref))
            weights=[1/max(x[0],1e-24) for x in near]; norm=math.fsum(weights)
            loss=math.fsum(w*x[2] for w,x in zip(weights,near))/norm; viol=math.fsum(w*x[3] for w,x in zip(weights,near))/norm; dist=near[0][0]
            # Feasibility precedes loss; predicted violation is heuristic and never admission proof.
            merit=(-dist,) if explore else (viol>0,viol/max(vspan,1e-12),(loss-best[1])/max(span,1e-12)-0.1*math.sqrt(dist),-dist)
            return (merit,p,loss,viol,dist)
        _,idx,loss,viol,dist=min(assess(p) for p in ps)
        out.update(status='PROPOSED',selection='EXPLORE' if explore else 'REFINE',pool_evaluated=len(ps),reference_count=len(ref),distance_component_evaluations=len(ps)*len(ref)*d,candidate={'indices':list(idx),'values':coordinate_values(axes,idx),'predicted_loss':loss,'predicted_violation':viol,'distance2':dist})
    out['audit_sha256']=digest(out);return out

def self_test():
    checks=[]
    def check(i,ok):checks.append({'id':i,'status':'PASS' if ok else 'FAIL'})
    def req(dim=1,points=21,budget=20):
        return {'format':'supermath-scaled-search-request/v1','axes':[{'name':f'x{i}','kind':'integer','lower':0,'upper':points-1,'points':points} for i in range(dim)],'objectives':[{'name':'loss','direction':'minimize','scale':1,'weight':1}],'constraints':[],'budget':budget,'pool_size':64,'strategy':'balanced','observations':[]}
    r=req(); replay=True; first=None
    for _ in range(r['budget']):
        a=propose(r);replay &= a==propose(r);i=a['candidate']['indices'];s=(i[0]-15)**2
        if first is None:first=s
        r['observations'].append({'indices':i,'scores':[s],'residuals':[]})
    a=propose(r);check('minimize_improvement',a['best_observed']['weighted_loss']<first and a['best_observed']['weighted_loss']==0);check('exact_replay',replay);check('budget',a['status']=='COMPLETE' and a['candidate'] is None);check('unique',len({tuple(x['indices']) for x in r['observations']})==20)
    r=req(2,9,3);r['objectives']+=[{'name':'benefit','direction':'maximize','scale':2,'weight':1}];r['constraints']=[{'name':'limit','scale':1}];r['observations']=[{'indices':[0,0],'scores':[0,100],'residuals':[1]},{'indices':[1,1],'scores':[2,4],'residuals':[-1]},{'indices':[2,2],'scores':[0,0],'residuals':[0]}]
    a=propose(r);check('feasible_precedes_infeasible',a['best_observed']['feasible'] and a['best_observed']['indices']==[1,1]);check('mixed_direction_weighted_loss',a['best_observed']['weighted_loss']==0);check('feasible_count',a['feasible_observed_count']==2);check('measured_improvement',a['last_improvement_trial']==2)
    r=req(64,MAX_POINTS_PER_AXIS,4096);r['pool_size']=512
    for i in range(4095):r['observations'].append({'indices':[i]*64,'scores':[float(i)],'residuals':[]})
    a=propose(r);check('64d_4095_history',a['grid_points']==MAX_POINTS_PER_AXIS**64 and a['status']=='PROPOSED' and a['observed_count']==4095);check('bounded_pool',a['pool_evaluated']<=512 and a['reference_count']<=128 and a['distance_component_evaluations']<=512*128*64);check('no_duplicate_large',a['candidate']['indices'] not in [x['indices'] for x in r['observations']]);r['observations'].append({'indices':a['candidate']['indices'],'scores':[1],'residuals':[]});check('4096_budget',propose(r)['status']=='COMPLETE')
    r=req(1,3,3);r['axes']=[{'name':'x','kind':'real','lower':-1.0,'upper':1.0,'points':3}];check('real_center',propose(r)['candidate']['values']=={'x':0.0});r['observations']=[{'indices':[0],'scores':[1],'residuals':[]},{'indices':[1],'scores':[0],'residuals':[]}];check('last_unobserved',propose(r)['candidate']['indices']==[2]);r['observations'].append({'indices':[2],'scores':[1],'residuals':[]});check('grid_exhaustion',propose(r)['selection']=='GRID_EXHAUSTED')
    r=req(1,3,1);r['constraints']=[{'name':'limit','scale':1e12}];r['observations']=[{'indices':[0],'scores':[0],'residuals':[math.ulp(0.0)]}];check('positive_subnormal_infeasible',not propose(r)['best_observed']['feasible'])
    for strategy in ('explore','refine','balanced'):
        r=req();r['strategy']=strategy;r['observations']=[{'indices':[10],'scores':[1],'residuals':[]}];check('strategy_'+strategy,propose(r)['selection']==('REFINE' if strategy=='refine' else 'EXPLORE'))
    for i,patch in enumerate([{'extra':0},{'budget':True},{'budget':4097},{'pool_size':513},{'strategy':'bad'},{'axes':[]},{'axes':[{'name':'x','kind':'integer','lower':0,'upper':3,'points':3}]},{'axes':[{'name':'x','kind':'real','lower':1e12-0.0001220703125,'upper':1e12,'points':10}]},{'objectives':[]},{'objectives':[{'name':'x','direction':'minimize','scale':0,'weight':1}]},{'observations':[{'indices':[True],'scores':[0],'residuals':[]}]},{'observations':[{'indices':[21],'scores':[0],'residuals':[]}]},{'observations':[{'indices':[0],'scores':[float('nan')],'residuals':[]}]},{'observations':[{'indices':[0],'scores':[1],'residuals':[]}]*2},{'observations':[{'indices':[0],'scores':[],'residuals':[]}]}]):
        r=req();r.update(patch)
        try:propose(r);ok=False
        except ValueError:ok=True
        check('reject_'+str(i),ok)
    try:json.loads('{"x":1,"x":2}',object_pairs_hook=pairs);ok=False
    except ValueError:ok=True
    check('reject_duplicate_key',ok)
    return {'engine_version':VERSION,'self_test_status':'PASS' if all(x['status']=='PASS' for x in checks) else 'FAIL','check_count':len(checks),'checks':checks}

def main(argv=None):
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True);g.add_argument('--request');g.add_argument('--self-test',action='store_true');a=p.parse_args(argv)
    try:out=self_test() if a.self_test else propose(read_request(Path(a.request)))
    except (ValueError,OSError,RecursionError,UnicodeError) as e:out={'validation_status':'FAIL','failure_code':'ERR_SCALED_SEARCH_INPUT','reason':str(e)}
    print(json.dumps(out,sort_keys=True,indent=2,allow_nan=False));return 0 if out.get('self_test_status',out.get('validation_status'))=='PASS' else 2
if __name__=='__main__':raise SystemExit(main())
