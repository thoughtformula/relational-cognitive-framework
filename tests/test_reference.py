"""Executable checks for RCF 0.2/0.3 structural contracts and conservative status."""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from reference.rcf import load_bundle, validate_bundle
from reference.rcf.validation import BundleSyntaxError

ROOT = Path(__file__).resolve().parents[1]
SOURCE = json.loads((ROOT / 'examples' / 'dynamics.json').read_text())
DYNAMIC_TYPES = {'decision_context', 'strategy_run', 'deliberation', 'transition_request',
                 'transition_result', 'feedback', 'ordering_edge'}


def get(bundle, rid):
    return next(rec for rec in bundle['records'] if rec['id'] == rid)


class ReferenceValidationTests(unittest.TestCase):
    def setUp(self):
        self.bundle = deepcopy(SOURCE)

    def invalid(self, phrase=''):
        report = validate_bundle(self.bundle)
        self.assertEqual(report.status, 'invalid', report.to_dict())
        self.assertTrue(any(phrase in f.message or phrase in f.path for f in report.findings), report.to_dict())

    def test_03_fixture_accepted_with_external_authority_unverified(self):
        r = validate_bundle(self.bundle)
        self.assertEqual(r.status, 'unverified', r.to_dict())
        self.assertTrue(r.accepted)
        self.assertFalse(any(f.kind == 'invalid' for f in r.findings))

    def test_original_02_garden_fixture_accepted(self):
        report = validate_bundle(load_bundle(ROOT / 'examples' / 'garden.json'))
        self.assertTrue(report.accepted, report.to_dict())

    def test_02_subset_accepted(self):
        self.bundle['records'] = [rec for rec in self.bundle['records'] if rec['type'] not in DYNAMIC_TYPES]
        self.bundle['rcf_version'] = '0.2.0'
        report = validate_bundle(self.bundle)
        self.assertTrue(report.accepted, report.to_dict())

    def test_unknown_version_unsupported(self):
        self.bundle['rcf_version'] = '9.0.0'
        self.assertEqual(validate_bundle(self.bundle).status, 'unsupported')

    def test_dynamic_record_in_02_unsupported(self):
        self.bundle['rcf_version'] = '0.2.0'
        self.assertEqual(validate_bundle(self.bundle).status, 'unsupported')

    def test_duplicate_record_id(self):
        self.bundle['records'].append(deepcopy(self.bundle['records'][0]))
        self.invalid('duplicate ID')

    def test_duplicate_external_id(self):
        self.bundle['external_refs'] = [{'id': 'soil', 'type': 'entity'}]
        self.invalid('duplicate local/external ID')

    def test_missing_field(self):
        del get(self.bundle, 'p-dry')['predicate']
        self.invalid('missing required field')

    def test_bad_enum(self):
        get(self.bundle, 'p-dry')['polarity'] = 'maybe'
        self.invalid('expected enum:positive|negative')

    def test_bad_relationship_participants(self):
        rel = {'id': 'test-relation', 'type': 'relationship', 'kind': 'pair', 'environment_id': 'garden', 'directed': False, 'participants': [{'entity_id': 'alice', 'role': 'member'}, {'entity_id': 'bob', 'role': 'member'}]}
        rel['participants'].append(deepcopy(rel['participants'][0]))
        self.bundle['records'].append(rel)
        self.invalid('invalid relationship participation')

    def test_confidence_cannot_be_bare_number(self):
        get(self.bundle, 'b-accept')['confidence'] = 0.92
        self.invalid('expected confidence')

    def test_claim_cannot_become_belief_via_record_id(self):
        get(self.bundle, 'b-accept')['evidence_ids'] = ['obs-dry']
        self.invalid('wrong type')

    def test_provenance_cannot_loop(self):
        get(self.bundle, 'ev-dry')['basis_ids'] = ['ev-retest']
        get(self.bundle, 'ev-retest')['basis_ids'] = ['ev-dry']
        self.invalid('cyclic references')

    def test_wrong_evidence_scope(self):
        get(self.bundle, 'ev-dry')['proposition_id'] = 'p-healthy'
        self.invalid('belief evidence about other proposition')

    def test_belief_revision_crosses_agent(self):
        get(self.bundle, 'revision-suspend')['agent_id'] = 'bob-agent'
        self.invalid('revision changes agent/proposition')

    def test_unrecognized_field(self):
        get(self.bundle, 'soil')['secret_field'] = True
        self.invalid('unknown field')

    def test_extension_field_allowed(self):
        get(self.bundle, 'soil')['x-example-note'] = 'local experiment'
        self.assertTrue(validate_bundle(self.bundle).accepted)

    def test_bad_timestamp(self):
        get(self.bundle, 'obs-dry')['recorded_at'] = '2026-02-30T09:01:00Z'
        self.invalid('expected instant')

    def test_invalid_interval(self):
        get(self.bundle, 'p-dry')['valid_during']['end'] = '2026-01-01T08:00:00Z'
        self.invalid('expected interval')

    def test_value_conflict_needs_multiple_entries(self):
        c = {'id':'test-conflict','type':'value_conflict','valuation_ids':[], 'alternative_ids':['action-alice'], 'status':'unresolved','recorded_at':'2026-01-01T09:13:00Z'}
        self.bundle['records'].append(c)
        self.invalid('value conflict requires multiple inputs')

    def test_action_capability_ownership(self):
        get(self.bundle, 'water-alice')['agent_id'] = 'bob-agent'
        self.invalid('capability owned by other agent')

    def test_unauthenticated_grant_not_equivalent_to_authentication(self):
        r = validate_bundle(self.bundle)
        self.assertTrue(any(f.kind == 'unverified' for f in r.findings))

    def test_external_reference_is_unverified_not_proven(self):
        self.bundle['records'].append({'id': 'external-notion', 'type': 'proposition',
           'predicate': 'interacts_with', 'polarity': 'positive',
           'arguments': [{'kind': 'ref', 'id': 'other-agent'}]})
        self.bundle['external_refs'] = [{'id': 'other-agent', 'type': 'agent'}]
        self.assertTrue(validate_bundle(self.bundle).accepted)

    def test_strict_json_duplicate_keys(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'duplicate.json'
            path.write_text('{"rcf_version":"0.2.0", "namespace":"a", "namespace":"b", "records":[]}')
            with self.assertRaises(BundleSyntaxError):
                load_bundle(path)

    def test_strict_json_nonfinite_numbers(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'nan.json'
            path.write_text('{"rcf_version":"0.2.0", "namespace":"x", "records":[], "x":NaN}')
            with self.assertRaises(BundleSyntaxError):
                load_bundle(path)


if __name__ == '__main__':
    unittest.main()
