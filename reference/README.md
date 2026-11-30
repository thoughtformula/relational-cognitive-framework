# RCF 0.4 — Python reference implementation

This directory contains a **standard-library-only, deliberately bounded** implementation of portions of the RCF 0.2 and 0.3 specifications. It is an educational reference and executable conformance aid, **not** a general-purpose agent, authenticated authority, consensus runtime, proof of causation, or claim of full RCF conformance.

## Run from the repository root

```sh
python -m reference.rcf validate examples/garden.json
python -m reference.rcf validate examples/dynamics.json --json
python tools/check_dynamics.py examples/dynamics.json
python -m unittest discover -s tests -v
```

The first two commands validate existing exchange formats (`rcf_version` 0.2.0 and 0.3.0). **The implementation release is 0.4.0; it does not introduce a new wire-format version.** Exit status is 0 for structurally accepted bundles (`valid` or `unverified`) and 1 for `invalid` or `unsupported` inputs. `--json` emits machine-readable findings.

## Components

| Component | Supported behavior | Explicit limit |
|---|---|---|
| `rcf.validation` | Strict JSON parsing, schema and enum checks across RCO/RCE/RCA/RCP/NTFS, references, time and graph invariants, bounded dynamics checks | Cannot establish factual truth, calibration, authorization, or arbitrary semantic inference |
| `rcf.dynamics` | Original 0.3 scenario checker preserved and exercised by its 17 regression tests | Coverage limited to implemented rules |
| `rcf.runtime.revise_belief` | Demonstrates one *named*, append-only ordinal revision policy | No universal probability or epistemic optimality |
| `rcf.runtime.SimulatedWorld` | In-memory atomic revision checks, externally supplied trust set, explicit predicate evaluator, permission checks, deny precedence, idempotency and rollback on effect-interpreter error | Simulated authority only, in-process locking, not durable/distributed execution, no built-in domain-specific effect semantics |
| `tests/` | Executable positive, negative and adversarial scenarios | Tests do not certify implementations beyond their stated assertions |

## Validation results

- `valid`: no detected findings within implemented checks (not a truth claim).
- `invalid`: violated a checked format or semantic invariant.
- `unsupported`: unknown exchange version or unsupported record type.
- `unverified`: the format may be accepted, but an external reference, grantor authority or issuer/world-effect claim cannot be established from the bundle alone.

`Report.accepted` is **not** the same as `Report.status == "valid"`. The example garden has unverified authority by design. Consumers should inspect individual findings, not assume acceptance establishes authorization.

## Simulated transitions

`SimulatedWorld.apply` requires an explicit effect interpreter, a precondition/constraint evaluator, current world revision, and a permission whose grantor belongs to an independently supplied simulated trust set. Stale revisions and unknown/denied grants fail closed. A copy of state is modified, then committed under a lock; a failed interpreter cannot partially commit. An idempotency key can replay the same recorded request without applying its effects twice. This contract is **not** equivalent to externally authenticated RCF transition receipts.

`revise_belief` takes one prior `belief` and proposition-matched evidence. It creates a new immutable belief and a `belief_revision` record; callers append both. Mixed support and contradiction produce a suspended stance with unknown confidence. It deliberately does **not** erase prior evidence or infer truth.

## Scope and future extensions

In 0.4 the code exercises normative record contracts and one bounded dynamics strategy; the original normative specifications remain authoritative. Full cross-agent governance, actual authorization, arbitrary predicate semantics, calibrated Bayesian updates, durable event sourcing, distributed consensus, certified conformance and application-level capability providers remain future work. There are no project-creation or repository administration scripts in this implementation.
