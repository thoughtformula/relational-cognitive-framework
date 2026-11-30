"""Schema-aware RCF 0.2/0.3 bundle validation, without third-party dependencies.

Validating a record does not establish truth, authority or safe execution.
This module deliberately reports such claims as *unverified* instead.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import json
import math
from pathlib import Path
import re
from typing import Any


class BundleSyntaxError(ValueError):
    """Malformed JSON or duplicate object keys."""


def _object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise BundleSyntaxError(f"duplicate JSON object key {key!r}")
        result[key] = value
    return result


def _nonfinite(value: str) -> None:
    raise BundleSyntaxError(f"nonfinite JSON number {value}")


def load_bundle(source: str | Path) -> Any:
    """Load strict JSON; duplicate keys and NaN/Infinity are invalid."""
    return json.loads(Path(source).read_text(encoding="utf-8"), object_pairs_hook=_object, parse_constant=_nonfinite)


@dataclass(frozen=True)
class Finding:
    kind: str  # invalid, unsupported, unverified
    path: str
    message: str


@dataclass(frozen=True)
class Report:
    findings: tuple[Finding, ...]

    @property
    def status(self) -> str:
        for status in ("invalid", "unsupported", "unverified"):
            if any(f.kind == status for f in self.findings):
                return status
        return "valid"

    @property
    def accepted(self) -> bool:
        return self.status in {"valid", "unverified"}

    def to_dict(self) -> dict[str, Any]:
        return {"status": self.status, "accepted": self.accepted,
                "findings": [vars(f) for f in self.findings]}


# Each contract is (required, optional). Primitive field grammar is intentionally small.
# 'refs' is an array of IDs; 'ref' is a single ID; specialized objects are checked below.
CONTRACTS: dict[str, tuple[dict[str, str], dict[str, str]]] = {
    "entity": ({"kind": "str"}, {"name": "str", "persistence_criterion": "str"}),
    "environment": ({"kind": "str"}, {"entity_id": "ref", "parent_ids": "refs", "boundary": "str"}),
    "agent": ({"entity_id": "ref", "agency_kind": "enum:reactive|adaptive|cognitive|collective", "regulation": "str"}, {"capability_ids": "refs"}),
    "relationship": ({"kind": "str", "environment_id": "ref", "participants": "participants", "directed": "bool"}, {"attributes": "object", "valid_during": "interval", "supersedes": "ref"}),
    "state": ({"subject_id": "ref", "environment_id": "ref", "properties": "object", "recorded_at": "instant"}, {"valid_during": "interval", "supersedes": "ref"}),
    "event": ({"environment_id": "ref", "kind": "str", "participant_ids": "refs", "recorded_at": "instant"}, {"occurred_at": "instant", "prior_state_ids": "refs", "result_state_ids": "refs"}),
    "proposition": ({"predicate": "str", "arguments": "terms", "polarity": "enum:positive|negative"}, {"environment_id": "ref", "valid_during": "interval"}),
    "observation": ({"observer_id": "ref", "environment_id": "ref", "method": "str", "data": "value", "recorded_at": "instant"}, {"observed_at": "instant", "source_id": "ref"}),
    "claim": ({"proposition_id": "ref", "source_id": "ref", "acquisition": "enum:observed|reported|recalled|inferred|predicted", "lifecycle": "enum:active|retracted", "recorded_at": "instant"}, {"basis_ids": "refs", "supersedes": "ref"}),
    "evidence": ({"proposition_id": "ref", "basis_ids": "refs", "relation": "enum:supports|contradicts|undercuts", "source_id": "ref", "recorded_at": "instant"}, {"confidence": "confidence", "scope": "str"}),
    "belief": ({"agent_id": "ref", "proposition_id": "ref", "stance": "enum:accepts|rejects|suspends", "confidence": "confidence", "evidence_ids": "refs", "recorded_at": "instant"}, {"supersedes": "ref"}),
    "inference": ({"agent_id": "ref", "premise_ids": "refs", "conclusion_id": "ref", "method": "str", "recorded_at": "instant"}, {}),
    "belief_revision": ({"agent_id": "ref", "prior_belief_id": "ref", "result_belief_id": "ref", "trigger_ids": "refs", "method": "str", "recorded_at": "instant"}, {}),
    "value": ({"holder_id": "ref", "kind": "enum:instrumental|intrinsic|experiential|relational|epistemic|ecological", "description": "str", "scope": "str", "mode": "enum:descriptive|normative", "recorded_at": "instant"}, {"supersedes": "ref"}),
    "preference": ({"holder_id": "ref", "preferred_id": "ref", "alternative_id": "ref", "value_ids": "refs", "recorded_at": "instant"}, {}),
    "commitment": ({"holder_id": "ref", "value_id": "ref", "revision_authority_id": "ref", "recorded_at": "instant"}, {"supersedes": "ref", "valid_during": "interval"}),
    "constraint": ({"holder_id": "ref", "condition_id": "ref", "mode": "enum:required|prohibited", "strength": "enum:hard|soft", "recorded_at": "instant"}, {"valid_during": "interval", "authority_id": "ref"}),
    "valuation": ({"evaluator_id": "ref", "subject_id": "ref", "value_id": "ref", "judgment": "enum:favorable|unfavorable|neutral|unknown", "recorded_at": "instant"}, {"stakeholder_ids": "refs", "belief_ids": "refs", "confidence": "confidence", "rationale": "str"}),
    "value_conflict": ({"valuation_ids": "refs", "alternative_ids": "refs", "status": "enum:unresolved|resolved|deferred", "recorded_at": "instant"}, {"resolution": "str", "authority_id": "ref", "supersedes": "ref"}),
    "capability": ({"agent_id": "ref", "kind": "str", "description": "str"}, {"parameter_contract": "object"}),
    "permission": ({"grantor_id": "ref", "grantee_id": "ref", "capability_id": "ref", "environment_id": "ref", "target_ids": "refs", "effect": "enum:allow|deny", "valid_during": "interval", "recorded_at": "instant"}, {"supersedes": "ref"}),
    "goal": ({"agent_id": "ref", "condition_id": "ref", "recorded_at": "instant"}, {"value_ids": "refs"}),
    "action": ({"actor_id": "ref", "capability_id": "ref", "environment_id": "ref", "target_ids": "refs", "parameters": "object", "recorded_at": "instant"}, {"goal_ids": "refs", "precondition_ids": "refs", "expected_effect_ids": "refs", "permission_ids": "refs", "reversibility": "enum:reversible|irreversible|unknown"}),
    "plan": ({"agent_id": "ref", "goal_ids": "refs", "action_ids": "refs", "dependencies": "dependencies", "recorded_at": "instant"}, {"stop_condition_ids": "refs"}),
    "action_event": ({"action_id": "ref", "status": "enum:proposed|approved|executing|completed|failed|cancelled|verified", "recorded_at": "instant"}, {"event_id": "ref", "reason": "str"}),
    "outcome": ({"action_id": "ref", "execution": "enum:completed|failed|unknown", "goal_result": "enum:achieved|not_achieved|unknown", "observation_ids": "refs", "recorded_at": "instant"}, {"unexpected_effect_ids": "refs", "goal_ids": "refs"}),
    "cognitive_operation": ({"agent_id": "ref", "orientations": "strings", "strategy": "str", "input_ids": "refs", "output_ids": "refs", "recorded_at": "instant"}, {"evidence_ids": "refs", "limitations": "strings", "confidence": "confidence", "parent_operation_ids": "refs"}),
}
DYNAMIC: dict[str, tuple[dict[str, str], dict[str, str]]] = {
    "decision_context": ({"agent_id": "ref", "environment_id": "ref", "state_ids": "refs", "belief_ids": "refs", "valuation_ids": "refs", "constraint_ids": "refs", "permission_ids": "refs", "recorded_at": "instant"}, {"world_revision": "str"}),
    "strategy_run": ({"operation_id": "ref", "context_id": "ref", "status": "enum:completed|failed|abstained", "started_at": "instant", "recorded_at": "instant"}, {"error": "str"}),
    "deliberation": ({"agent_id": "ref", "context_id": "ref", "goal_ids": "refs", "candidate_action_ids": "refs", "valuation_ids": "refs", "constraint_ids": "refs", "decision": "enum:selected|abstained|deferred", "recorded_at": "instant"}, {"selected_action_id": "ref", "rationale": "str", "unresolved_ids": "refs"}),
    "transition_request": ({"action_id": "ref", "context_id": "ref", "expected_state_ids": "refs", "permission_ids": "refs", "recorded_at": "instant"}, {"idempotency_key": "str"}),
    "transition_result": ({"issuer_id": "ref", "request_id": "ref", "status": "enum:applied|rejected|unknown", "prior_state_ids": "refs", "result_state_ids": "refs", "event_ids": "refs", "recorded_at": "instant"}, {"world_revision": "str", "reason": "str"}),
    "feedback": ({"action_id": "ref", "result_id": "ref", "predicted_effect_ids": "refs", "observation_ids": "refs", "assessment": "enum:matches|mismatch|undetermined", "recorded_at": "instant"}, {"belief_revision_ids": "refs", "notes": "str"}),
    "ordering_edge": ({"before_id": "ref", "after_id": "ref", "kind": "enum:program_order|dependency|serialization|communication", "recorded_at": "instant"}, {}),
}

# References not listed here still receive strict string/list checks in CONTRACTS.
REFS: dict[str, dict[str, set[str]]] = {
    "environment": {"entity_id": {"entity"}, "parent_ids": {"environment"}},
    "agent": {"entity_id": {"entity"}, "capability_ids": {"capability"}},
    "relationship": {"environment_id": {"environment"}, "supersedes": {"relationship"}},
    "state": {"subject_id": {"entity", "relationship"}, "environment_id": {"environment"}, "supersedes": {"state"}},
    "event": {"environment_id": {"environment"}, "participant_ids": {"entity"}, "prior_state_ids": {"state"}, "result_state_ids": {"state"}},
    "proposition": {"environment_id": {"environment"}},
    "observation": {"observer_id": {"agent"}, "environment_id": {"environment"}, "source_id": {"entity", "agent"}},
    "claim": {"proposition_id": {"proposition"}, "source_id": {"entity", "agent"}, "basis_ids": {"observation", "claim", "evidence", "inference"}, "supersedes": {"claim"}},
    "evidence": {"proposition_id": {"proposition"}, "basis_ids": {"observation", "claim", "evidence", "inference"}, "source_id": {"entity", "agent"}},
    "belief": {"agent_id": {"agent"}, "proposition_id": {"proposition"}, "evidence_ids": {"evidence"}, "supersedes": {"belief"}},
    "inference": {"agent_id": {"agent"}, "premise_ids": {"proposition", "observation", "claim", "belief"}, "conclusion_id": {"proposition"}},
    "belief_revision": {"agent_id": {"agent"}, "prior_belief_id": {"belief"}, "result_belief_id": {"belief"}, "trigger_ids": set(CONTRACTS) | set(DYNAMIC)},
    "value": {"holder_id": {"entity", "agent"}, "supersedes": {"value"}},
    "preference": {"holder_id": {"entity", "agent"}, "value_ids": {"value"}},
    "commitment": {"holder_id": {"entity", "agent"}, "value_id": {"value"}, "revision_authority_id": {"entity", "agent"}, "supersedes": {"commitment"}},
    "constraint": {"holder_id": {"entity", "agent"}, "condition_id": {"proposition"}, "authority_id": {"entity", "agent"}},
    "valuation": {"evaluator_id": {"entity", "agent"}, "subject_id": {"entity", "relationship", "proposition", "goal", "plan", "action"}, "value_id": {"value"}, "stakeholder_ids": {"entity", "agent"}, "belief_ids": {"belief"}},
    "value_conflict": {"valuation_ids": {"valuation"}, "alternative_ids": {"entity", "relationship", "proposition", "goal", "plan", "action"}, "authority_id": {"entity", "agent"}, "supersedes": {"value_conflict"}},
    "capability": {"agent_id": {"agent"}},
    "permission": {"grantor_id": {"entity", "agent"}, "grantee_id": {"agent"}, "capability_id": {"capability"}, "environment_id": {"environment"}, "target_ids": {"entity", "relationship"}, "supersedes": {"permission"}},
    "goal": {"agent_id": {"agent"}, "condition_id": {"proposition"}, "value_ids": {"value"}},
    "action": {"actor_id": {"agent"}, "capability_id": {"capability"}, "environment_id": {"environment"}, "target_ids": {"entity", "relationship"}, "goal_ids": {"goal"}, "precondition_ids": {"proposition"}, "expected_effect_ids": {"proposition"}, "permission_ids": {"permission"}},
    "plan": {"agent_id": {"agent"}, "goal_ids": {"goal"}, "action_ids": {"action"}, "stop_condition_ids": {"proposition"}},
    "action_event": {"action_id": {"action"}, "event_id": {"event"}},
    "outcome": {"action_id": {"action"}, "observation_ids": {"observation"}, "unexpected_effect_ids": {"event"}, "goal_ids": {"goal"}},
    "cognitive_operation": {"agent_id": {"agent"}, "evidence_ids": {"evidence"}, "parent_operation_ids": {"cognitive_operation"}},
    "decision_context": {"agent_id": {"agent"}, "environment_id": {"environment"}, "state_ids": {"state"}, "belief_ids": {"belief"}, "valuation_ids": {"valuation"}, "constraint_ids": {"constraint"}, "permission_ids": {"permission"}},
    "strategy_run": {"operation_id": {"cognitive_operation"}, "context_id": {"decision_context"}},
    "deliberation": {"agent_id": {"agent"}, "context_id": {"decision_context"}, "goal_ids": {"goal"}, "candidate_action_ids": {"action"}, "valuation_ids": {"valuation"}, "constraint_ids": {"constraint"}, "selected_action_id": {"action"}, "unresolved_ids": {"value_conflict"}},
    "transition_request": {"action_id": {"action"}, "context_id": {"decision_context"}, "expected_state_ids": {"state"}, "permission_ids": {"permission"}},
    "transition_result": {"issuer_id": {"entity", "agent"}, "request_id": {"transition_request"}, "prior_state_ids": {"state"}, "result_state_ids": {"state"}, "event_ids": {"event"}},
    "feedback": {"action_id": {"action"}, "result_id": {"transition_result"}, "predicted_effect_ids": {"proposition"}, "observation_ids": {"observation"}, "belief_revision_ids": {"belief_revision"}},
    "ordering_edge": {"before_id": {"action_event", "strategy_run", "transition_request", "transition_result", "feedback"}, "after_id": {"action_event", "strategy_run", "transition_request", "transition_result", "feedback"}},
}

_INSTANT = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z$")
_EXTENSION = re.compile(r"^x-[a-z0-9][a-z0-9-]*-[a-z][a-z0-9-]*$")
_ORIENTATIONS = {"Ni", "Ne", "Ti", "Te", "Fi", "Fe", "Si", "Se"}


def _json_value(value: Any) -> bool:
    if value is None or isinstance(value, (str, bool, int)):
        return True
    if isinstance(value, float):
        return math.isfinite(value)
    if isinstance(value, list):
        return all(_json_value(v) for v in value)
    if isinstance(value, dict):
        return all(isinstance(k, str) and _json_value(v) for k, v in value.items())
    return False


def _date(value: Any) -> datetime | None:
    if not isinstance(value, str) or not _INSTANT.fullmatch(value):
        return None
    try:
        return datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError:
        return None


def _valid(value: Any, spec: str) -> bool:
    if spec == "value":
        return _json_value(value)
    if spec == "str":
        return isinstance(value, str)
    if spec == "ref":
        return isinstance(value, str) and bool(value)
    if spec == "bool":
        return type(value) is bool
    if spec == "object":
        return isinstance(value, dict) and _json_value(value)
    if spec == "instant":
        return _date(value) is not None
    if spec == "refs":
        return isinstance(value, list) and all(_valid(x, "ref") for x in value)
    if spec == "strings":
        return isinstance(value, list) and all(isinstance(x, str) for x in value)
    if spec.startswith("enum:"):
        return isinstance(value, str) and value in spec[5:].split("|")
    if spec == "interval":
        if not isinstance(value, dict) or set(value) != {"start", "end"}:
            return False
        start, end = value["start"], value["end"]
        if (start is not None and _date(start) is None) or (end is not None and _date(end) is None):
            return False
        return start is None or end is None or _date(start) < _date(end)
    if spec == "confidence":
        if not isinstance(value, dict):
            return False
        kind = value.get("kind")
        if kind == "unknown":
            return set(value) == {"kind"}
        if kind == "ordinal":
            return set(value) == {"kind", "value"} and isinstance(value["value"], str) and value["value"] in {"low", "medium", "high"}
        if kind == "probability":
            return (set(value) == {"kind", "value", "calibration"} and
                    type(value["value"]) in (int, float) and 0 <= value["value"] <= 1 and
                    isinstance(value["calibration"], str) and bool(value["calibration"]))
        return False
    if spec == "terms":
        return (isinstance(value, list) and all(isinstance(x, dict) and
                ((set(x) == {"kind", "id"} and x["kind"] == "ref" and _valid(x["id"], "ref")) or
                 (set(x) == {"kind", "value"} and x["kind"] == "literal") or
                 (set(x) == {"kind", "value"} and x["kind"] == "symbol" and isinstance(x["value"], str)))
                for x in value))
    if spec == "participants":
        return isinstance(value, list) and all(isinstance(x, dict) and set(x) == {"entity_id", "role"} and
                _valid(x["entity_id"], "ref") and isinstance(x["role"], str) and bool(x["role"]) for x in value)
    if spec == "dependencies":
        return isinstance(value, list) and all(isinstance(x, dict) and set(x) == {"before_id", "after_id"} and
                _valid(x["before_id"], "ref") and _valid(x["after_id"], "ref") for x in value)
    raise AssertionError(f"unknown type spec {spec}")


def _cycle(graph: dict[str, list[str]]) -> bool:
    pending, complete = set(), set()
    def visit(n: str) -> bool:
        if n in pending:
            return True
        if n in complete:
            return False
        pending.add(n)
        if any(visit(m) for m in graph.get(n, ())):
            return True
        pending.remove(n)
        complete.add(n)
        return False
    return any(visit(n) for n in graph)


def validate_bundle(bundle: Any, *, include_legacy_dynamics: bool = True) -> Report:
    findings: list[Finding] = []
    def flag(kind: str, path: str, msg: str) -> None:
        findings.append(Finding(kind, path, msg))
    if not isinstance(bundle, dict):
        return Report((Finding("invalid", "bundle", "must be an object"),))
    if set(bundle) - {"rcf_version", "namespace", "records", "external_refs"}:
        flag("invalid", "bundle", "unknown bundle fields")
    version = bundle.get("rcf_version")
    if version not in {"0.2.0", "0.3.0"}:
        flag("unsupported", "bundle.rcf_version", f"unsupported version {version!r}")
        return Report(tuple(findings))
    if not isinstance(bundle.get("namespace"), str) or not bundle["namespace"]:
        flag("invalid", "bundle.namespace", "must be a nonempty string")
    if not _json_value(bundle):
        flag("invalid", "bundle", "non-JSON or nonfinite value")
    records = bundle.get("records")
    if not isinstance(records, list):
        flag("invalid", "bundle.records", "must be an array")
        return Report(tuple(findings))
    external = bundle.get("external_refs", [])
    if not isinstance(external, list):
        flag("invalid", "bundle.external_refs", "must be an array")
        external = []
    registry: dict[str, dict] = {}
    for i, record in enumerate(records):
        path = f"records[{i}]"
        if not isinstance(record, dict):
            flag("invalid", path, "record must be an object")
            continue
        rid, ty = record.get("id"), record.get("type")
        if not _valid(rid, "ref") or not _valid(ty, "ref"):
            flag("invalid", path, "record id and type must be nonempty strings")
            continue
        if rid in registry:
            flag("invalid", path, f"duplicate ID {rid!r}")
        else:
            registry[rid] = record
    for i, ref in enumerate(external):
        if not isinstance(ref, dict) or set(ref) != {"id", "type"} or not _valid(ref.get("id"), "ref") or not _valid(ref.get("type"), "ref"):
            flag("invalid", f"external_refs[{i}]", "must have nonempty id and type")
        elif ref["id"] in registry:
            flag("invalid", f"external_refs[{i}]", "duplicate local/external ID")
        else:
            registry[ref["id"]] = ref | {"_external": True}
    for record in records:
        if not isinstance(record, dict) or not _valid(record.get("id"), "ref") or not _valid(record.get("type"), "ref"):
            continue
        rid, ty = record["id"], record["type"]
        contract = CONTRACTS.get(ty) or (DYNAMIC.get(ty) if version == "0.3.0" else None)
        if contract is None:
            flag("unsupported", rid, f"record type {ty!r} not supported by format {version}")
            continue
        required, optional = contract
        for key in sorted(set(required) - record.keys()):
            flag("invalid", rid + "." + key, "missing required field")
        for key, value in record.items():
            if key in {"id", "type"}:
                continue
            spec = required.get(key) or optional.get(key)
            if spec is None:
                if not _EXTENSION.fullmatch(key):
                    flag("invalid", rid + "." + key, "unknown field")
            elif not _valid(value, spec):
                flag("invalid", rid + "." + key, f"expected {spec}")
        for key, types in REFS.get(ty, {}).items():
            if key not in record:
                continue
            refs = record[key] if isinstance(record[key], list) else [record[key]]
            for ref in refs:
                if not isinstance(ref, str):
                    continue
                target = registry.get(ref)
                if target is None:
                    flag("invalid", rid + "." + key, f"unresolved reference {ref!r}")
                elif target.get("type") not in types:
                    flag("invalid", rid + "." + key, f"reference {ref!r} has wrong type")
                elif target.get("_external"):
                    flag("unverified", rid + "." + key, f"external reference {ref!r} not inspected")
        # Generic RCF references need resolution even without a specific target class.
        generic_refs = {"cognitive_operation": ["input_ids", "output_ids"],
                        "preference": ["preferred_id", "alternative_id"]}.get(ty, ())
        for field in generic_refs:
            if field not in record:
                continue
            value = record[field]
            refs = value if isinstance(value, list) else [value]
            for ref in refs:
                if not isinstance(ref, str):
                    continue
                target = registry.get(ref)
                if target is None:
                    flag("invalid", rid + "." + field, f"unresolved generic reference {ref!r}")
                elif target.get("_external"):
                    flag("unverified", rid + "." + field, f"external reference {ref!r} not inspected")
        if ty == "proposition" and _valid(record.get("arguments"), "terms"):
            for term in record["arguments"]:
                if term["kind"] == "ref" and term["id"] not in registry:
                    flag("invalid", rid + ".arguments", f"unresolved term {term['id']!r}")
        if ty == "relationship" and _valid(record.get("participants"), "participants"):
            participants = record["participants"]
            if len(participants) < 2 or len({(p['entity_id'], p['role']) for p in participants}) != len(participants):
                flag("invalid", rid, "invalid relationship participation")
            if record.get("directed") is True and not {"source", "target"}.issubset({p["role"] for p in participants}):
                flag("invalid", rid, "directed relationship requires source and target")
            for p in participants:
                if registry.get(p['entity_id'], {}).get('type') != 'entity':
                    flag("invalid", rid, f"participant {p['entity_id']!r} must be entity")
        if ty == "belief" and isinstance(record.get("evidence_ids"), list):
            for eid in record["evidence_ids"]:
                ev = registry.get(eid)
                if ev and ev.get('type') == 'evidence' and ev.get('proposition_id') != record.get('proposition_id'):
                    flag("invalid", rid, "belief evidence about other proposition")
        if ty == "cognitive_operation" and isinstance(record.get("orientations"), list):
            os = record["orientations"]
            if len(os) != len(set(str(x) for x in os)) or any(not isinstance(x, str) or x not in _ORIENTATIONS for x in os):
                flag("invalid", rid, "invalid or duplicate orientation")
        if ty == "capability":
            pass
        if ty == "action":
            cap = registry.get(record.get('capability_id'))
            if cap and cap.get('type') == 'capability' and cap.get('agent_id') != record.get('actor_id'):
                flag('invalid', rid, 'capability owned by other agent')
        if ty == "preference" and record.get('preferred_id') == record.get('alternative_id'):
            flag('invalid', rid, 'preference alternatives identical')
        if ty == "value_conflict" and isinstance(record.get('valuation_ids'), list) and isinstance(record.get('alternative_ids'), list):
            if len(record['valuation_ids']) + len(record['alternative_ids']) < 2:
                flag('invalid', rid, 'value conflict requires multiple inputs')
            if record.get('status') == 'resolved' and not record.get('resolution'):
                flag('invalid', rid, 'resolved conflict requires resolution')
        if ty in {"evidence", "inference"}:
            arr = record.get('basis_ids' if ty == 'evidence' else 'premise_ids')
            if isinstance(arr, list) and not arr:
                flag('invalid', rid, 'evidence/inference basis must be nonempty')
        if ty == "plan" and isinstance(record.get('action_ids'), list):
            for action_id in record['action_ids']:
                action_ref = registry.get(action_id)
                if action_ref and action_ref.get('type') == 'action' and action_ref.get('actor_id') != record.get('agent_id'):
                    flag('invalid', rid, 'plan references other agent action')
        if ty == "outcome" and record.get('goal_result') == 'achieved' and not record.get('observation_ids'):
            flag('invalid', rid, 'achieved outcome without observations')
        if ty == 'cognitive_operation':
            if record.get('id') in record.get('output_ids', ()):
                flag('invalid', rid, 'operation references itself as output')
        if ty == 'observation' and _date(record.get('observed_at')) and _date(record.get('recorded_at')):
            if _date(record['recorded_at']) < _date(record['observed_at']):
                flag('invalid', rid, 'recorded before observed')
        if ty == 'strategy_run' and _date(record.get('started_at')) and _date(record.get('recorded_at')):
            if _date(record['recorded_at']) < _date(record['started_at']):
                flag('invalid', rid, 'strategy completed before start')
        if ty == 'belief_revision':
            prior, result = registry.get(record.get('prior_belief_id')), registry.get(record.get('result_belief_id'))
            if prior and result and prior.get('type') == result.get('type') == 'belief':
                if any(prior.get(f) != result.get(f) for f in ('agent_id', 'proposition_id')) or record.get('agent_id') != prior.get('agent_id'):
                    flag('invalid', rid, 'revision changes agent/proposition')
                if result.get('supersedes') != prior.get('id'):
                    flag('invalid', rid, 'revision does not link predecessor')
                if _date(prior.get('recorded_at')) and _date(result.get('recorded_at')) and _date(result['recorded_at']) < _date(prior['recorded_at']):
                    flag('invalid', rid, 'revision time reversal')
        if 'supersedes' in record:
            predecessor = registry.get(record['supersedes'])
            if predecessor and predecessor.get('type') == ty:
                for field in ({'belief': ['agent_id','proposition_id'], 'claim': ['proposition_id','source_id'], 'state': ['subject_id','environment_id'], 'value': ['holder_id'], 'commitment': ['holder_id','value_id']}.get(ty, [])):
                    if record.get(field) != predecessor.get(field):
                        flag('invalid', rid, f'supersession changes {field}')
                if _date(record.get('recorded_at')) and _date(predecessor.get('recorded_at')) and _date(record['recorded_at']) < _date(predecessor['recorded_at']):
                    flag('invalid', rid, 'supersession time reversal')
    graph_fields = [('environment', 'parent_ids'),('evidence','basis_ids'),('cognitive_operation','parent_operation_ids'),('belief','supersedes'),('claim','supersedes'),('state','supersedes'),('value','supersedes'),('commitment','supersedes'),('relationship','supersedes')]
    for ty, key in graph_fields:
        graph = {}
        for rid, r in registry.items():
            if r.get('type') != ty or r.get('_external'):
                continue
            refs = r.get(key, [])
            refs = refs if isinstance(refs, list) else [refs]
            graph[rid] = [ref for ref in refs if registry.get(ref,{}).get('type') == ty]
        if _cycle(graph):
            flag('invalid', ty + '.' + key, 'cyclic references')
    # A lifecycle must be monotone within each action. Equal timestamps are
    # resolved by record identity in this bounded reference profile.
    action_events: dict[str, list[dict]] = {}
    for r in records:
        if isinstance(r, dict) and r.get('type') == 'action_event' and isinstance(r.get('action_id'), str):
            action_events.setdefault(r['action_id'], []).append(r)
    allowed = {'proposed': {'approved', 'cancelled'}, 'approved': {'executing', 'cancelled'},
               'executing': {'completed', 'failed', 'cancelled'}, 'completed': {'verified'},
               'verified': set(), 'failed': set(), 'cancelled': set()}
    for action_id, events in action_events.items():
        if any(_date(r.get('recorded_at')) is None for r in events):
            continue
        events.sort(key=lambda r: (r['recorded_at'], r.get('id', '')))
        for prior, following in zip(events, events[1:]):
            if following.get('status') not in allowed.get(prior.get('status'), set()):
                flag('invalid', action_id, f"invalid lifecycle {prior.get('status')} -> {following.get('status')}")
    for rid, r in registry.items():
        if r.get('type') != 'plan':
            continue
        ids = r.get('action_ids', [])
        edges = r.get('dependencies', [])
        if not isinstance(ids, list) or not isinstance(edges, list):
            continue
        plan_graph = {}
        for edge in edges:
            if not isinstance(edge, dict) or not {'before_id', 'after_id'}.issubset(edge):
                continue
            if edge['before_id'] not in ids or edge['after_id'] not in ids:
                flag('invalid', rid, 'plan dependency outside actions')
            plan_graph.setdefault(edge['before_id'], []).append(edge['after_id'])
        if _cycle(plan_graph):
            flag('invalid', rid, 'cyclic plan dependencies')
    # Justification can travel through claims or inferences, not only evidence.
    justification_graph = {}
    for rid, r in registry.items():
        ty = r.get('type')
        if ty not in {'evidence', 'claim', 'inference', 'belief'}:
            continue
        refs = (r.get('basis_ids', []) if ty in {'evidence', 'claim'} else
                r.get('premise_ids', []) if ty == 'inference' else r.get('evidence_ids', []))
        if isinstance(refs, list):
            justification_graph[rid] = [ref for ref in refs
                if registry.get(ref, {}).get('type') in {'evidence', 'claim', 'inference', 'belief'}]
    if _cycle(justification_graph):
        flag('invalid', 'epistemology', 'cyclic justification graph')
    if version == '0.3.0' and include_legacy_dynamics:
        # Reuse the original, specialized 0.3 checker as a supplementary bounded test.
        from .dynamics import validate as check_dynamics
        try:
            for error in check_dynamics(bundle):
                flag('invalid', 'dynamics', error)
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            flag('invalid', 'dynamics', f'malformed dynamic record: {exc}')
    # Neither a permission nor a transition receipt can authenticate itself.
    if any(r.get('type') in {'permission','transition_result'} for r in records if isinstance(r, dict)):
        flag('unverified', 'authority', 'grantor/issuer authority and external effects require independent verification')
    return Report(tuple(findings))
