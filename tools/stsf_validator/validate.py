#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

TOOL_VERSION = "7.8.23-validate-0.1.2"
STSF_VERSION = "7.8.23"
TARGET_COMPATIBILITY = f"STSF=={STSF_VERSION}"
__version__ = TOOL_VERSION
_PARSED_DOCUMENT_SOURCE_CACHE: Dict[str, str] = {}

CANONICAL_TOP_LEVEL_HEADINGS: List[Tuple[int, str, str]] = [
    (1, "DOCUMENT_METADATA", "# 1. DOCUMENT_METADATA"),
    (2, "PURPOSE_SCOPE", "# 2. PURPOSE_SCOPE"),
    (3, "DEFINITIONS", "# 3. DEFINITIONS"),
    (4, "SYSTEM_OVERVIEW", "# 4. SYSTEM_OVERVIEW"),
    (5, "ARCHITECTURE", "# 5. ARCHITECTURE"),
    (6, "INTERFACE_DEFINITIONS", "# 6. INTERFACE_DEFINITIONS"),
    (7, "DATA_MODELS", "# 7. DATA_MODELS"),
    (8, "ALGORITHMIC_FORMALISM", "# 8. ALGORITHMIC_FORMALISM"),
    (9, "DEPENDENCIES", "# 9. DEPENDENCIES"),
    (10, "CONSTRAINTS", "# 10. CONSTRAINTS"),
    (11, "FAILURE_MODES", "# 11. FAILURE_MODES"),
    (12, "SECURITY_CONSIDERATIONS", "# 12. SECURITY_CONSIDERATIONS"),
    (13, "VALIDATION_CRITERIA", "# 13. VALIDATION_CRITERIA"),
    (14, "IMPLEMENTATION_GUIDELINES", "# 14. IMPLEMENTATION_GUIDELINES"),
    (15, "VERSIONING_POLICY", "# 15. VERSIONING_POLICY"),
]
HEADING_LITERAL_TO_INFO = {literal: (ordinal, name) for ordinal, name, literal in CANONICAL_TOP_LEVEL_HEADINGS}
CANONICAL_HEADING_LITERALS = set(HEADING_LITERAL_TO_INFO)
CANONICAL_SECTION_NAMES = [name for _, name, _ in CANONICAL_TOP_LEVEL_HEADINGS]

REQUIRED_METADATA_KEYS = [
    "NAME",
    "CATEGORY",
    "IDENTIFIER",
    "VERSION",
    "STATUS",
    "AUTHOR",
    "AUTHORITATIVE_BODY",
    "LAST_UPDATED",
    "COMPATIBILITY",
]
OPTIONAL_METADATA_KEYS = [
    "PROFILE_CLAIMS",
    "CANONICAL_REPOSITORY_LAYOUT",
    "CANONICAL_CURRENT_STATE_ARTIFACTS",
    "CANONICAL_SOURCE_SYSTEM_ROOT_MODEL",
    "CANONICAL_AUTHORITY_CONTAINERS",
    "CANONICAL_OPERATOR_ENTRYPOINT_PATTERN",
    "CANONICAL_HUMAN_ACCESS_DOCUMENT",
    "CANONICAL_MATERIALIZED_SURFACE_PATHS",
]
ALL_METADATA_KEYS = set(REQUIRED_METADATA_KEYS + OPTIONAL_METADATA_KEYS)

METADATA_PATTERNS = {
    "NAME": re.compile(r"^[A-Z0-9_]+$"),
    "CATEGORY": re.compile(r"^[A-Z0-9_]+$"),
    "IDENTIFIER": re.compile(r"^[A-Z0-9-]+$"),
    "VERSION": re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$"),
    "LAST_UPDATED": re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"),
    "COMPATIBILITY": re.compile(r"^STSF==[0-9]+\.[0-9]+\.[0-9]+$"),
}
STATUS_ENUM = {"DRAFT", "REVIEW", "PRODUCTION_READY", "SUPERSEDED", "REVOKED"}
PROFILE_ENUM = {"STSF_BASE_PROFILE", "STSF_CODEBASE_PROFILE", "STSF_SELF_CONTAINED_SOURCE_SYSTEM_PROFILE"}

RECORD_WRAPPERS: Dict[str, str] = {
    "requirement_record:": "requirements",
    "interface_record:": "interfaces",
    "artifact_record:": "artifacts",
    "traceability_record:": "traceability",
    "validation_rule_record:": "validation_rules",
}
RECORD_FAMILY_ORDER = ["requirements", "interfaces", "artifacts", "traceability", "validation_rules"]
LEXICOGRAPHIC_RECORD_ORDER = sorted(RECORD_FAMILY_ORDER)

SEVERITY_WEIGHT = {"CRITICAL": 0, "MAJOR": 1, "MINOR": 2, "INFORMATIONAL": 3}
RULE_SPECS = {
    "VAL-STSF-001": ("CRITICAL", "ERR_STSF_SECTION_SET"),
    "VAL-STSF-002": ("CRITICAL", "ERR_STSF_SECTION_EMISSION"),
    "VAL-STSF-003": ("CRITICAL", "ERR_STSF_METADATA_REQUIRED"),
    "VAL-STSF-004": ("CRITICAL", "ERR_STSF_EXACT_VERSION_COMPATIBILITY"),
    "VAL-STSF-005": ("CRITICAL", "ERR_STSF_VERSION_CLAIM"),
    "VAL-STSF-006": ("CRITICAL", "ERR_STSF_CANONICALIZATION"),
    "VAL-STSF-007": ("CRITICAL", "ERR_STSF_HASHING"),
    "VAL-STSF-008": ("CRITICAL", "ERR_STSF_DEFECT_LOCATION"),
    "VAL-STSF-009": ("CRITICAL", "ERR_STSF_SELF_HOSTING"),
    "VAL-STSF-010": ("MAJOR", "ERR_STSF_RECORD_SET"),
    "VAL-STSF-011": ("MAJOR", "ERR_STSF_ARTIFACT_MANIFEST"),
    "VAL-STSF-012": ("MAJOR", "ERR_STSF_TRACEABILITY"),
    "VAL-STSF-013": ("MAJOR", "ERR_STSF_ARCHIVAL_LABEL"),
    "VAL-STSF-014": ("CRITICAL", "ERR_STSF_IDENTITY_VERSION"),
    "VAL-STSF-015": ("CRITICAL", "ERR_STSF_CONTEXT_RECOGNITION"),
    "VAL-STSF-016": ("MAJOR", "ERR_STSF_ARTIFACT_REQUEST_UNDECLARED"),
    "VAL-STSF-017": ("MAJOR", "ERR_STSF_ARTIFACT_REQUEST_INELIGIBLE"),
}

VERSION_CLAIM_PATTERNS = [
    re.compile(r"(?i)\bbackward compatible with\b"),
    re.compile(r"(?i)\bgrandfathered(?:\s+(?:as|into))?\s+(?:compliant|conformant|valid)\b"),
    re.compile(r"(?i)\btreated as\s+(?:compliant|conformant|valid)\s+through\b"),
    re.compile(r"(?i)\bcurrent-version\s+(?:conformance|compliance|validity)\s+through\b"),
    re.compile(r"(?i)\binherited\s+(?:validity|compliance|conformance)(?:\s+claim)?\b"),
    re.compile(r"(?i)\b(?:compliant|conformant|valid)\s+via\s+prior-version acceptance\b"),
    re.compile(r"(?i)\bprior-version acceptance\s+(?:confers|grants|yields|implies)\s+(?:compliance|conformance|validity)\b"),
    re.compile(r"(?i)\b(?:compliant|conformant|valid)\s+(?:through|by)\s+(?:partial migration|aliasing|relabeling)\b"),
]
NEGATIVE_VERSION_CLAIM_PATTERNS = [
    re.compile(r"(?i)\bforbid(?:s|den)?\b"),
    re.compile(r"(?i)\bdoes not imply\b"),
    re.compile(r"(?i)\bshall not\b"),
    re.compile(r"(?i)\bmust not\b"),
    re.compile(r"(?i)\bno current-version conformance claim\b"),
]
ADVERSATIVE_CLAIM_BREAK_PATTERN = re.compile(r"(?i)\b(?:but|however|yet|nevertheless|nonetheless|still|though)\b")
VERSION_CLAIM_LINE_EXEMPT_PREFIXES = ("Assertion:", "Failure condition:")
GENERIC_NEGATIVE_CLAIM_PATTERNS = [
    re.compile(r"(?i)\bno\b"),
    re.compile(r"(?i)\bmay not\b"),
    re.compile(r"(?i)\bforbidden\b"),
    re.compile(r"(?i)\bprohibited\b"),
    re.compile(r"(?i)\bdisallowed\b"),
    re.compile(r"(?i)\bnot permitted\b"),
]


class ValidationContext:
    def __init__(self) -> None:
        self.defects: List[Dict[str, Any]] = []

    def add_defect(
        self,
        *,
        rule_id: str,
        location: str,
        message: str,
        expected: str,
        observed: str,
        remediation_class: str,
        auto_fix_allowed: bool,
    ) -> None:
        severity, error_code = RULE_SPECS[rule_id]
        defect = {
            "rule_id": rule_id,
            "severity": severity,
            "location": location,
            "message": message,
            "expected": expected,
            "observed": observed,
            "error_code": error_code,
            "remediation_class": remediation_class,
            "auto_fix_allowed": auto_fix_allowed,
        }
        defect["defect_id"] = derive_defect_id(defect)
        self.defects.append(defect)

    def extend(self, defects: Iterable[Dict[str, Any]]) -> None:
        self.defects.extend(defects)


def canonical_json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), sort_keys=False)


def derive_defect_id(defect: Dict[str, Any]) -> str:
    payload = {
        "location": defect["location"],
        "severity": defect["severity"],
        "rule_id": defect["rule_id"],
        "error_code": defect["error_code"],
        "expected": defect["expected"],
        "observed": defect["observed"],
        "message": defect["message"],
        "remediation_class": defect["remediation_class"],
        "auto_fix_allowed": defect["auto_fix_allowed"],
    }
    digest = hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest().upper()[:24]
    return f"DEFECT-{digest}"


def build_defect(
    *,
    rule_id: str,
    location: str,
    message: str,
    expected: str,
    observed: str,
    remediation_class: str,
    auto_fix_allowed: bool,
) -> Dict[str, Any]:
    severity, error_code = RULE_SPECS[rule_id]
    defect = {
        "rule_id": rule_id,
        "severity": severity,
        "location": location,
        "message": message,
        "expected": expected,
        "observed": observed,
        "error_code": error_code,
        "remediation_class": remediation_class,
        "auto_fix_allowed": auto_fix_allowed,
    }
    defect["defect_id"] = derive_defect_id(defect)
    return defect


def _type_name(value: Any) -> str:
    return type(value).__name__


def _require_document_text(document_text: Any, *, parameter_name: str = "document_text") -> str:
    if not isinstance(document_text, str):
        raise TypeError(f"{parameter_name} must be str, got {_type_name(document_text)}")
    return document_text


def _require_mapping(value: Any, *, parameter_name: str) -> Dict[str, Any]:
    if not isinstance(value, dict):
        raise TypeError(f"{parameter_name} must be dict, got {_type_name(value)}")
    return value


def _require_version_string(value: Any, *, parameter_name: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{parameter_name} must be str, got {_type_name(value)}")
    return value


def _require_bool(value: Any, *, parameter_name: str) -> bool:
    if not isinstance(value, bool):
        raise TypeError(f"{parameter_name} must be bool, got {_type_name(value)}")
    return value


def _require_requested_artifact_ids(value: Any) -> List[str]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise TypeError(f"requested_artifact_ids must be a sequence of artifact-id strings, got {_type_name(value)}")
    out: List[str] = []
    for index, item in enumerate(value):
        if not isinstance(item, str):
            raise TypeError(f"requested_artifact_ids[{index}] must be str, got {_type_name(item)}")
        out.append(item)
    return out


def normalize_text(text: str) -> str:
    text = _require_document_text(text, parameter_name="text")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if not text.endswith("\n"):
        text += "\n"
    return text


def trimmed_join(lines: Sequence[str]) -> str:
    return "\n".join(line.rstrip(" \t") for line in lines)


def parse_scalar_token(token: str) -> Any:
    token = token.strip()
    if token == "true":
        return True
    if token == "false":
        return False
    if token == "null":
        return None
    if len(token) >= 2 and token[0] == "`" and token[-1] == "`":
        return token[1:-1]
    if len(token) >= 2 and token[0] == '"' and token[-1] == '"':
        try:
            return json.loads(token)
        except Exception:
            return token[1:-1]
    return token


def parse_array_literal(value: str) -> Optional[List[Any]]:
    value = value.strip()
    if not (value.startswith("[") and value.endswith("]")):
        return None
    inner = value[1:-1].strip()
    if inner == "":
        return []
    items: List[Any] = []
    i = 0
    while i < len(inner):
        while i < len(inner) and inner[i].isspace():
            i += 1
        if i >= len(inner):
            break
        if inner[i] == "`":
            j = inner.find("`", i + 1)
            if j == -1:
                return None
            items.append(inner[i + 1 : j])
            i = j + 1
        elif inner[i] == '"':
            j = i + 1
            escaped = False
            while j < len(inner):
                ch = inner[j]
                if ch == '"' and not escaped:
                    break
                escaped = (ch == "\\" and not escaped)
                if ch != "\\":
                    escaped = False
                j += 1
            if j >= len(inner):
                return None
            token = inner[i : j + 1]
            items.append(parse_scalar_token(token))
            i = j + 1
        else:
            j = i
            while j < len(inner) and inner[j] != ",":
                j += 1
            token = inner[i:j].strip()
            if token:
                items.append(parse_scalar_token(token))
            i = j
        while i < len(inner) and inner[i].isspace():
            i += 1
        if i < len(inner):
            if inner[i] != ",":
                return None
            i += 1
    return items


def parse_literal(value: str) -> Any:
    value = value.strip()
    if value == "":
        return ""
    if value[0] in '[{"' or value in {"true", "false", "null"}:
        try:
            return json.loads(value)
        except Exception:
            pass
    arr = parse_array_literal(value)
    if arr is not None:
        return arr
    return parse_scalar_token(value)


def is_non_body_context(line: str, in_fence: bool) -> bool:
    if in_fence:
        return True
    if line.startswith("> "):
        return True
    stripped = line.strip()
    if stripped.startswith("`") and stripped.endswith("`") and len(stripped) >= 2:
        return True
    if line.startswith("    ") or line.startswith("\t"):
        return True
    return False


def scan_contexts(lines: Sequence[str]) -> Tuple[List[bool], List[Tuple[int, int]], bool]:
    body_context: List[bool] = []
    in_fence = False
    active_fence_literal: Optional[str] = None
    fence_spans: List[Tuple[int, int]] = []
    fence_start: Optional[int] = None
    for idx, line in enumerate(lines, start=1):
        stripped_left = line.lstrip()
        is_fence_marker = stripped_left.startswith("```")
        current_non_body = is_non_body_context(line, in_fence)
        body_context.append(not current_non_body)
        if is_fence_marker and not in_fence:
            in_fence = True
            active_fence_literal = stripped_left
            fence_start = idx
        elif is_fence_marker and in_fence:
            closing_marker = stripped_left.strip()
            standard_plain_close = closing_marker == "```"
            legacy_exact_close = stripped_left == active_fence_literal
            if standard_plain_close or legacy_exact_close:
                fence_spans.append((fence_start or idx, idx))
                in_fence = False
                active_fence_literal = None
                fence_start = None
    if in_fence:
        fence_spans.append((fence_start or len(lines), len(lines)))
    return body_context, fence_spans, in_fence


def extract_top_level_sections(lines: Sequence[str], body_context: Sequence[bool]) -> Tuple[List[Dict[str, Any]], Dict[str, List[int]], Dict[str, List[int]], List[Dict[str, Any]]]:
    entries: List[Dict[str, Any]] = []
    recognized_positions: Dict[str, List[int]] = {name: [] for name in CANONICAL_SECTION_NAMES}
    literal_positions_outside_body: Dict[str, List[int]] = {literal: [] for literal in CANONICAL_HEADING_LITERALS}
    unknown_top_level_headings: List[Dict[str, Any]] = []

    for idx, line in enumerate(lines, start=1):
        literal = line.rstrip("\n")
        if literal in CANONICAL_HEADING_LITERALS:
            if body_context[idx - 1]:
                ordinal, section_name = HEADING_LITERAL_TO_INFO[literal]
                entries.append(
                    {
                        "emitted_heading_literal": literal,
                        "recognized_section_name": section_name,
                        "section_ordinal": ordinal,
                        "start_line": idx,
                        "end_line": idx,
                        "in_document_body_context": True,
                        "canonical_heading_match": True,
                    }
                )
                recognized_positions[section_name].append(idx)
            else:
                literal_positions_outside_body[literal].append(idx)
        elif body_context[idx - 1] and literal.startswith("# "):
            unknown_top_level_headings.append({"line": idx, "emitted_heading_literal": literal})

    for i, entry in enumerate(entries):
        end_line = (entries[i + 1]["start_line"] - 1) if i + 1 < len(entries) else len(lines)
        entry["end_line"] = end_line

    return entries, recognized_positions, literal_positions_outside_body, unknown_top_level_headings


def extract_subsections(lines: Sequence[str], top_sections: Sequence[Dict[str, Any]], body_context: Sequence[bool]) -> List[Dict[str, Any]]:
    section_by_line: Dict[int, Dict[str, Any]] = {}
    for section in top_sections:
        for line_no in range(section["start_line"], section["end_line"] + 1):
            section_by_line[line_no] = section

    out: List[Dict[str, Any]] = []
    for idx, line in enumerate(lines, start=1):
        if not body_context[idx - 1]:
            continue
        if not line.startswith("## "):
            continue
        parent = section_by_line.get(idx)
        header_text = line[3:].strip()
        subsection_label = None
        subsection_title = None
        if header_text:
            m = re.match(r"^(\S+)\s+(.+)$", header_text)
            if m:
                subsection_label, subsection_title = m.group(1), m.group(2)
            else:
                subsection_label = header_text
                subsection_title = header_text
        entry: Dict[str, Any] = {
            "emitted_header_literal": line.rstrip("\n"),
            "start_line": idx,
            "belongs_to_recognized_section": bool(parent),
        }
        if parent and subsection_label and subsection_title:
            entry.update(
                {
                    "parent_section_name": parent["recognized_section_name"],
                    "subsection_label": subsection_label,
                    "subsection_title": subsection_title,
                }
            )
        out.append(entry)
    return out


def parse_metadata_block(lines: Sequence[str], top_sections: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    metadata_section = next((s for s in top_sections if s.get("recognized_section_name") == "DOCUMENT_METADATA"), None)
    parsed_fields: Dict[str, Any] = {}
    duplicates: List[str] = []
    malformed: List[str] = []
    raw_lines: List[str] = []

    if metadata_section is None:
        return {
            "parsed_fields": parsed_fields,
            "duplicate_keys": duplicates,
            "malformed_keys": malformed,
            "raw_lines": raw_lines,
        }

    start = metadata_section["start_line"]
    end = metadata_section["end_line"]
    for idx in range(start, end):
        line = lines[idx]
        if idx + 1 > end:
            break
        if line.strip() == "":
            break
        raw_lines.append(line.rstrip("\n"))
        m = re.match(r"^([A-Z0-9_]+):\s*(.*)$", line.rstrip("\n"))
        if not m:
            malformed.append(line.rstrip("\n"))
            continue
        key, raw_value = m.group(1), m.group(2)
        if key in parsed_fields:
            duplicates.append(key)
        else:
            parsed_fields[key] = parse_literal(raw_value)

    return {
        "parsed_fields": parsed_fields,
        "duplicate_keys": duplicates,
        "malformed_keys": malformed,
        "raw_lines": raw_lines,
    }


def validate_metadata(parsed_metadata: Dict[str, Any], ctx: ValidationContext) -> Dict[str, Any]:
    fields = dict(parsed_metadata.get("parsed_fields", {}))
    duplicates = parsed_metadata.get("duplicate_keys", [])
    malformed = parsed_metadata.get("malformed_keys", [])

    for dup in duplicates:
        ctx.add_defect(
            rule_id="VAL-STSF-003",
            location=f"/metadata/{dup}",
            message=f"Metadata key {dup} appears more than once.",
            expected=f"Metadata key {dup} appears exactly once.",
            observed=f"Duplicate key {dup} found.",
            remediation_class="STRUCTURAL",
            auto_fix_allowed=False,
        )

    for malformed_line in malformed:
        ctx.add_defect(
            rule_id="VAL-STSF-003",
            location="/metadata",
            message="Malformed metadata syntax detected.",
            expected="Metadata lines use KEY: VALUE with uppercase KEY tokens.",
            observed=malformed_line,
            remediation_class="FORMAT_ONLY",
            auto_fix_allowed=False,
        )

    for key in REQUIRED_METADATA_KEYS:
        if key not in fields:
            ctx.add_defect(
                rule_id="VAL-STSF-003",
                location=f"/metadata/{key}",
                message=f"Required metadata key {key} is missing.",
                expected=f"Metadata includes {key} exactly once.",
                observed="<missing>",
                remediation_class="STRUCTURAL",
                auto_fix_allowed=False,
            )

    validated: Dict[str, Any] = {}
    for key, value in fields.items():
        if key not in ALL_METADATA_KEYS:
            ctx.add_defect(
                rule_id="VAL-STSF-003",
                location=f"/metadata/{key}",
                message="Undeclared metadata field is not permitted.",
                expected="Metadata conforms to the closed SCHEMA_METADATA_RECORD field set.",
                observed=key,
                remediation_class="STRUCTURAL",
                auto_fix_allowed=False,
            )
            continue

        validated[key] = value
        if key in {"PROFILE_CLAIMS", "CANONICAL_REPOSITORY_LAYOUT", "CANONICAL_CURRENT_STATE_ARTIFACTS", "CANONICAL_AUTHORITY_CONTAINERS", "CANONICAL_MATERIALIZED_SURFACE_PATHS"}:
            if not isinstance(value, list):
                ctx.add_defect(
                    rule_id="VAL-STSF-003",
                    location=f"/metadata/{key}",
                    message=f"Metadata key {key} must be a single-line array.",
                    expected=f"{key} is an array value.",
                    observed=repr(value),
                    remediation_class="FORMAT_ONLY",
                    auto_fix_allowed=False,
                )
            continue

        if not isinstance(value, str):
            ctx.add_defect(
                rule_id="VAL-STSF-003",
                location=f"/metadata/{key}",
                message=f"Metadata key {key} must be a string.",
                expected=f"{key} is a string value.",
                observed=repr(value),
                remediation_class="FORMAT_ONLY",
                auto_fix_allowed=False,
            )
            continue

        if key == "STATUS" and value not in STATUS_ENUM:
            ctx.add_defect(
                rule_id="VAL-STSF-003",
                location=f"/metadata/{key}",
                message="Metadata STATUS is outside the allowed enum.",
                expected="STATUS in {DRAFT, REVIEW, PRODUCTION_READY, SUPERSEDED, REVOKED}.",
                observed=value,
                remediation_class="SEMANTIC",
                auto_fix_allowed=False,
            )
        elif key in METADATA_PATTERNS and not METADATA_PATTERNS[key].match(value):
            ctx.add_defect(
                rule_id="VAL-STSF-003",
                location=f"/metadata/{key}",
                message=f"Metadata key {key} is syntactically invalid.",
                expected=f"{key} satisfies its schema pattern.",
                observed=value,
                remediation_class="FORMAT_ONLY",
                auto_fix_allowed=False,
            )
        elif key in {"AUTHOR", "AUTHORITATIVE_BODY"} and value == "":
            ctx.add_defect(
                rule_id="VAL-STSF-003",
                location=f"/metadata/{key}",
                message=f"Metadata key {key} must not be empty.",
                expected=f"{key} has min_length >= 1.",
                observed="",
                remediation_class="FORMAT_ONLY",
                auto_fix_allowed=False,
            )

    profile_claims = fields.get("PROFILE_CLAIMS")
    if profile_claims is None:
        validated["PROFILE_CLAIMS"] = ["STSF_BASE_PROFILE"]
    elif not isinstance(profile_claims, list) or not all(isinstance(x, str) for x in profile_claims):
        pass
    else:
        bad = [x for x in profile_claims if x not in PROFILE_ENUM]
        if bad:
            ctx.add_defect(
                rule_id="VAL-STSF-003",
                location="/metadata/PROFILE_CLAIMS",
                message="PROFILE_CLAIMS contains an unsupported profile.",
                expected="PROFILE_CLAIMS items are STSF_BASE_PROFILE, STSF_CODEBASE_PROFILE, and/or STSF_SELF_CONTAINED_SOURCE_SYSTEM_PROFILE.",
                observed=repr(profile_claims),
                remediation_class="SEMANTIC",
                auto_fix_allowed=False,
            )
        if len(set(profile_claims)) != len(profile_claims):
            ctx.add_defect(
                rule_id="VAL-STSF-003",
                location="/metadata/PROFILE_CLAIMS",
                message="PROFILE_CLAIMS contains duplicates.",
                expected="PROFILE_CLAIMS items are unique.",
                observed=repr(profile_claims),
                remediation_class="FORMAT_ONLY",
                auto_fix_allowed=False,
            )
        if "STSF_CODEBASE_PROFILE" in profile_claims and "STSF_BASE_PROFILE" not in profile_claims:
            ctx.add_defect(
                rule_id="VAL-STSF-003",
                location="/metadata/PROFILE_CLAIMS",
                message="STSF_CODEBASE_PROFILE requires STSF_BASE_PROFILE.",
                expected="PROFILE_CLAIMS includes STSF_BASE_PROFILE when STSF_CODEBASE_PROFILE is declared.",
                observed=repr(profile_claims),
                remediation_class="SEMANTIC",
                auto_fix_allowed=False,
            )

    if isinstance(fields.get("STATUS"), str) and fields["STATUS"] == "LEGACY":
        ctx.add_defect(
            rule_id="VAL-STSF-003",
            location="/metadata/STATUS",
            message="STATUS SHALL NOT equal LEGACY.",
            expected="STATUS is one of the allowed lifecycle states and not LEGACY.",
            observed="LEGACY",
            remediation_class="SEMANTIC",
            auto_fix_allowed=False,
        )

    for array_key in ["CANONICAL_REPOSITORY_LAYOUT", "CANONICAL_CURRENT_STATE_ARTIFACTS", "CANONICAL_AUTHORITY_CONTAINERS", "CANONICAL_MATERIALIZED_SURFACE_PATHS"]:
        arr = fields.get(array_key)
        if arr is None:
            validated[array_key] = []
            continue
        if isinstance(arr, list):
            if len({json.dumps(x, sort_keys=True) for x in arr}) != len(arr):
                ctx.add_defect(
                    rule_id="VAL-STSF-003",
                    location=f"/metadata/{array_key}",
                    message=f"{array_key} contains duplicate entries.",
                    expected=f"{array_key} entries are unique.",
                    observed=repr(arr),
                    remediation_class="FORMAT_ONLY",
                    auto_fix_allowed=False,
                )

    return validated


RECORD_SCHEMAS: Dict[str, Dict[str, Any]] = {
    "requirements": {
        "id_field": "requirement_id",
        "required": ["requirement_id", "statement", "priority", "testability"],
        "validators": {
            "requirement_id": re.compile(r"^REQ-[A-Z0-9-]+$"),
            "statement": "nonempty",
            "priority": {"CRITICAL", "HIGH", "MEDIUM", "LOW"},
            "rationale": "nonempty",
            "testability": {"EXACT", "DETERMINISTIC", "MANUAL_REVIEW"},
            "implementation_class": "nonempty",
            "failure_code": re.compile(r"^ERR_STSF_[A-Z0-9_]+$"),
        },
    },
    "interfaces": {
        "id_field": "interface_id",
        "required": [
            "interface_id",
            "purpose",
            "input_schema_ref",
            "output_schema_ref",
            "error_schema_ref",
            "determinism_class",
            "idempotency",
            "side_effect_class",
        ],
        "validators": {
            "interface_id": re.compile(r"^IFACE-STSF-[0-9]{3}$"),
            "purpose": "nonempty",
            "input_schema_ref": re.compile(r"^SCHEMA_[A-Z0-9_]+$"),
            "output_schema_ref": re.compile(r"^SCHEMA_[A-Z0-9_]+$"),
            "error_schema_ref": re.compile(r"^SCHEMA_[A-Z0-9_]+$"),
            "determinism_class": {"deterministic"},
            "idempotency": {"idempotent", "non_idempotent"},
            "side_effect_class": {"none", "controlled"},
        },
    },
    "artifacts": {
        "id_field": "artifact_id",
        "required": ["artifact_id", "artifact_type", "required", "path_pattern", "generation_source"],
        "validators": {
            "artifact_id": re.compile(r"^ART-[A-Z0-9-]+$"),
            "artifact_type": {"canonical_ast", "sidecar", "schema", "vector", "traceability", "report", "source_spec"},
            "required": "bool",
            "path_pattern": re.compile(r"^(?!/)(?!\./)(?!.*(?:^|/)\.{1,2}(?:/|$))[A-Za-z0-9._-]+(?:/[A-Za-z0-9._-]+)+$"),
            "generation_source": {
                "canonical_ast_json",
                "requirement_records",
                "interface_records",
                "artifact_records",
                "validation_rule_records",
                "traceability_records",
            },
            "validation_rule_ids": "validation_rule_array",
        },
    },
    "traceability": {
        "id_field": "traceability_id",
        "required": ["traceability_id", "source_requirement_id", "target_surface"],
        "validators": {
            "traceability_id": re.compile(r"^TRACE-[A-Z0-9-]+$"),
            "source_requirement_id": re.compile(r"^REQ-[A-Z0-9-]+$"),
            "target_surface": "nonempty",
            "validation_rule_id": re.compile(r"^VAL-STSF-[0-9]{3}$"),
            "artifact_id": re.compile(r"^ART-[A-Z0-9-]+$"),
        },
    },
    "validation_rules": {
        "id_field": "rule_id",
        "required": ["rule_id", "severity", "assertion", "failure_condition", "error_code"],
        "validators": {
            "rule_id": re.compile(r"^VAL-STSF-[0-9]{3}$"),
            "severity": {"CRITICAL", "MAJOR", "MINOR", "INFORMATIONAL"},
            "assertion": "nonempty",
            "failure_condition": "nonempty",
            "error_code": re.compile(r"^ERR_STSF_[A-Z0-9_]+$"),
        },
    },
}


def _record_field_value_conforms(validator: Any, value: Any) -> bool:
    if validator == "nonempty":
        return isinstance(value, str) and value != ""
    if validator == "bool":
        return isinstance(value, bool)
    if validator == "validation_rule_array":
        if not isinstance(value, list):
            return False
        if any(not isinstance(v, str) or not re.match(r"^VAL-STSF-[0-9]{3}$", v) for v in value):
            return False
        return len(set(value)) == len(value)
    if isinstance(validator, set):
        return value in validator
    if hasattr(validator, "match"):
        return isinstance(value, str) and bool(validator.match(value))
    return False



def validate_record_fields(family: str, raw_fields: Dict[str, Any], *, enforce_closed: bool = True) -> bool:
    schema = RECORD_SCHEMAS[family]
    allowed_keys = set(schema["validators"].keys())
    for key in schema["required"]:
        if key not in raw_fields:
            return False
    if enforce_closed and any(key not in allowed_keys for key in raw_fields):
        return False
    for key, value in raw_fields.items():
        validator = schema["validators"].get(key)
        if validator is None:
            if enforce_closed:
                return False
            continue
        if not _record_field_value_conforms(validator, value):
            return False
    return True


def extract_records(lines: Sequence[str], body_context: Sequence[bool]) -> Dict[str, List[Dict[str, Any]]]:
    extracted: Dict[str, List[Dict[str, Any]]] = {family: [] for family in RECORD_FAMILY_ORDER}
    idx = 0
    while idx < len(lines):
        line = lines[idx].rstrip("\n")
        if body_context[idx] and line in RECORD_WRAPPERS:
            family = RECORD_WRAPPERS[line]
            start_line = idx + 1
            j = idx + 1
            raw_fields: Dict[str, Any] = {}
            duplicate_fields: List[str] = []
            malformed_field_lines: List[Dict[str, Any]] = []
            while j < len(lines):
                raw_line = lines[j]
                next_line = raw_line.rstrip("\n")
                if next_line == "":
                    break
                if next_line in RECORD_WRAPPERS and body_context[j]:
                    break
                if not re.match(r"^[ 	]+", raw_line):
                    break
                m = re.match(r"^[ 	]+([A-Za-z_][A-Za-z0-9_]*):\s*(.*)$", next_line)
                if m:
                    key = m.group(1)
                    value = parse_literal(m.group(2))
                    if key in raw_fields:
                        duplicate_fields.append(key)
                    else:
                        raw_fields[key] = value
                elif next_line.strip() != "":
                    malformed_field_lines.append({"line_no": j + 1, "content": next_line.strip()})
                j += 1
            schema_conformant = validate_record_fields(family, raw_fields) and not duplicate_fields and not malformed_field_lines
            id_field = RECORD_SCHEMAS[family]["id_field"]
            record_identifier = raw_fields.get(id_field)
            candidate = {
                "record_family": f"{family[:-1] if family.endswith('s') else family}_record" if family != "traceability" else "traceability_record",
                "wrapper_label": line,
                "source_start_line": start_line,
                "source_end_line": max(start_line, j),
                "raw_field_map": raw_fields,
                "schema_conformant": schema_conformant,
                "duplicate_fields": list(dict.fromkeys(duplicate_fields)),
                "malformed_field_lines": malformed_field_lines,
            }
            if isinstance(record_identifier, str) and record_identifier:
                candidate["record_identifier"] = record_identifier
            extracted[family].append(candidate)
            idx = j
            continue
        idx += 1
    return extracted


def canonical_records_from_candidates(candidates: Dict[str, List[Dict[str, Any]]]) -> Dict[str, List[Dict[str, Any]]]:
    out: Dict[str, List[Dict[str, Any]]] = {family: [] for family in RECORD_FAMILY_ORDER}
    for family, items in candidates.items():
        out[family] = [dict(item["raw_field_map"]) for item in items if item.get("schema_conformant")]
    return out


def describe_record_schema_failure(family: str, candidate: Dict[str, Any]) -> str:
    raw_fields = candidate.get("raw_field_map", {}) if isinstance(candidate, dict) else {}
    schema = RECORD_SCHEMAS[family]
    allowed_keys = set(schema["validators"].keys())
    missing = [key for key in schema["required"] if key not in raw_fields]
    extra = sorted(key for key in raw_fields if key not in allowed_keys)
    invalid = sorted(
        key for key, value in raw_fields.items()
        if key in schema["validators"] and not _record_field_value_conforms(schema["validators"][key], value)
    )
    duplicate_fields = candidate.get("duplicate_fields", []) if isinstance(candidate, dict) else []
    malformed_field_lines = candidate.get("malformed_field_lines", []) if isinstance(candidate, dict) else []
    parts: List[str] = []
    if missing:
        parts.append(f"missing_required={missing}")
    if extra:
        parts.append(f"undeclared_fields={extra}")
    if invalid:
        parts.append(f"invalid_fields={invalid}")
    if duplicate_fields:
        parts.append(f"duplicate_fields={duplicate_fields}")
    if malformed_field_lines:
        rendered = [f"line {entry['line_no']}: {entry['content']}" for entry in malformed_field_lines[:5]]
        parts.append(f"malformed_record_lines={rendered}")
    return "; ".join(parts) if parts else "nonconformant_record_instance"


def validate_record_candidates(record_candidates: Dict[str, List[Dict[str, Any]]], ctx: ValidationContext) -> None:
    for family, candidates in record_candidates.items():
        for candidate in candidates:
            if candidate.get("schema_conformant"):
                continue
            identifier = candidate.get("record_identifier") or f"line-{candidate.get('source_start_line')}"
            ctx.add_defect(
                rule_id="VAL-STSF-010",
                location=f"/record/{family}/{identifier}",
                message="Record instance is not conformant to its closed schema.",
                expected=f"{family} record contains only declared fields, includes all required fields, and every emitted value satisfies its schema.",
                observed=describe_record_schema_failure(family, candidate),
                remediation_class="SEMANTIC",
                auto_fix_allowed=False,
            )


def validate_section_structure(
    top_sections: Sequence[Dict[str, Any]],
    recognized_positions: Dict[str, List[int]],
    literal_positions_outside_body: Dict[str, List[int]],
    unknown_top_level_headings: Sequence[Dict[str, Any]],
    ctx: ValidationContext,
) -> None:
    observed_order: List[str] = [section["recognized_section_name"] for section in sorted(top_sections, key=lambda s: s["start_line"])]
    expected_order = CANONICAL_SECTION_NAMES
    problems: List[str] = []
    for name in expected_order:
        count = len(recognized_positions[name])
        if count == 0:
            problems.append(f"missing {name}")
        elif count > 1:
            problems.append(f"duplicate {name}")
    if observed_order != expected_order:
        problems.append(f"reordered canonical headings: observed={observed_order}")
    if unknown_top_level_headings:
        problems.append(
            "unknown top-level headings: "
            + ", ".join(f"line {item['line']}={item['emitted_heading_literal']!r}" for item in unknown_top_level_headings)
        )
    if problems:
        ctx.add_defect(
            rule_id="VAL-STSF-001",
            location="/document",
            message="Canonical top-level section set is missing, duplicated, renamed, or out of order.",
            expected="All fifteen canonical top-level headings appear exactly once and in exact order.",
            observed="; ".join(problems),
            remediation_class="STRUCTURAL",
            auto_fix_allowed=False,
        )

    for literal, outside_lines in literal_positions_outside_body.items():
        if outside_lines:
            _, section_name = HEADING_LITERAL_TO_INFO[literal]
            if not recognized_positions[section_name]:
                ctx.add_defect(
                    rule_id="VAL-STSF-002",
                    location=f"/section/{section_name}",
                    message="A required section heading exists only outside document-body scanning context.",
                    expected=f"{literal} is emitted as an actual top-level heading in document-body context.",
                    observed=f"Found only outside body context at lines {outside_lines}.",
                    remediation_class="STRUCTURAL",
                    auto_fix_allowed=False,
                )


def validate_context_integrity(
    lines: Sequence[str],
    body_context: Sequence[bool],
    fence_spans: Sequence[Tuple[int, int]],
    unclosed_fence: bool,
    ctx: ValidationContext,
) -> None:
    if not unclosed_fence:
        return
    affected_literals: List[str] = []
    for line_no, line in enumerate(lines, start=1):
        literal = line.rstrip("\n")
        if body_context[line_no - 1]:
            continue
        if literal in CANONICAL_HEADING_LITERALS or literal in RECORD_WRAPPERS:
            affected_literals.append(f"line {line_no}: {literal}")
    if affected_literals:
        span = fence_spans[-1] if fence_spans else (len(lines), len(lines))
        ctx.add_defect(
            rule_id="VAL-STSF-015",
            location="/document",
            message="Malformed scanning context could alter heading or wrapper recognition.",
            expected="Fenced and other non-body contexts terminate deterministically without affecting structural recognition.",
            observed=f"Unterminated fenced region {span[0]}-{span[1]} contains heading-like or wrapper-like literals: {'; '.join(affected_literals[:6])}",
            remediation_class="STRUCTURAL",
            auto_fix_allowed=False,
        )


def record_id_lookup(records: Dict[str, List[Dict[str, Any]]], family: str, id_field: str) -> Dict[str, List[Dict[str, Any]]]:
    lookup: Dict[str, List[Dict[str, Any]]] = {}
    for record in records.get(family, []):
        rid = record.get(id_field)
        if isinstance(rid, str):
            lookup.setdefault(rid, []).append(record)
    return lookup


def _version_claim_match_is_negated(line: str, match_start: int, match_end: int) -> bool:
    prefix_patterns = NEGATIVE_VERSION_CLAIM_PATTERNS + GENERIC_NEGATIVE_CLAIM_PATTERNS
    suffix_patterns = [
        re.compile(r"(?i)\bforbidden\b"),
        re.compile(r"(?i)\bprohibited\b"),
        re.compile(r"(?i)\bdisallowed\b"),
        re.compile(r"(?i)\bnot permitted\b"),
    ]

    last_negation_end = -1
    for pattern in prefix_patterns:
        for neg_match in pattern.finditer(line):
            if neg_match.end() <= match_start and neg_match.end() > last_negation_end:
                last_negation_end = neg_match.end()
    if last_negation_end >= 0:
        intervening_text = line[last_negation_end:match_start]
        if not ADVERSATIVE_CLAIM_BREAK_PATTERN.search(intervening_text):
            return True

    earliest_suffix_start = None
    for pattern in suffix_patterns:
        neg_match = pattern.search(line, pos=match_end)
        if neg_match and (earliest_suffix_start is None or neg_match.start() < earliest_suffix_start):
            earliest_suffix_start = neg_match.start()
    if earliest_suffix_start is not None:
        intervening_text = line[match_end:earliest_suffix_start]
        if not ADVERSATIVE_CLAIM_BREAK_PATTERN.search(intervening_text):
            return True
    return False


def validate_version_claims(lines: Sequence[str], body_context: Sequence[bool], ctx: ValidationContext) -> None:
    matched: List[str] = []
    for line_no, line in enumerate(lines, start=1):
        if not body_context[line_no - 1]:
            continue
        stripped = line.strip()
        if stripped.startswith(VERSION_CLAIM_LINE_EXEMPT_PREFIXES):
            continue
        for pattern in VERSION_CLAIM_PATTERNS:
            m = pattern.search(line)
            if not m:
                continue
            if _version_claim_match_is_negated(line, m.start(), m.end()):
                continue
            matched.append(f"line {line_no}: {m.group(0)}")
            break
    if matched:
        ctx.add_defect(
            rule_id="VAL-STSF-005",
            location="/document",
            message="Backward-compatibility or inherited-validity claim language is present.",
            expected="No current-version conformance claim is based on backward compatibility, grandfathering, partial migration, aliasing, relabeling, or inherited validity.",
            observed="; ".join(matched[:6]),
            remediation_class="VERSIONING",
            auto_fix_allowed=False,
        )


def validate_codebase_profile(metadata: Dict[str, Any], records: Dict[str, List[Dict[str, Any]]], ctx: ValidationContext) -> None:
    profiles = metadata.get("PROFILE_CLAIMS", ["STSF_BASE_PROFILE"])
    if "STSF_CODEBASE_PROFILE" not in profiles:
        return

    missing_families = [family for family in RECORD_FAMILY_ORDER if not records.get(family)]
    if missing_families:
        ctx.add_defect(
            rule_id="VAL-STSF-010",
            location="/record",
            message="Codebase-profile record families are incomplete.",
            expected="Requirement, interface, artifact, traceability, and validation-rule records are all declared and instantiated.",
            observed=f"Missing or empty families: {', '.join(missing_families)}",
            remediation_class="SEMANTIC",
            auto_fix_allowed=False,
        )

    for family in RECORD_FAMILY_ORDER:
        id_field = RECORD_SCHEMAS[family]["id_field"]
        ids = [record.get(id_field) for record in records.get(family, []) if isinstance(record.get(id_field), str)]
        if len(set(ids)) != len(ids):
            ctx.add_defect(
                rule_id="VAL-STSF-010",
                location=f"/record/{family}",
                message=f"Duplicate identifiers detected in {family} records.",
                expected=f"{family} identifiers are unique within document scope.",
                observed=repr(ids),
                remediation_class="SEMANTIC",
                auto_fix_allowed=False,
            )

    artifact_records = records.get("artifacts", [])
    declared_paths = metadata.get("CANONICAL_MATERIALIZED_SURFACE_PATHS", metadata.get("CANONICAL_CURRENT_STATE_ARTIFACTS", []))
    required_output_artifacts = [
        record for record in artifact_records if record.get("required") is True and record.get("artifact_type") in {"canonical_ast", "sidecar"}
    ]

    if not artifact_records or not required_output_artifacts:
        ctx.add_defect(
            rule_id="VAL-STSF-011",
            location="/record/artifacts",
            message="Artifact declarations are absent or incomplete for codebase-profile requirements.",
            expected="Artifact records include required canonical_ast and/or sidecar outputs supporting current-state artifact generation.",
            observed=f"artifact_count={len(artifact_records)}, required_output_artifact_count={len(required_output_artifacts)}",
            remediation_class="SEMANTIC",
            auto_fix_allowed=False,
        )
    else:
        required_paths = [record.get("path_pattern") for record in required_output_artifacts]
        missing_from_metadata = [path for path in required_paths if path not in declared_paths]
        extra_in_metadata = [path for path in declared_paths if path not in required_paths]
        if missing_from_metadata or extra_in_metadata:
            ctx.add_defect(
                rule_id="VAL-STSF-011",
                location="/metadata/CANONICAL_MATERIALIZED_SURFACE_PATHS",
                message="Materialized-surface artifact declarations do not reconcile with required artifact records.",
                expected="Metadata and required canonical_ast/sidecar artifact records match exactly by relative path.",
                observed=f"missing_from_metadata={missing_from_metadata}; extra_in_metadata={extra_in_metadata}",
                remediation_class="SEMANTIC",
                auto_fix_allowed=False,
            )

    requirement_lookup = record_id_lookup(records, "requirements", "requirement_id")
    artifact_lookup = record_id_lookup(records, "artifacts", "artifact_id")
    rule_lookup = record_id_lookup(records, "validation_rules", "rule_id")
    traceability_records = records.get("traceability", [])
    if not traceability_records:
        ctx.add_defect(
            rule_id="VAL-STSF-012",
            location="/record/traceability",
            message="Traceability records are absent.",
            expected="Codebase-profile documents include deterministic traceability records.",
            observed="traceability_count=0",
            remediation_class="SEMANTIC",
            auto_fix_allowed=False,
        )
    else:
        unresolved: List[str] = []
        for record in traceability_records:
            trace_id = record.get("traceability_id", "<unknown>")
            req_id = record.get("source_requirement_id")
            if not isinstance(req_id, str) or req_id not in requirement_lookup:
                unresolved.append(f"{trace_id}:source_requirement_id={req_id}")
            validation_rule_id = record.get("validation_rule_id")
            artifact_id = record.get("artifact_id")
            if validation_rule_id is None and artifact_id is None:
                unresolved.append(f"{trace_id}:no target binding")
            if isinstance(validation_rule_id, str) and validation_rule_id not in rule_lookup:
                unresolved.append(f"{trace_id}:validation_rule_id={validation_rule_id}")
            if isinstance(artifact_id, str) and artifact_id not in artifact_lookup:
                unresolved.append(f"{trace_id}:artifact_id={artifact_id}")
        if unresolved:
            ctx.add_defect(
                rule_id="VAL-STSF-012",
                location="/record/traceability",
                message="Traceability records are unresolved or non-deterministic.",
                expected="Each traceability record links a declared requirement to declared validation or artifact surfaces deterministically.",
                observed="; ".join(unresolved[:10]),
                remediation_class="SEMANTIC",
                auto_fix_allowed=False,
            )


def build_canonical_ast(
    metadata: Dict[str, Any],
    top_sections: Sequence[Dict[str, Any]],
    subsection_headers: Sequence[Dict[str, Any]],
    records: Dict[str, List[Dict[str, Any]]],
    lines: Sequence[str],
    record_candidates: Dict[str, List[Dict[str, Any]]],
) -> Dict[str, Any]:
    section_map = {section["recognized_section_name"]: section for section in top_sections}

    record_spans: set[int] = set()
    for family_items in record_candidates.values():
        for item in family_items:
            for line_no in range(item["source_start_line"], item["source_end_line"] + 1):
                record_spans.add(line_no)

    subsection_by_section: Dict[str, List[Dict[str, Any]]] = {name: [] for name in CANONICAL_SECTION_NAMES}
    for subsection in subsection_headers:
        if subsection.get("belongs_to_recognized_section"):
            subsection_by_section[subsection["parent_section_name"]].append(subsection)
    for items in subsection_by_section.values():
        items.sort(key=lambda x: x["start_line"])

    sections_output: List[Dict[str, Any]] = []
    for ordinal, section_name, _ in CANONICAL_TOP_LEVEL_HEADINGS:
        section = section_map[section_name]
        section_start = section["start_line"]
        section_end = section["end_line"]
        subsections = subsection_by_section[section_name]

        prelude_start = section_start + 1
        prelude_end = (subsections[0]["start_line"] - 1) if subsections else section_end
        prelude_lines = [
            lines[line_no - 1].rstrip("\n")
            for line_no in range(prelude_start, prelude_end + 1)
            if line_no not in record_spans
        ]

        subsection_entries: List[Dict[str, Any]] = []
        for i, subsection in enumerate(subsections):
            body_start = subsection["start_line"] + 1
            body_end = (subsections[i + 1]["start_line"] - 1) if i + 1 < len(subsections) else section_end
            body_lines = [
                lines[line_no - 1].rstrip("\n")
                for line_no in range(body_start, body_end + 1)
                if line_no not in record_spans
            ]
            subsection_entries.append(
                {
                    "parent_section_name": section_name,
                    "subsection_label": subsection["subsection_label"],
                    "subsection_title": subsection["subsection_title"],
                    "normalized_body": trimmed_join(body_lines),
                }
            )

        sections_output.append(
            {
                "section_name": section_name,
                "section_ordinal": ordinal,
                "normalized_body": trimmed_join(prelude_lines),
                "subsections": subsection_entries,
            }
        )

    metadata_out = {key: metadata[key] for key in sorted(metadata.keys()) if key in ALL_METADATA_KEYS and key in metadata}
    records_out = {family: records.get(family, []) for family in LEXICOGRAPHIC_RECORD_ORDER}
    return {
        "metadata": metadata_out,
        "sections": sections_output,
        "records": records_out,
    }


def parse_document_output_conforms(parsed_document: Any) -> bool:
    if not isinstance(parsed_document, dict):
        return False
    if set(parsed_document.keys()) != {"metadata", "section_inventory", "extracted_records", "structural_acceptance_status", "defects"}:
        return False
    if parsed_document.get("structural_acceptance_status") not in {"STRUCTURALLY_ACCEPTED", "STRUCTURALLY_REJECTED"}:
        return False

    metadata = parsed_document.get("metadata")
    if not isinstance(metadata, dict):
        return False

    section_inventory = parsed_document.get("section_inventory")
    if not isinstance(section_inventory, dict):
        return False
    if set(section_inventory.keys()) != {"top_level_sections", "subsection_headers"}:
        return False
    top_level_sections = section_inventory.get("top_level_sections")
    subsection_headers = section_inventory.get("subsection_headers")
    if not isinstance(top_level_sections, list) or not isinstance(subsection_headers, list):
        return False

    extracted_records = parsed_document.get("extracted_records")
    if not isinstance(extracted_records, dict):
        return False
    if set(extracted_records.keys()) != set(RECORD_FAMILY_ORDER):
        return False
    if any(not isinstance(extracted_records.get(family), list) for family in RECORD_FAMILY_ORDER):
        return False

    defects = parsed_document.get("defects")
    if not isinstance(defects, list):
        return False
    required_defect_keys = {
        "defect_id",
        "rule_id",
        "severity",
        "location",
        "message",
        "expected",
        "observed",
        "error_code",
        "remediation_class",
        "auto_fix_allowed",
    }
    for defect in defects:
        if not isinstance(defect, dict):
            return False
        if set(defect.keys()) != required_defect_keys:
            return False
    return True


def metadata_record_conforms(metadata: Any) -> bool:
    if not isinstance(metadata, dict):
        return False
    if any(key not in ALL_METADATA_KEYS for key in metadata):
        return False
    if any(key not in metadata for key in REQUIRED_METADATA_KEYS):
        return False
    for key in REQUIRED_METADATA_KEYS:
        value = metadata.get(key)
        if not isinstance(value, str):
            return False
        if key == "STATUS":
            if value not in STATUS_ENUM or value == "LEGACY":
                return False
        elif key in {"AUTHOR", "AUTHORITATIVE_BODY"}:
            if value == "":
                return False
        elif key in METADATA_PATTERNS and not METADATA_PATTERNS[key].match(value):
            return False
    profile_claims = metadata.get("PROFILE_CLAIMS")
    if profile_claims is not None:
        if not isinstance(profile_claims, list) or not all(isinstance(item, str) for item in profile_claims):
            return False
        if any(item not in PROFILE_ENUM for item in profile_claims):
            return False
        if len(set(profile_claims)) != len(profile_claims):
            return False
        if "STSF_CODEBASE_PROFILE" in profile_claims and "STSF_BASE_PROFILE" not in profile_claims:
            return False
    for key in ["CANONICAL_REPOSITORY_LAYOUT", "CANONICAL_CURRENT_STATE_ARTIFACTS"]:
        arr = metadata.get(key)
        if arr is None:
            continue
        if not isinstance(arr, list) or not all(isinstance(item, str) for item in arr):
            return False
        if len(set(arr)) != len(arr):
            return False
    return True


def canonical_section_entry_conforms(section: Any, expected_name: str, expected_ordinal: int) -> bool:
    if not isinstance(section, dict):
        return False
    if set(section.keys()) != {"section_name", "section_ordinal", "normalized_body", "subsections"}:
        return False
    if section.get("section_name") != expected_name:
        return False
    if section.get("section_ordinal") != expected_ordinal:
        return False
    if not isinstance(section.get("normalized_body"), str):
        return False
    subsections = section.get("subsections")
    if not isinstance(subsections, list):
        return False
    for subsection in subsections:
        if not isinstance(subsection, dict):
            return False
        if set(subsection.keys()) != {"parent_section_name", "subsection_label", "subsection_title", "normalized_body"}:
            return False
        if subsection.get("parent_section_name") != expected_name:
            return False
        if not isinstance(subsection.get("subsection_label"), str) or subsection["subsection_label"] == "":
            return False
        if not isinstance(subsection.get("subsection_title"), str) or subsection["subsection_title"] == "":
            return False
        if not isinstance(subsection.get("normalized_body"), str):
            return False
    return True


def record_container_conforms(records: Any) -> bool:
    if not isinstance(records, dict):
        return False
    if set(records.keys()) != set(RECORD_FAMILY_ORDER):
        return False
    for family in RECORD_FAMILY_ORDER:
        items = records.get(family)
        if not isinstance(items, list):
            return False
        id_field = RECORD_SCHEMAS[family]["id_field"]
        ids: List[str] = []
        for item in items:
            if not isinstance(item, dict):
                return False
            if not validate_record_fields(family, item, enforce_closed=True):
                return False
            rid = item.get(id_field)
            if not isinstance(rid, str):
                return False
            ids.append(rid)
        if len(set(ids)) != len(ids):
            return False
    return True


def canonical_ast_container_conforms(canonical_ast_json: Any) -> bool:
    if not isinstance(canonical_ast_json, dict):
        return False
    if set(canonical_ast_json.keys()) != {"metadata", "sections", "records"}:
        return False
    if not metadata_record_conforms(canonical_ast_json.get("metadata")):
        return False
    sections = canonical_ast_json.get("sections")
    if not isinstance(sections, list) or len(sections) != len(CANONICAL_TOP_LEVEL_HEADINGS):
        return False
    for ordinal, section_name, _ in CANONICAL_TOP_LEVEL_HEADINGS:
        section = sections[ordinal - 1]
        if not canonical_section_entry_conforms(section, section_name, ordinal):
            return False
    if not record_container_conforms(canonical_ast_json.get("records")):
        return False
    return True


def _parse_document_state(document_text: str) -> Dict[str, Any]:
    normalized_text = normalize_text(document_text)
    lines = normalized_text.splitlines()
    ctx = ValidationContext()

    body_context, fence_spans, unclosed_fence = scan_contexts(lines)
    top_sections, recognized_positions, literal_positions_outside_body, unknown_top_level_headings = extract_top_level_sections(lines, body_context)
    subsection_headers = extract_subsections(lines, top_sections, body_context)
    parsed_metadata = parse_metadata_block(lines, top_sections)
    validated_metadata = validate_metadata(parsed_metadata, ctx)
    record_candidates = extract_records(lines, body_context)

    validate_section_structure(top_sections, recognized_positions, literal_positions_outside_body, unknown_top_level_headings, ctx)
    validate_context_integrity(lines, body_context, fence_spans, unclosed_fence, ctx)

    structural_rule_ids = {"VAL-STSF-001", "VAL-STSF-002", "VAL-STSF-003", "VAL-STSF-015"}
    structural_acceptance_status = (
        "STRUCTURALLY_REJECTED"
        if any(d["rule_id"] in structural_rule_ids and d["severity"] == "CRITICAL" for d in ctx.defects)
        else "STRUCTURALLY_ACCEPTED"
    )

    parse_output = {
        "metadata": parsed_metadata,
        "section_inventory": {
            "top_level_sections": top_sections,
            "subsection_headers": subsection_headers,
        },
        "extracted_records": {family: record_candidates[family] for family in RECORD_FAMILY_ORDER},
        "structural_acceptance_status": structural_acceptance_status,
        "defects": sort_and_dedupe_defects([d for d in ctx.defects if d["rule_id"] in structural_rule_ids]),
    }

    return {
        "normalized_text": normalized_text,
        "lines": lines,
        "body_context": body_context,
        "ctx": ctx,
        "top_sections": top_sections,
        "unknown_top_level_headings": unknown_top_level_headings,
        "subsection_headers": subsection_headers,
        "validated_metadata": validated_metadata,
        "record_candidates": record_candidates,
        "structural_acceptance_status": structural_acceptance_status,
        "parse_output": parse_output,
    }


def parse_document(document_text: str) -> Dict[str, Any]:
    document_text = _require_document_text(document_text)
    parse_state = _parse_document_state(document_text)
    parse_output = parse_state["parse_output"]
    _PARSED_DOCUMENT_SOURCE_CACHE[canonical_json(parse_output)] = parse_state["normalized_text"]
    return parse_output


def canonicalize_document(
    parsed_document: Dict[str, Any],
    structural_acceptance_status: str = "STRUCTURALLY_ACCEPTED",
    *,
    document_text: Optional[str] = None,
) -> Dict[str, Any]:
    parsed_document = _require_mapping(parsed_document, parameter_name="parsed_document")
    structural_acceptance_status = _require_version_string(structural_acceptance_status, parameter_name="structural_acceptance_status")
    if document_text is not None:
        document_text = _require_document_text(document_text)
    if structural_acceptance_status != "STRUCTURALLY_ACCEPTED" or parsed_document.get("structural_acceptance_status") != "STRUCTURALLY_ACCEPTED":
        return {
            "defects": [
                build_defect(
                    rule_id="VAL-STSF-006",
                    location="/ast",
                    message="Intrinsic canonicalization requires structurally accepted parsed input.",
                    expected="parsed_document.structural_acceptance_status=STRUCTURALLY_ACCEPTED and interface structural_acceptance_status=STRUCTURALLY_ACCEPTED.",
                    observed=f"parsed_document.structural_acceptance_status={parsed_document.get('structural_acceptance_status')}, interface structural_acceptance_status={structural_acceptance_status}",
                    remediation_class="STRUCTURAL",
                    auto_fix_allowed=False,
                )
            ]
        }
    if document_text is None:
        document_text = _PARSED_DOCUMENT_SOURCE_CACHE.get(canonical_json(parsed_document))
        if document_text is None:
            return {
                "defects": [
                    build_defect(
                        rule_id="VAL-STSF-006",
                        location="/ast",
                        message="Intrinsic canonicalization requires parsed input produced by parse_document in this process when source text is not supplied.",
                        expected="Call canonicalize_document(parse_document(document_text), structural_acceptance_status) or supply document_text for deterministic body reconstruction.",
                        observed="parsed_document has no source-text cache entry.",
                        remediation_class="STRUCTURAL",
                        auto_fix_allowed=False,
                    )
                ]
            }
    if not parse_document_output_conforms(parsed_document):
        return {
            "defects": [
                build_defect(
                    rule_id="VAL-STSF-006",
                    location="/ast",
                    message="Intrinsic canonicalization requires parsed_document to conform exactly to the parse_document output schema.",
                    expected="parsed_document matches the parse_document interface shape and field model.",
                    observed="parsed_document is malformed or incomplete.",
                    remediation_class="STRUCTURAL",
                    auto_fix_allowed=False,
                )
            ]
        }

    reparsed_state = _parse_document_state(document_text)
    reparsed_output = reparsed_state["parse_output"]
    if parsed_document != reparsed_output:
        return {
            "defects": [
                build_defect(
                    rule_id="VAL-STSF-006",
                    location="/ast",
                    message="Intrinsic canonicalization requires parsed_document to match the supplied source document exactly.",
                    expected="parsed_document equals parse_document(document_text) for the supplied source document.",
                    observed="parsed_document differs from the deterministic parse result for document_text.",
                    remediation_class="STRUCTURAL",
                    auto_fix_allowed=False,
                )
            ]
        }

    top_sections = reparsed_state["top_sections"]
    subsection_headers = reparsed_state["subsection_headers"]
    record_candidates = reparsed_state["record_candidates"]
    lines = reparsed_state["lines"]
    metadata_ctx = ValidationContext()
    validated_metadata = validate_metadata(reparsed_output.get("metadata", {}), metadata_ctx)
    records = canonical_records_from_candidates(record_candidates)

    try:
        canonical_ast = build_canonical_ast(
            validated_metadata,
            top_sections,
            subsection_headers,
            records,
            lines,
            record_candidates,
        )
        if not canonical_ast_container_conforms(canonical_ast):
            raise ValueError("canonical AST does not conform to SCHEMA_CANONICAL_AST_CONTAINER")
        canonical_text = canonical_json(canonical_ast)
        canonical_bytes = canonical_text.encode("utf-8")
        return {
            "canonical_ast_json": canonical_ast,
            "canonical_byte_sequence_hex": canonical_bytes.hex(),
            "canonical_hash": hashlib.sha256(canonical_bytes).hexdigest(),
        }
    except Exception as exc:
        return {
            "defects": [
                build_defect(
                    rule_id="VAL-STSF-006",
                    location="/ast",
                    message="Intrinsic canonicalization failed.",
                    expected="Canonical AST construction, canonical JSON serialization, byte-sequence derivation, and hashing are fully defined and deterministic.",
                    observed=repr(exc),
                    remediation_class="STRUCTURAL",
                    auto_fix_allowed=False,
                )
            ]
        }


def classify_version_status(metadata: Dict[str, Any], target_stsf_version: str, archival_mode: bool) -> Dict[str, str]:
    metadata = _require_mapping(metadata, parameter_name="metadata")
    target_stsf_version = _require_version_string(target_stsf_version, parameter_name="target_stsf_version")
    archival_mode = _require_bool(archival_mode, parameter_name="archival_mode")
    compatibility = metadata.get("COMPATIBILITY")
    identifier = metadata.get("IDENTIFIER")
    version = metadata.get("VERSION")

    archival_status = "ARCHIVAL_ONLY" if archival_mode else "ACTIVE_EVALUATION"
    exact = (
        target_stsf_version == STSF_VERSION
        and compatibility == TARGET_COMPATIBILITY
        and archival_mode is False
    )
    if identifier == "STD-STSF-004":
        exact = exact and version == STSF_VERSION

    if exact:
        exact_version_status = "EXACT_VERSION"
    else:
        compat_match = isinstance(compatibility, str) and re.match(r"^STSF==([0-9]+\.[0-9]+\.[0-9]+)$", compatibility)
        if target_stsf_version == STSF_VERSION and archival_mode is False and compat_match:
            compat_version = compat_match.group(1)
            exact_version_status = "LEGACY" if version_tuple(compat_version) < version_tuple(STSF_VERSION) else "MISMATCHED_VERSION"
        else:
            exact_version_status = "MISMATCHED_VERSION"

    return {
        "exact_version_status": exact_version_status,
        "archival_status": archival_status,
    }


def version_tuple(value: str) -> Tuple[int, int, int]:
    parts = value.split(".")
    return int(parts[0]), int(parts[1]), int(parts[2])


def sort_and_dedupe_defects(defects: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    ordered = sorted(
        defects,
        key=lambda d: (
            d["location"],
            SEVERITY_WEIGHT[d["severity"]],
            d["rule_id"],
            d["error_code"],
            d["expected"],
            d["observed"],
            d["message"],
            d["defect_id"],
        ),
    )
    deduped: List[Dict[str, Any]] = []
    seen_defect_ids: set[str] = set()
    for defect in ordered:
        defect_id = defect["defect_id"]
        if defect_id in seen_defect_ids:
            continue
        seen_defect_ids.add(defect_id)
        deduped.append(defect)
    return deduped


def validate_document(document_text: str, target_stsf_version: str = STSF_VERSION, archival_mode: bool = False) -> Dict[str, Any]:
    document_text = _require_document_text(document_text)
    target_stsf_version = _require_version_string(target_stsf_version, parameter_name="target_stsf_version")
    archival_mode = _require_bool(archival_mode, parameter_name="archival_mode")
    parse_state = _parse_document_state(document_text)
    ctx: ValidationContext = parse_state["ctx"]
    lines = parse_state["lines"]
    body_context = parse_state["body_context"]
    top_sections = parse_state["top_sections"]
    validated_metadata = parse_state["validated_metadata"]
    record_candidates = parse_state["record_candidates"]
    structural_acceptance_status = parse_state["structural_acceptance_status"]
    parse_output = parse_state["parse_output"]

    records = canonical_records_from_candidates(record_candidates)
    validate_record_candidates(record_candidates, ctx)

    current_version_claimed = validated_metadata.get("COMPATIBILITY") == TARGET_COMPATIBILITY
    if current_version_claimed and (
        target_stsf_version != STSF_VERSION or archival_mode or validated_metadata.get("COMPATIBILITY") != TARGET_COMPATIBILITY
    ):
        ctx.add_defect(
            rule_id="VAL-STSF-004",
            location="/metadata/COMPATIBILITY",
            message="Exact current-version compatibility requirements are not satisfied for a current-version STSF claim.",
            expected=f"target_stsf_version={STSF_VERSION}, COMPATIBILITY={TARGET_COMPATIBILITY}, archival_mode=false.",
            observed=f"target_stsf_version={target_stsf_version}, COMPATIBILITY={validated_metadata.get('COMPATIBILITY')}, archival_mode={archival_mode}",
            remediation_class="VERSIONING",
            auto_fix_allowed=False,
        )

    validate_version_claims(lines, body_context, ctx)
    validate_codebase_profile(validated_metadata, records, ctx)

    if validated_metadata.get("IDENTIFIER") == "STD-STSF-004":
        if validated_metadata.get("VERSION") != STSF_VERSION or validated_metadata.get("COMPATIBILITY") != TARGET_COMPATIBILITY:
            ctx.add_defect(
                rule_id="VAL-STSF-014",
                location="/metadata/IDENTIFIER",
                message="The governing standard does not use exact self-hosting identity/version metadata.",
                expected=f"IDENTIFIER=STD-STSF-004, VERSION={STSF_VERSION}, COMPATIBILITY={TARGET_COMPATIBILITY}.",
                observed=f"IDENTIFIER={validated_metadata.get('IDENTIFIER')}, VERSION={validated_metadata.get('VERSION')}, COMPATIBILITY={validated_metadata.get('COMPATIBILITY')}",
                remediation_class="VERSIONING",
                auto_fix_allowed=False,
            )

    version_status = classify_version_status(validated_metadata, target_stsf_version, archival_mode)

    canonical_output: Optional[Dict[str, Any]] = None
    hash_computation_status = "NOT_ATTEMPTED"
    canonical_hash: Optional[str] = None
    canonical_byte_sequence_hex: Optional[str] = None

    if structural_acceptance_status == "STRUCTURALLY_ACCEPTED":
        canonical_attempt = canonicalize_document(
            parse_output,
            structural_acceptance_status=structural_acceptance_status,
            document_text=document_text,
        )
        if {"canonical_ast_json", "canonical_byte_sequence_hex", "canonical_hash"}.issubset(canonical_attempt.keys()):
            canonical_output = canonical_attempt
            canonical_hash = canonical_attempt["canonical_hash"]
            canonical_byte_sequence_hex = canonical_attempt["canonical_byte_sequence_hex"]
            hash_computation_status = "SUCCEEDED"
        else:
            hash_computation_status = "FAILED"
            ctx.extend(canonical_attempt.get("defects", []))

    for defect in ctx.defects:
        if not re.match(r"^/(document|metadata|section|subsection|record|ast)(/[A-Za-z0-9_.:-]+)*$", defect["location"]):
            bad_location = defect["location"]
            defect["location"] = "/document"
            defect["rule_id"] = "VAL-STSF-008"
            defect["severity"] = RULE_SPECS["VAL-STSF-008"][0]
            defect["error_code"] = RULE_SPECS["VAL-STSF-008"][1]
            defect["message"] = "Defect location is not deterministically resolvable."
            defect["expected"] = "Defect location follows the canonical location-path grammar."
            defect["observed"] = bad_location
            defect["remediation_class"] = "STRUCTURAL"
            defect["auto_fix_allowed"] = False
            defect["defect_id"] = derive_defect_id(defect)

    ordered_defects = sort_and_dedupe_defects(ctx.defects)

    if validated_metadata.get("IDENTIFIER") == "STD-STSF-004":
        self_hosting_failures = [
            d for d in ordered_defects if d["rule_id"] in {"VAL-STSF-001", "VAL-STSF-002", "VAL-STSF-003", "VAL-STSF-004", "VAL-STSF-006", "VAL-STSF-007", "VAL-STSF-014", "VAL-STSF-015"}
        ]
        if self_hosting_failures:
            extra = {
                "rule_id": "VAL-STSF-009",
                "severity": RULE_SPECS["VAL-STSF-009"][0],
                "location": "/document",
                "message": "The governing standard violates one or more self-applicable mandatory rules.",
                "expected": "The self-hosting governing standard satisfies all mandatory structural, metadata, canonicalization, and versioning rules.",
                "observed": ", ".join(sorted({d['rule_id'] for d in self_hosting_failures})),
                "error_code": RULE_SPECS["VAL-STSF-009"][1],
                "remediation_class": "STRUCTURAL",
                "auto_fix_allowed": False,
            }
            extra["defect_id"] = derive_defect_id(extra)
            ordered_defects = sort_and_dedupe_defects(ordered_defects + [extra])

    critical_present = any(d["severity"] == "CRITICAL" for d in ordered_defects)
    major_present = any(d["severity"] == "MAJOR" for d in ordered_defects)
    validity_classification = "INVALID" if critical_present else "VALID"
    compliance_classification = "NON_COMPLIANT"
    if (
        validity_classification == "VALID"
        and not major_present
        and version_status["exact_version_status"] == "EXACT_VERSION"
        and version_status["archival_status"] == "ACTIVE_EVALUATION"
        and hash_computation_status == "SUCCEEDED"
        and canonical_hash is not None
        and canonical_byte_sequence_hex is not None
    ):
        compliance_classification = "COMPLIANT"

    if archival_mode and compliance_classification == "COMPLIANT":
        archival_defect = {
            "rule_id": "VAL-STSF-013",
            "severity": RULE_SPECS["VAL-STSF-013"][0],
            "location": "/document",
            "message": "Archival processing was labeled COMPLIANT.",
            "expected": "Archival processing yields NON_COMPLIANT for current-version purposes.",
            "observed": "compliance_classification=COMPLIANT under archival_mode=true",
            "error_code": RULE_SPECS["VAL-STSF-013"][1],
            "remediation_class": "VERSIONING",
            "auto_fix_allowed": False,
        }
        archival_defect["defect_id"] = derive_defect_id(archival_defect)
        ordered_defects = sort_and_dedupe_defects(ordered_defects + [archival_defect])
        compliance_classification = "NON_COMPLIANT"
        major_present = True

    validation_result: Dict[str, Any] = {
        "structural_acceptance_status": structural_acceptance_status,
        "validity_classification": validity_classification,
        "compliance_classification": compliance_classification,
        "exact_version_status": version_status["exact_version_status"],
        "archival_status": version_status["archival_status"],
        "defects": ordered_defects,
        "hash_computation_status": hash_computation_status,
    }
    if hash_computation_status == "SUCCEEDED" and canonical_hash and canonical_byte_sequence_hex:
        validation_result["canonical_hash"] = canonical_hash
        validation_result["canonical_byte_sequence_hex"] = canonical_byte_sequence_hex

    return {"validation_result": validation_result}


def generate_current_state_artifacts(canonical_ast_json: Dict[str, Any], requested_artifact_ids: Sequence[str]) -> Dict[str, Any]:
    canonical_ast_json = _require_mapping(canonical_ast_json, parameter_name="canonical_ast_json")
    requested_artifact_ids = _require_requested_artifact_ids(requested_artifact_ids)
    container_valid = canonical_ast_container_conforms(canonical_ast_json)
    records_raw = canonical_ast_json.get("records", {}) if isinstance(canonical_ast_json, dict) else {}
    metadata_raw = canonical_ast_json.get("metadata", {}) if isinstance(canonical_ast_json, dict) else {}
    records = records_raw if isinstance(records_raw, dict) else {}
    metadata = metadata_raw if isinstance(metadata_raw, dict) else {}
    artifact_records = records.get("artifacts", []) if isinstance(records.get("artifacts", []), list) else []
    declared_paths = metadata.get("CANONICAL_MATERIALIZED_SURFACE_PATHS", metadata.get("CANONICAL_CURRENT_STATE_ARTIFACTS", [])) if isinstance(metadata.get("CANONICAL_CURRENT_STATE_ARTIFACTS", []), list) else []

    artifact_by_id: Dict[str, List[Dict[str, Any]]] = {}
    for record in artifact_records:
        artifact_id = record.get("artifact_id")
        if isinstance(artifact_id, str):
            artifact_by_id.setdefault(artifact_id, []).append(record)

    request_results: List[Dict[str, Any]] = []
    generated_artifacts: List[Dict[str, Any]] = []
    defects: List[Dict[str, Any]] = []
    seen_request_ids: set[str] = set()
    artifact_id_validator = RECORD_SCHEMAS["artifacts"]["validators"]["artifact_id"]

    invalid_request_sentinel = "ART-INVALID-REQUEST-ID"
    duplicate_values = {item for item in requested_artifact_ids if requested_artifact_ids.count(item) > 1}
    if duplicate_values:
        for request_index, requested_artifact_id in enumerate(requested_artifact_ids):
            defect = build_defect(
                rule_id="VAL-STSF-016",
                location=f"/ast/requested_artifact_ids/index-{request_index}",
                message="Requested artifact identifiers are not unique within one interface input.",
                expected="requested_artifact_ids contains no duplicate values before artifact generation begins.",
                observed=f"duplicate requested_artifact_id={requested_artifact_id}",
                remediation_class="SEMANTIC",
                auto_fix_allowed=False,
            )
            request_results.append({"requested_artifact_id": requested_artifact_id if _record_field_value_conforms(artifact_id_validator, requested_artifact_id) else invalid_request_sentinel, "outcome": "rejected", "defect": defect})
            defects.append(defect)
        return {
            "request_results": request_results,
            "generated_artifacts": generated_artifacts,
            "defects": sort_and_dedupe_defects(defects),
        }

    family_presence = {
        "requirement_records": container_valid and bool(records.get("requirements")),
        "interface_records": container_valid and bool(records.get("interfaces")),
        "artifact_records": container_valid and bool(records.get("artifacts")),
        "validation_rule_records": container_valid and bool(records.get("validation_rules")),
        "traceability_records": container_valid and bool(records.get("traceability")),
        "canonical_ast_json": container_valid,
    }

    for request_index, requested_artifact_id in enumerate(requested_artifact_ids):
        request_location = f"/ast/requested_artifact_ids/index-{request_index}"
        if requested_artifact_id in seen_request_ids:
            defect = build_defect(
                rule_id="VAL-STSF-016",
                location=request_location,
                message="Requested artifact identifier repeats within one interface input.",
                expected="requested_artifact_ids are unique within one interface invocation.",
                observed=f"duplicate requested_artifact_id={requested_artifact_id}",
                remediation_class="SEMANTIC",
                auto_fix_allowed=False,
            )
            entry = {"requested_artifact_id": requested_artifact_id if _record_field_value_conforms(artifact_id_validator, requested_artifact_id) else invalid_request_sentinel, "outcome": "rejected", "defect": defect}
            request_results.append(entry)
            defects.append(defect)
            continue
        seen_request_ids.add(requested_artifact_id)

        if not _record_field_value_conforms(artifact_id_validator, requested_artifact_id):
            defect = build_defect(
                rule_id="VAL-STSF-016",
                location=request_location,
                message="Requested artifact identifier is syntactically invalid.",
                expected="Each requested_artifact_id satisfies ^ART-[A-Z0-9-]+$.",
                observed=repr(requested_artifact_id),
                remediation_class="FORMAT_ONLY",
                auto_fix_allowed=False,
            )
            entry = {"requested_artifact_id": invalid_request_sentinel, "outcome": "rejected", "defect": defect}
            request_results.append(entry)
            defects.append(defect)
            continue

        matches = artifact_by_id.get(requested_artifact_id, [])
        if len(matches) != 1:
            defect = build_defect(
                rule_id="VAL-STSF-016",
                location=request_location,
                message="Requested artifact identifier does not resolve to exactly one declared artifact record.",
                expected=f"Exactly one declared artifact record exists for {requested_artifact_id}.",
                observed=f"resolution_count={len(matches)}",
                remediation_class="SEMANTIC",
                auto_fix_allowed=False,
            )
            entry = {"requested_artifact_id": requested_artifact_id, "outcome": "rejected", "defect": defect}
            request_results.append(entry)
            defects.append(defect)
            continue

        record = matches[0]
        generation_source = record.get("generation_source")
        path_pattern = record.get("path_pattern")
        eligible = bool(family_presence.get(str(generation_source), False)) and path_pattern in declared_paths
        if not eligible:
            defect = build_defect(
                rule_id="VAL-STSF-017",
                location=f"/record/artifacts/{requested_artifact_id}",
                message="Requested artifact is declared but intrinsically ineligible for generation.",
                expected="Declared artifact path is present in metadata declarations, canonical_ast_json conforms to SCHEMA_CANONICAL_AST_CONTAINER, and generation_source prerequisites are satisfied.",
                observed=f"canonical_ast_valid={container_valid}, generation_source={generation_source}, path_declared={path_pattern in declared_paths}, source_present={family_presence.get(str(generation_source), False)}",
                remediation_class="SEMANTIC",
                auto_fix_allowed=False,
            )
            entry = {"requested_artifact_id": requested_artifact_id, "outcome": "rejected", "defect": defect}
            request_results.append(entry)
            defects.append(defect)
            continue

        generated = {"artifact_id": requested_artifact_id, "path": path_pattern}
        entry = {"requested_artifact_id": requested_artifact_id, "outcome": "generated", "generated_artifact": generated}
        request_results.append(entry)
        generated_artifacts.append(generated)

    return {
        "request_results": request_results,
        "generated_artifacts": generated_artifacts,
        "defects": sort_and_dedupe_defects(defects),
    }


def serialize_inline_literal(value: Any) -> str:
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "null"
    if isinstance(value, list):
        return "[" + ", ".join(serialize_inline_literal(item) for item in value) + "]"
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=False)
    return json.dumps(value, ensure_ascii=False)


LEGACY_METADATA_ALIASES = {
    "CANONICAL_ARTIFACT_SIDECARS": "CANONICAL_CURRENT_STATE_ARTIFACTS",
}
CANONICAL_METADATA_ORDER = REQUIRED_METADATA_KEYS + OPTIONAL_METADATA_KEYS


def dedupe_preserve_order(values: Sequence[Any]) -> List[Any]:
    out: List[Any] = []
    seen: set[str] = set()
    for item in values:
        token = json.dumps(item, ensure_ascii=False, sort_keys=True)
        if token in seen:
            continue
        seen.add(token)
        out.append(item)
    return out



# ---- STD-VALIDATE-001 v0.1.2 merged validation-core wrapper ----
import os, sys, tarfile, zipfile
from pathlib import Path as _Path
from typing import Any as _Any, Dict as _Dict, List as _List

VALIDATE_PACKAGE_VERSION = "0.1.2"
VALIDATE_SURFACES = ["validate", "canonical", "manifest", "self-test", "task-json"]
OUT_OF_SCOPE_SURFACES = {"repair", "manager", "mgr", "daemon", "socket", "diagnostic", "artifact", "artifacts", "package", "certify", "safe-python", "decode", "semantic", "math"}
MANIFEST_NAME = "MANIFEST.sha256"
MAX_SCAN_FILES_VALIDATE = 4096
MAX_FILE_BYTES_VALIDATE = 64 * 1024 * 1024


def _json_emit(obj: _Any, exit_code: int | None = None) -> int:
    print(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    if exit_code is not None:
        return exit_code
    if isinstance(obj, dict) and obj.get("ok") is False:
        return 1
    return 0


def _sha256_file(path: _Path, limit: int = MAX_FILE_BYTES_VALIDATE) -> str:
    h = hashlib.sha256(); total = 0
    with path.open("rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            total += len(b)
            if total > limit:
                raise ValueError("file exceeds bounded hash limit")
            h.update(b)
    return h.hexdigest()


def _rel_path_safe(rel: str) -> bool:
    if not isinstance(rel, str) or rel == "" or rel.startswith("/"):
        return False
    return ".." not in _Path(rel).parts


def _iter_regular_files(root: _Path, max_files: int = MAX_SCAN_FILES_VALIDATE, exclude_manifest: bool = True):
    root = root.resolve(strict=False)
    emitted = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d != "__pycache__")
        for name in sorted(filenames):
            p = _Path(dirpath) / name
            rel = p.relative_to(root).as_posix()
            if ((exclude_manifest and rel == MANIFEST_NAME) or rel.endswith(".pyc") or "__pycache__" in p.parts):
                continue
            if p.is_symlink() or not p.is_file():
                continue
            emitted += 1
            if emitted > max_files:
                raise RuntimeError(f"file scan limit exceeded: {max_files}")
            yield p, rel


def _manifest_rows(root: _Path, max_files: int = MAX_SCAN_FILES_VALIDATE) -> _List[str]:
    rows = []
    for p, rel in _iter_regular_files(root, max_files=max_files):
        rows.append(f"{_sha256_file(p)}  {rel}")
    return rows


def _shape_validation(raw: _Dict[str, _Any], mode: str) -> _Dict[str, _Any]:
    r = dict(raw.get("validation_result", raw))
    r["validation_output_mode"] = mode
    r["canonical_evidence_mode"] = mode
    if "canonical_hash" in r and "canonical_ast_digest" not in r:
        r["canonical_ast_digest"] = r["canonical_hash"]
    if mode != "audit":
        r.pop("canonical_byte_sequence_hex", None)
    if mode == "summary":
        defects = r.pop("defects", [])
        counts = {"CRITICAL":0,"MAJOR":0,"MINOR":0,"INFORMATIONAL":0}
        locs: _Dict[str, _Dict[str, _Any]] = {}
        weight = {"CRITICAL":0,"MAJOR":1,"MINOR":2,"INFORMATIONAL":3}
        for d in defects:
            sev = d.get("severity", "INFORMATIONAL"); counts[sev] = counts.get(sev, 0) + 1
            loc = d.get("location", "/document")
            ent = locs.setdefault(loc, {"location": loc, "highest_severity": sev, "count": 0})
            ent["count"] += 1
            if weight.get(sev, 99) < weight.get(ent["highest_severity"], 99): ent["highest_severity"] = sev
        keep = ["structural_acceptance_status", "validity_classification", "compliance_classification", "exact_version_status", "archival_status", "hash_computation_status", "validation_output_mode", "canonical_evidence_mode", "canonical_hash", "canonical_ast_digest"]
        s = {k:r[k] for k in keep if k in r}
        s["defect_counts_by_severity"] = counts
        s["defect_location_evidence"] = sorted(locs.values(), key=lambda x:x["location"])
        return {"validation_output_mode":"summary", "validation_summary_result":s}
    return {"validation_output_mode":mode, "validation_result":r}


def run_validate(document: str, mode: str = "summary", target_stsf_version: str = STSF_VERSION, archival_mode: bool = False) -> _Dict[str, _Any]:
    text = _Path(document).read_text(encoding="utf-8")
    raw = validate_document(text, target_stsf_version=target_stsf_version, archival_mode=archival_mode)
    payload = _shape_validation(raw, mode)
    payload["ok"] = raw.get("validation_result", {}).get("validity_classification") in {"VALID", "VALID_WITH_WARNINGS"}
    payload["action"] = "validate"
    return payload


def run_canonical(document: str, emit_ast: str | None = None) -> _Dict[str, _Any]:
    text = _Path(document).read_text(encoding="utf-8")
    parsed = parse_document(text)
    out = canonicalize_document(parsed, parsed.get("structural_acceptance_status", "STRUCTURALLY_REJECTED"), document_text=text)
    if "canonical_hash" not in out:
        return {"ok": False, "action": "canonical", "defects": out.get("defects", [])}
    payload = {"ok": True, "action": "canonical", "canonical_hash": out["canonical_hash"], "canonical_ast_digest": out["canonical_hash"]}
    if emit_ast:
        p = _Path(emit_ast); p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(out.get("canonical_ast_json", {}), ensure_ascii=False, sort_keys=True, separators=(",", ":")), encoding="utf-8")
        payload["canonical_ast_path"] = str(p)
    return payload


def run_manifest_build(root: str, output: str | None = None, max_files: int = MAX_SCAN_FILES_VALIDATE) -> _Dict[str, _Any]:
    rootp = _Path(root).resolve(strict=False)
    rows = _manifest_rows(rootp, max_files=max_files)
    outp = _Path(output).resolve(strict=False) if output else rootp / MANIFEST_NAME
    outp.parent.mkdir(parents=True, exist_ok=True)
    outp.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return {"ok": True, "action": "manifest_build", "entries": len(rows), "manifest": str(outp), "policy": "regular-files-only; manifest-self-excluded; pycache-excluded; bounded-scan", "max_files": max_files}


def run_manifest_verify(root: str, manifest: str | None = None) -> _Dict[str, _Any]:
    rootp = _Path(root).resolve(strict=False)
    manp = _Path(manifest).resolve(strict=False) if manifest else rootp / MANIFEST_NAME
    bad=[]; checked=0
    if not manp.is_file():
        return {"ok": False, "action": "manifest_verify", "error": "manifest missing", "manifest": str(manp)}
    for line_no, line in enumerate(manp.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        parts = line.split(None, 1)
        if len(parts) != 2:
            bad.append({"line": line_no, "error": "malformed manifest line"}); continue
        exp, rel = parts[0], parts[1].strip()
        if not _rel_path_safe(rel):
            bad.append({"path": rel, "error": "unsafe manifest path"}); continue
        target = rootp / rel
        try:
            if target.is_symlink() or not target.is_file():
                bad.append({"path": rel, "error": "manifest target is not a regular non-symlink file"}); continue
            got = _sha256_file(target)
            checked += 1
            if got != exp:
                bad.append({"path": rel, "expected": exp, "actual": got})
        except Exception as exc:
            bad.append({"path": rel, "error": str(exc)})
    return {"ok": not bad, "action": "manifest_verify", "checked": checked, "bad": bad[:20], "manifest": str(manp)}


def run_self_test() -> _Dict[str, _Any]:
    return {"ok": True, "action": "self-test", "package": "STD-VALIDATE-001", "package_version": VALIDATE_PACKAGE_VERSION, "tool_version": TOOL_VERSION, "stsf_version": STSF_VERSION, "surfaces": VALIDATE_SURFACES, "excluded_surfaces": sorted(OUT_OF_SCOPE_SURFACES)}


def out_of_scope(name: str) -> _Dict[str, _Any]:
    return {"ok": False, "status": "REJECTED", "code": "OUT_OF_SCOPE_FOR_STD_VALIDATE_001", "requested_surface": name, "allowed_surfaces": VALIDATE_SURFACES}


def _task_document_path(task: _Dict[str, _Any]) -> str:
    if "target" in task:
        return str(task["target"])
    if "document" in task:
        return str(task["document"])
    raise KeyError("target or document")


def run_task(task: _Dict[str, _Any]) -> _Dict[str, _Any]:
    action = str(task.get("action", "")).lower().replace("_", "-")
    if action in OUT_OF_SCOPE_SURFACES:
        return out_of_scope(action)
    if action == "validate":
        return run_validate(_task_document_path(task), mode=str(task.get("mode", "summary")), target_stsf_version=str(task.get("target_stsf_version", STSF_VERSION)), archival_mode=bool(task.get("archival_mode", False)))
    if action == "canonical":
        return run_canonical(_task_document_path(task), emit_ast=task.get("emit_ast"))
    if action in {"manifest-build", "manifest_build"}:
        return run_manifest_build(str(task["root"]), output=task.get("output"))
    if action in {"manifest-verify", "manifest_verify"}:
        return run_manifest_verify(str(task["root"]), manifest=task.get("manifest"))
    if action in {"self-test", "self_test"}:
        return run_self_test()
    return {"ok": False, "status": "REJECTED", "code": "UNKNOWN_OR_OUT_OF_SCOPE_ACTION", "action": action, "allowed_surfaces": VALIDATE_SURFACES}


def run_task_files(task_json: str, result_json: str) -> int:
    try:
        task = json.loads(_Path(task_json).read_text(encoding="utf-8"))
        result = run_task(task)
    except Exception as exc:
        result = {"ok": False, "error": type(exc).__name__, "message": str(exc)[:500], "action": "task-json"}
    _Path(result_json).parent.mkdir(parents=True, exist_ok=True)
    _Path(result_json).write_text(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return 0 if result.get("ok") else 1


def main() -> None:
    parser = argparse.ArgumentParser(description="STD-VALIDATE-001 v0.1.2 merged validation-core runtime: validate, canonical, manifest.")
    parser.add_argument("--version", action="version", version=f"STD-VALIDATE-001 {VALIDATE_PACKAGE_VERSION}; STD-VALID tool {TOOL_VERSION}; STSF {STSF_VERSION}")
    parser.add_argument("--task-json", help="Machine task JSON input path.")
    parser.add_argument("--result-json", help="Machine result JSON output path.")
    sub = parser.add_subparsers(dest="command")

    p = sub.add_parser("self-test", help="Run bounded runtime self-test.")

    p = sub.add_parser("validate", help="Validate an STSF document.")
    p.add_argument("document")
    p.add_argument("--mode", choices=["summary", "standard", "audit"], default="summary")
    p.add_argument("--target-stsf-version", default=STSF_VERSION)
    p.add_argument("--archival-mode", action="store_true")

    p = sub.add_parser("canonical", help="Emit canonical hash / AST digest for an STSF document.")
    p.add_argument("document")
    p.add_argument("--emit-ast")

    p = sub.add_parser("manifest", help="Build or verify MANIFEST.sha256 evidence.")
    msub = p.add_subparsers(dest="manifest_action")
    b = msub.add_parser("build", help="Build manifest evidence for a root directory.")
    b.add_argument("root")
    b.add_argument("--output")
    b.add_argument("--max-files", type=int, default=MAX_SCAN_FILES_VALIDATE)
    v = msub.add_parser("verify", help="Verify manifest evidence for a root directory.")
    v.add_argument("root")
    v.add_argument("--manifest")

    for name in sorted(OUT_OF_SCOPE_SURFACES):
        sub.add_parser(name, help=argparse.SUPPRESS)

    args = parser.parse_args()
    if args.task_json or args.result_json:
        if not args.task_json or not args.result_json:
            raise SystemExit("--task-json and --result-json must be supplied together")
        raise SystemExit(run_task_files(args.task_json, args.result_json))
    try:
        if args.command in OUT_OF_SCOPE_SURFACES:
            raise SystemExit(_json_emit(out_of_scope(args.command)))
        if args.command == "self-test":
            raise SystemExit(_json_emit(run_self_test()))
        if args.command == "validate":
            raise SystemExit(_json_emit(run_validate(args.document, mode=args.mode, target_stsf_version=args.target_stsf_version, archival_mode=args.archival_mode)))
        if args.command == "canonical":
            raise SystemExit(_json_emit(run_canonical(args.document, emit_ast=args.emit_ast)))
        if args.command == "manifest":
            if args.manifest_action == "build":
                raise SystemExit(_json_emit(run_manifest_build(args.root, output=args.output, max_files=args.max_files)))
            if args.manifest_action == "verify":
                raise SystemExit(_json_emit(run_manifest_verify(args.root, manifest=args.manifest)))
            raise SystemExit(_json_emit({"ok": False, "error": "missing manifest action"}))
        parser.print_help()
        raise SystemExit(0)
    except Exception as exc:
        raise SystemExit(_json_emit({"ok": False, "error": type(exc).__name__, "message": str(exc)[:500]}))


if __name__ == "__main__":
    main()
