# IMAGINA North Star

**Status:** product direction, implemented through a first vertical slice on 2026-11-25.
**Claim ceiling:** `L1_BEHAVIORAL_ASSISTED` (unchanged).
**Canonical scientific status:** [`docs/program/PROGRAM_STATUS.md`](../program/PROGRAM_STATUS.md).

## Product thesis

> IMAGINA — Human Imagination Technologies.
> Train your mind. Experience the imagined. Shape your future.

Most imagination products are either passive content (audio, video, VR scenes) or unverifiable
neuro-mysticism. IMAGINA takes a third position: a **local-first instrument** that combines
behavioural practice, a persistent imagined world, and governed mental preparation inside one
inspectable session, while refusing to claim measurement it does not have.

The unit of product value is not a rendered image or a brain score. It is a **completed,
re-readable preparation session**: what the user intended, what they practised, what the system
observed, what remained uncertain, and what to try next.

## Flagship experience

**Public-speaking rehearsal.** A user brings a real upcoming presentation. In one session they:

1. complete a short baseline reconstruction task (HYPERION);
2. move through a consent-gated, non-clinical mental-rehearsal protocol with visible stop control
   (HYPNOS);
3. enter a seeded presentation hall and make decisions at scripted stage boundaries (EIDOLON);
4. complete adaptive behavioural trials on the dimensions tied to the goal (HYPERION);
5. record separate vividness, control, comfort, and agency reflections;
6. receive a delayed follow-up rather than an immediate "improvement" claim.

This is the first workflow with all three engines in one lifecycle. It is implemented end to end,
including a browser-level test that completes every phase.

## The three engines

| Engine | Job | What is real today | What is deliberately absent |
| --- | --- | --- | --- |
| **HYPERION** | Adaptive imagination training | Seven deterministic exercise families, server-held answers, confidence, coverage-first adaptive selection, per-dimension posterior summaries | A validated imagination ability score; transfer claims; engagement optimization |
| **EIDOLON** | Generative immersive worlds and mental rehearsal | Four procedural world templates, three scripted scenarios, seeded reproducibility, stage/decision persistence | Diffusion/3D/TTS generation; a claim that the world matches the user's imagery |
| **HYPNOS** | Expert-governed mental preparation | Three non-clinical protocols (calm baseline, guided scene, mental rehearsal), consent gate, pause/resume/stop, content scanning | Hypnotic depth measurement; clinical treatment; experimental hypnosis enabled by default |

The shared **IMAGINA Cognitive Engine** owns the session lifecycle, event ledger, observation
authorization, personalization policy, and claim boundary. It is the reason the three engines are a
platform rather than three demos.

## Who it is for

- People preparing for high-stakes but ordinary performance: talks, interviews, hard conversations,
  spatial wayfinding, procedural rehearsal.
- Researchers who need a transparent behavioural instrument with an auditable event trail.
- Builders who want a local-first reference architecture for imagination-adjacent experiences
  without neuroscience overclaiming.

It is **not** for clinical treatment, emergency care, trauma processing, or anyone seeking a
diagnosis. It is not a dream decoder or a mind reader.

## Design principles

1. **Behaviour before inference.** A task score is evidence about task performance. It is not
   evidence about the mind beyond the task.
2. **Separate dimensions, no composite.** Vividness, control, comfort, and agency stay separate.
   There is no total imagination quotient.
3. **Uncertainty is part of the interface.** Progress shows intervals and sample counts, not just a
   number going up.
4. **Consent is an object, not a checkbox string.** Preparation requires explicit local-processing,
   non-clinical, and stop-control acknowledgements stored with the session.
5. **Local by default, not as an enterprise tier.** The browser talks to a backend on the same
   machine; no account, telemetry, or external generation is required.
6. **The world is a specification.** EIDOLON publishes a seed, palette, object list, and provenance
   so a scene can be reproduced and criticized.
7. **Delayed follow-up beats immediate triumph.** Retention is checked later and treated as
   correlational unless a controlled design says otherwise.
8. **No dependency optimization.** The adaptive policy may not optimize time-on-app, streak length,
   or return frequency.

## Product readiness vs scientific readiness vs commercial readiness

These are separate ledgers and must never be collapsed into one "done".

| Dimension | Current state |
| --- | --- |
| **Engineering** | First vertical slice is implemented, tested at unit/API level, built, and exercised in a real browser. Local demo runs. |
| **Scientific** | No human study, no validation, no transfer test, no expert panel for hypnosis, no calibration. Claim ceiling stays `L1_BEHAVIORAL_ASSISTED`. |
| **Commercial** | No customer discovery, pricing, LOIs, or revenue. The product thesis is a hypothesis, not a market fact. |

## What "success" means next

Product success in the next slice is not "more features". It is:

- a first-time user can finish the flagship session without a facilitator;
- the session produces a readable record that the user can act on;
- the progress view is trusted because it shows uncertainty and refuses a composite;
- a researcher can replay exactly what happened from persisted events;
- no claim in the UI exceeds the registry.

## Non-goals

- Mind reading, dream decoding, or neural content reconstruction.
- Diagnosing or treating any condition.
- Measuring hypnotic depth or consciousness.
- Guaranteeing performance, lucidity, or imagery enhancement.
- Replacing expert human care or supervision.
- Cloud accounts, social feeds, or engagement loops.
