"""Deliberately bounded, in-memory simulation of RCF dynamics.

This is not a real-world authorization system. Grantor trust is supplied out of
band, and effect functions are explicitly supplied by the simulator caller.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone
from threading import Lock
from typing import Any, Callable, Mapping


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def revise_belief(
    prior: Mapping[str, Any], evidence: list[Mapping[str, Any]], *,
    belief_id: str, revision_id: str, recorded_at: str | None = None,
) -> tuple[dict, dict]:
    """Demonstrate *one* explicit ordinal policy: suspend on mixed evidence.

    No probabilistic calibration, inferred truth or automatic claim promotion.
    The caller must preserve/append the returned records to its own history.
    """
    if prior.get("type") != "belief":
        raise ValueError("prior must be a belief")
    if belief_id == prior.get('id') or belief_id == revision_id:
        raise ValueError("new records must have distinct identities")
    ids = [e.get('id') for e in evidence]
    if not all(e.get('type') == 'evidence' and e.get('proposition_id') == prior.get('proposition_id') for e in evidence):
        raise ValueError("all evidence must concern prior proposition")
    if len(set(ids)) != len(ids) or not all(isinstance(x, str) and x for x in ids):
        raise ValueError("each evidence record requires a distinct ID")
    has_support = any(e['relation'] == 'supports' for e in evidence)
    has_counter = any(e['relation'] in {'contradicts', 'undercuts'} for e in evidence)
    if has_support and not has_counter:
        stance, confidence = 'accepts', {'kind': 'ordinal', 'value': 'medium'}
    elif has_counter and not has_support:
        stance, confidence = 'rejects', {'kind': 'ordinal', 'value': 'medium'}
    else:
        stance, confidence = 'suspends', {'kind': 'unknown'}
    when = recorded_at or _utc()
    old_at = prior.get('recorded_at')
    if isinstance(old_at, str) and when < old_at:
        raise ValueError('revision cannot predate previous belief')
    belief = {'id': belief_id, 'type': 'belief', 'agent_id': prior['agent_id'],
              'proposition_id': prior['proposition_id'], 'stance': stance,
              'confidence': confidence, 'evidence_ids': ids,
              'supersedes': prior['id'], 'recorded_at': when}
    revision = {'id': revision_id, 'type': 'belief_revision', 'agent_id': prior['agent_id'],
                'prior_belief_id': prior['id'], 'result_belief_id': belief_id,
                'trigger_ids': ids, 'method': 'reference:ordinal-conflict-suspend-v1',
                'recorded_at': when}
    return belief, revision


@dataclass(frozen=True)
class TransitionReceipt:
    request_id: str
    status: str  # applied / rejected / unknown
    prior_revision: int
    current_revision: int
    reason: str


class SimulatedWorld:
    """Atomic, revision-checked test-world for explicitly interpreted actions.

    Calls to ``apply`` are serialized with a Lock. Only verified trusted
    grantors and an explicit constraint/precondition decision permit effects.
    Returns a local receipt, not a normative record or authenticated claim.
    """
    def __init__(self, state: dict[str, Any], *, trusted_grantors: set[str]) -> None:
        self._state = deepcopy(state)
        self._revision = 0
        self._trusted_grantors = frozenset(trusted_grantors)
        self._lock = Lock()
        self._seen: dict[tuple[str, str], TransitionReceipt] = {}

    def snapshot(self) -> tuple[int, dict[str, Any]]:
        with self._lock:
            return self._revision, deepcopy(self._state)

    def apply(self, *, request_id: str, action: Mapping[str, Any],
              expected_revision: int, permissions: list[Mapping[str, Any]],
              effects: Callable[[dict[str, Any]], None],
              preconditions: Callable[[Mapping[str, Any]], bool] | None = None,
              idempotency_key: str | None = None,
              at: str | None = None) -> TransitionReceipt:
        if not request_id or not isinstance(request_id, str):
            raise ValueError('request_id must be nonempty')
        if action.get('type') != 'action':
            raise ValueError('action must be an RCF action record')
        if not isinstance(expected_revision, int) or isinstance(expected_revision, bool):
            raise ValueError('revision must be an integer')
        if preconditions is None:
            # Fail closed: no universal predicate evaluator is implied by RCF.
            raise ValueError('explicit precondition and constraint evaluator is required')
        with self._lock:
            before = self._revision
            key = (action.get('actor_id', ''), idempotency_key) if idempotency_key else None
            if key and key in self._seen:
                cached = self._seen[key]
                if cached.request_id != request_id:
                    return TransitionReceipt(request_id, 'rejected', before, before, 'idempotency key reused for another request')
                return cached
            def reject(reason: str) -> TransitionReceipt:
                rec = TransitionReceipt(request_id, 'rejected', before, before, reason)
                if key:
                    self._seen[key] = rec
                return rec
            if expected_revision != before:
                return reject('stale world revision')
            target_ids = action.get('target_ids', [])
            if not isinstance(target_ids, list):
                return reject('invalid action targets')
            when = at or _utc()
            def applicable(permission: Mapping[str, Any]) -> bool:
                iv = permission.get('valid_during', {})
                if not isinstance(iv, dict):
                    return False
                return (permission.get('grantor_id') in self._trusted_grantors and
                        permission.get('grantee_id') == action.get('actor_id') and
                        permission.get('capability_id') == action.get('capability_id') and
                        permission.get('environment_id') == action.get('environment_id') and
                        set(target_ids).issubset(set(permission.get('target_ids', ()))) and
                        (iv.get('start') is None or when >= iv['start']) and
                        (iv.get('end') is None or when < iv['end']))
            matching = [p for p in permissions if applicable(p)]
            if not matching or any(p.get('effect') == 'deny' for p in matching) or not any(p.get('effect') == 'allow' for p in matching):
                return reject('no applicable trusted permission, or explicit denial')
            try:
                if preconditions(deepcopy(self._state)) is not True:
                    return reject('preconditions/constraints not established')
            except Exception:
                return reject('precondition evaluation failed')
            candidate = deepcopy(self._state)
            try:
                effects(candidate)
            except Exception:
                return reject('effect interpreter failed; no state committed')
            self._state = candidate
            self._revision += 1
            receipt = TransitionReceipt(request_id, 'applied', before, self._revision, 'simulated environment applied effect')
            if key:
                self._seen[key] = receipt
            return receipt
