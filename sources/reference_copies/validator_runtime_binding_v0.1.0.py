from .models import GateResult, RuntimeBindingResult
from .gates import REQUIRED_GATES, BLOCKING_STATUSES

def evaluate_runtime_binding(ir_bundle: dict, runtime_surface: dict) -> RuntimeBindingResult:
    gates = []
    blockers = []

    gates.append(GateResult("RB-CM-001", "PASS" if ir_bundle.get("source_hash") else "BLOCKED_MISSING_SOURCE"))
    gates.append(GateResult("RB-CM-002", "PASS" if ir_bundle.get("language_validated") else "FAIL"))
    gates.append(GateResult("RB-CM-003", "PASS" if ir_bundle.get("records") else "BLOCKED_MISSING_IR"))
    gates.append(GateResult("RB-CM-004", "PASS" if ir_bundle.get("canonical_ir_hash") else "BLOCKED_HASH_UNVERIFIED"))
    gates.append(GateResult("RB-CM-005", "PASS" if runtime_surface.get("runtime_surface_id") else "BLOCKED_RUNTIME_SURFACE"))
    gates.append(GateResult("RB-CM-006", "PASS" if runtime_surface.get("authority_scope") else "BLOCKED_AUTHORITY_SCOPE"))
    gates.append(GateResult("RB-CM-007", "PASS" if runtime_surface.get("external_callbacks_resolved") else "BLOCKED_EXTERNAL_CALLBACK"))
    gates.append(GateResult("RB-CM-008", "PASS"))
    gates.append(GateResult("RB-CM-009", "PASS"))
    gates.append(GateResult("RB-CM-010", "PASS" if ir_bundle.get("validation_preserved") else "BLOCKED_VALIDATION_PRESERVATION"))
    gates.append(GateResult("RB-CM-011", "PASS" if runtime_surface.get("conformance_tested") else "BLOCKED_CONFORMANCE_TEST"))
    gates.append(GateResult("RB-CM-012", "PASS" if not runtime_surface.get("self_certified") else "BLOCKED_SELF_CERTIFICATION"))
    gates.append(GateResult("RB-CM-013", "PASS" if not runtime_surface.get("activation_claim_allowed") else "REJECTED"))

    blockers = [g.status for g in gates if g.status in BLOCKING_STATUSES]
    status = "BINDING_STAGED_WITH_BLOCKERS" if blockers else "BINDING_ACCEPTED_RESTRICTED"
    return RuntimeBindingResult(status, gates, blockers, activation_claim_allowed=False)
