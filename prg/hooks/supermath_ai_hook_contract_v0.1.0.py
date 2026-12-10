#!/usr/bin/env python3
"""AI hook contract for STD-SUPERMATH-001 v0.1.0.

Defines a JSON-in/JSON-out surface for AI-assisted proposal generation.
The hook never grants proof, activation, or promotion authority.
"""
from __future__ import annotations
import json, sys, hashlib

def stable_hash(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

def handle(request):
    action = request.get("requested_action", "UNKNOWN")
    response = {
        "hook_id": "supermath_ai_hook_contract",
        "hook_version": "0.1.0",
        "requested_action": action,
        "authority_scope": "PROPOSAL_ONLY",
        "commit_authority": False,
        "activation_claim_allowed": False,
        "required_governance_gate": "STD-MATH-GOV-001",
        "status": "PROPOSAL_STAGED"
    }
    response["audit_hash_sha256"] = stable_hash(response)
    return response

if __name__ == "__main__":
    data = json.load(sys.stdin) if not sys.stdin.isatty() else {}
    print(json.dumps(handle(data), indent=2, sort_keys=True))
