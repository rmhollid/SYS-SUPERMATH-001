"""Fixed local mathematical dispatch; no transport or authority admission."""
import importlib.util, sys
from pathlib import Path
from types import MappingProxyType
sys.dont_write_bytecode=True
VERSION='0.1.0'
ENGINES=MappingProxyType({
 'construction':'prg/engines/cpog_construction/supermath_construction_engine_v0.2.2.py',
 'compiler':'prg/engines/tokenizer_math/tokenizer_math_compiler_v0.1.3.py',
 'evaluator':'prg/engines/tokenizer_eval/tokenizer_corpus_evaluator_v0.1.3.py',
 'adaptive':'prg/engines/supermath_adaptive_search_v0.1.0.py',
 'scaled':'prg/engines/supermath_scaled_search_v0.1.1.py',
})
# operation: engine key, fixed callable, root argument, file byte budget
OPERATIONS=MappingProxyType({
 'construct':('construction','construct_candidates',False,None),
 'validate_problem':('construction','validate_problem',False,None),
 'compile_tokenizer':('compiler','compile_blueprints',True,None),
 'validate_tokenizer':('compiler','validate_request',True,None),
 'evaluate_tokenizer':('evaluator','evaluate',True,None),
 'validate_evaluation':('evaluator','validate_request',True,None),
 'adaptive_search':('adaptive','propose',False,262144),
 'scaled_search':('scaled','propose',False,8*1024*1024),
})
def load(path,name):
    if not path.is_file(): raise FileNotFoundError(str(path))
    spec=importlib.util.spec_from_file_location(name,path); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
class Router:
    def __init__(self,root):
        self.root=Path(root).resolve(); self._modules={}
    def engine(self,key):
        if key not in ENGINES: raise ValueError('unsupported engine')
        if key not in self._modules: self._modules[key]=load(self.root/ENGINES[key],'supermath_router_'+key)
        return self._modules[key]
    def _operation(self,operation):
        if not isinstance(operation,str) or operation not in OPERATIONS: raise ValueError('unsupported mathematical operation')
        return OPERATIONS[operation]
    def dispatch(self,operation,payload):
        key,fn,with_root,_=self._operation(operation)
        method=getattr(self.engine(key),fn)
        return method(payload,self.root) if with_root else method(payload)
    def dispatch_file(self,operation,path):
        key,_,_,limit=self._operation(operation)
        if limit is not None and self.engine(key).MAX_BYTES!=limit: raise ValueError('engine byte budget binding mismatch')
        decoder=load(self.root/'prg/validation/supermath_strict_json_v0.1.0.py','supermath_router_decoder')
        return self.dispatch(operation,decoder.read(Path(path),limit))
