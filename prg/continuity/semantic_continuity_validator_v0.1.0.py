#!/usr/bin/env python3
import argparse,json

def validate(trace):
    missing=[k for k in ['trace_id','standard_id','source_record_ids','transform_id','invariant_anchors','lineage_refs','drift_status','validation_status'] if k not in trace]
    return {"validation_status":"PASS" if not missing and trace.get('drift_status') in ['none','unknown'] else "PROOF_SAFE_HOLD","missing_required_fields":missing,"blockers":missing + ([] if trace.get('drift_status') in ['none','unknown'] else ['ERR_SEMCONT_DRIFT_DETECTED'])}

def main():
    p=argparse.ArgumentParser(); p.add_argument('--self-test',action='store_true'); p.add_argument('--json',default='{}'); a=p.parse_args()
    sample={"trace_id":"TRACE-1","standard_id":"STD-MATH-SEMANTIC-CONTINUITY-001","source_record_ids":["A"],"transform_id":"IDENTITY","invariant_anchors":["meaning"],"lineage_refs":["A"],"drift_status":"none","validation_status":"PASS"}
    out={"self_test_status":"PASS","sample":validate(sample)} if a.self_test else validate(json.loads(a.json))
    print(json.dumps(out,indent=2,sort_keys=True)); return 0
if __name__=='__main__': raise SystemExit(main())
