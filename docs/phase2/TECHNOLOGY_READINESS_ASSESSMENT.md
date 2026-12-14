# IMAGINA Phase II — Technology Readiness Assessment

**Claim ceiling:** L1. **Scientific readiness:** S0. **Commercial readiness:** C0.

TRL is used descriptively; no formal audit has certified a level.

| Component | Working prototype | Validated in relevant environment | Human evidence | Assessment |
| --- | --- | --- | --- | --- |
| Session lifecycle | yes | local tests and browser E2E | no | TRL 4 |
| HYPERION tasks | yes | server scoring tests | no | TRL 3–4 |
| EIDOLON editor | yes | version/undo/replay tests | no | TRL 4 |
| EIDOLON fidelity scorer | yes | synthetic perturbations | no | TRL 3 |
| HYPNOS protocols | yes | safety/consent tests | no | TRL 3; blocked on expert review |
| APIT randomization | yes | allocation tests | no human study | TRL 4 |
| APIT analysis | descriptive pipeline | simulations | no | TRL 3 |
| Sensor replay | yes | provenance/consent tests | no neural validation | TRL 3 |
| Export/signing | yes | digest/signature tests | no external audit | TRL 4 |
| Personal cognitive model | no learned model | — | — | TRL 1–2 |

## Critical gaps

- No independent human validation.
- No authentication or encryption at rest.
- No supported multi-worker concurrency control; database guards cover key transitions but generic
  observation/replay writes may duplicate.
- No frozen Python dependency set.
- No regulatory pathway.

## Verdict

**Prototype-ready for a scoped local research review; not product-ready, not clinically ready, and not
investment-ready.**
