"""Tests for the deliberately limited, deterministic simulated world and policy."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import unittest

from reference.rcf import SimulatedWorld, revise_belief

ACTION = {'type': 'action', 'id': 'watering', 'actor_id': 'alice-agent',
          'capability_id': 'water', 'environment_id': 'garden', 'target_ids': ['soil']}
ALLOW = {'type': 'permission', 'grantor_id': 'steward', 'grantee_id': 'alice-agent',
         'capability_id': 'water', 'environment_id': 'garden', 'target_ids': ['soil'],
         'effect': 'allow', 'valid_during': {'start': None, 'end': None}}


def water(state):
    state['soil'] += 2


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.world = SimulatedWorld({'soil': 12}, trusted_grantors={'steward'})

    def apply(self, **overrides):
        args = dict(request_id='req-1', action=ACTION, expected_revision=0,
                    permissions=[ALLOW], effects=water, preconditions=lambda state: state['soil'] < 20,
                    at='2026-01-01T09:10:00Z')
        args.update(overrides)
        return self.world.apply(**args)

    def test_valid_action_changes_state_and_revision(self):
        receipt = self.apply()
        self.assertEqual((receipt.status, receipt.current_revision), ('applied', 1))
        self.assertEqual(self.world.snapshot(), (1, {'soil': 14}))

    def test_missing_precondition_checker_fails_closed(self):
        with self.assertRaises(ValueError):
            self.apply(preconditions=None)
        self.assertEqual(self.world.snapshot(), (0, {'soil': 12}))

    def test_untrusted_grantor_rejected(self):
        bad = dict(ALLOW, grantor_id='stranger')
        self.assertEqual(self.apply(permissions=[bad]).status, 'rejected')
        self.assertEqual(self.world.snapshot()[0], 0)

    def test_ability_does_not_imply_permission(self):
        self.assertEqual(self.apply(permissions=[]).status, 'rejected')

    def test_deny_overrides_allow(self):
        deny = dict(ALLOW, effect='deny')
        self.assertEqual(self.apply(permissions=[ALLOW, deny]).status, 'rejected')

    def test_targets_must_be_covered(self):
        bad = dict(ALLOW, target_ids=[])
        self.assertEqual(self.apply(permissions=[bad]).status, 'rejected')

    def test_expired_grant_is_rejected(self):
        bad = dict(ALLOW, valid_during={'start': None, 'end': '2025-12-31T00:00:00Z'})
        self.assertEqual(self.apply(permissions=[bad]).status, 'rejected')

    def test_constraints_cannot_be_assumed_true(self):
        self.assertEqual(self.apply(preconditions=lambda state: None).status, 'rejected')

    def test_effect_exception_cannot_commit_partial_write(self):
        def broken(state):
            state['soil'] = 999
            raise RuntimeError('simulated failure')
        self.assertEqual(self.apply(effects=broken).status, 'rejected')
        self.assertEqual(self.world.snapshot(), (0, {'soil': 12}))

    def test_stale_write_is_rejected(self):
        self.assertEqual(self.apply().status, 'applied')
        self.assertEqual(self.apply(request_id='req-2').status, 'rejected')
        self.assertEqual(self.world.snapshot(), (1, {'soil': 14}))

    def test_idempotent_retry_returns_previous_receipt(self):
        first = self.apply(idempotency_key='water-1')
        second = self.apply(idempotency_key='water-1')
        self.assertEqual(first, second)
        self.assertEqual(self.world.snapshot(), (1, {'soil': 14}))

    def test_same_key_other_request_rejected(self):
        self.apply(idempotency_key='water-1')
        self.assertEqual(self.apply(request_id='req-2', idempotency_key='water-1').status, 'rejected')

    def test_concurrent_cas_one_wins_one_stale(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(self.apply, request_id=f'req-{i}') for i in range(2)]
            outcomes = [future.result().status for future in futures]
        self.assertEqual(sorted(outcomes), ['applied', 'rejected'])
        self.assertEqual(self.world.snapshot(), (1, {'soil': 14}))

    def test_snapshot_is_not_write_access(self):
        _, snapshot = self.world.snapshot()
        snapshot['soil'] = 999
        self.assertEqual(self.world.snapshot(), (0, {'soil': 12}))

    def test_revision_suspends_conflicting_evidence_without_losing_history(self):
        prior = {'id': 'b1', 'type': 'belief', 'agent_id': 'alice-agent',
                 'proposition_id': 'dry', 'recorded_at': '2026-01-01T09:00:00Z'}
        evidence = [{'id': 'e1', 'type': 'evidence', 'proposition_id': 'dry', 'relation': 'supports'},
                    {'id': 'e2', 'type': 'evidence', 'proposition_id': 'dry', 'relation': 'contradicts'}]
        belief, revision = revise_belief(prior, evidence, belief_id='b2', revision_id='r1',
                                         recorded_at='2026-01-01T09:01:00Z')
        self.assertEqual((belief['stance'], belief['confidence']), ('suspends', {'kind': 'unknown'}))
        self.assertEqual(belief['supersedes'], 'b1')
        self.assertEqual(revision['trigger_ids'], ['e1', 'e2'])
        self.assertEqual(prior['id'], 'b1')

    def test_revision_never_uses_evidence_of_another_proposition(self):
        prior = {'id': 'b1', 'type': 'belief', 'agent_id': 'alice-agent', 'proposition_id': 'dry'}
        with self.assertRaises(ValueError):
            revise_belief(prior, [{'id': 'e2', 'type': 'evidence', 'proposition_id': 'wet', 'relation': 'supports'}],
                          belief_id='b2', revision_id='r2')


if __name__ == '__main__':
    unittest.main()
