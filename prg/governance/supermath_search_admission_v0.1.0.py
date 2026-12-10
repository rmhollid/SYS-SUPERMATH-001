"""Bound embedded numerical requests, without evaluating objectives or proposing coordinates."""
import importlib.util, json
from pathlib import Path
from types import MappingProxyType
SEARCH_ACTIONS=MappingProxyType({'PROPOSE_ADAPTIVE_SEARCH':'adaptive_search','PROPOSE_SCALED_SEARCH':'scaled_search'})
LIMITS=MappingProxyType({'adaptive_search':262144,'scaled_search':8388608})
def bounded_request(operation,request):
    if operation not in LIMITS:raise ValueError('unsupported search operation')
    if type(request) is not dict or not request:raise ValueError('search request must be a nonempty object')
    data=json.dumps(request,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode('utf-8','strict')
    if len(data)>LIMITS[operation]:raise ValueError('embedded search request byte budget exceeded')
    return request
def validate_envelope(action,envelope,root):
    operation=SEARCH_ACTIONS[action]
    if type(envelope) is not dict or set(envelope)!={'request'}:raise ValueError('search proposal envelope requires only request')
    request=bounded_request(operation,envelope['request'])
    p=Path(root)/'prg/routing/supermath_program_router_v0.1.0.py'
    s=importlib.util.spec_from_file_location('search_admission_router',p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
    key,_,_,limit=m.OPERATIONS[operation];engine=m.Router(root).engine(key)
    if limit!=LIMITS[operation] or engine.MAX_BYTES!=limit:raise ValueError('search byte budget binding mismatch')
    engine.validate(request)
