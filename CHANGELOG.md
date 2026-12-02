# Changelog

## 0.4.0 — Python reference implementation and conformance tests

- Adds a dependency-free validator for RCF 0.2 and 0.3 exchanges with strict JSON parsing, typed references, temporal and cross-domain checks, and explicit `valid`/`invalid`/`unsupported`/`unverified` findings.
- Adds a bounded, in-memory simulated authority with revision checks, independent grantor trust, deny precedence, idempotency, fail-closed constraint evaluation, and atomic effect application.
- Adds a demonstrative append-only ordinal belief-revision policy; preserves the 0.3 dynamics checker as a compatible command with its original regression tests.
- Adds reference documentation, an expanded 58-test suite and CI across supported Python releases. No repository-management scripts.


## 0.3.0 — Formal dynamics and cognitive operations

- Defines agent-specific decision contexts, strategy executions and explicit deliberation outcomes.
- Specifies transition requests/receipts, lifecycle ordering, world-state freshness checks, and separation of applied execution from verified goal achievement.
- Formalizes revision-policy obligations: conflicting evidence, provenance dependency, non-Bayesian uncertainty and preserved supersession history.
- Adds feedback semantics, ordering edges and concurrent stale-request rejection/revalidation rules.
- Introduces a 64-record self-contained dynamics example, behavioral conformance matrix and 17 focused regression tests.
- Retains the 0.2 record contracts without retroactively relabeling historical bundles.

## 0.2.0 — Formal vocabulary and domain contracts

- Introduces a normative, implementation-independent specification for ontology, epistemology, axiology, praxeology and NTFS cognitive operations.
- Defines stable identity, scoped n-ary relationships, temporal records, typed propositions, evidence, claims, beliefs and revision provenance.
- Separates acquisition method, claim lifecycle, belief stance and confidence; distinguishes valuation, commitment, constraint and authority; separates action execution from observed outcomes.
- Introduces JSON exchange records, a self-contained garden fixture, and positive and negative conformance scenarios.
- Retains the four conceptual essays and marks the earlier Python sketch as historical and illustrative; revises the roadmap to formal dynamics (0.3) and reference implementation (0.4).

## 0.1.0 — Conceptual framework

- Established the four philosophical disciplines, agent–environment relationships, and optional NTFS orientations.
