# IMAGINA Cognitive Construct Registry

**Status:** Phase II working registry.
**Evidence level:** engineering and content validity only. No human reliability, convergent,
criterion, or efficacy evidence exists.
**Rule:** every construct below is a **task-specific behavioural or self-report variable**, not a
validated latent ability and not a brain measurement.

This registry exists so that the platform, its exports, and any future paper use the same definitions
and do not silently collapse distinct constructs into an “imagination score.” It is not a
systematic review; a citation-backed version is required before external scientific use.

---

## 1. Construct map

| Construct ID | Construct | Layer | Instrument | Observable variable | Current status |
| --- | --- | --- | --- | --- | --- |
| `C-ROT` | Mental rotation | behavioural | `rotation-v1` | binary relation judgement accuracy | task-specific, unvalidated |
| `C-NAV` | Spatial navigation / perspective updating | behavioural | `navigation-v1` | final grid cell accuracy | task-specific, unvalidated |
| `C-SCENE` | Scene reconstruction | behavioural | `scene-recall-v1` | object/attribute pair F1 | task-specific, unvalidated |
| `C-SOURCE` | Source attribution | behavioural | `source-attribution-v1` | seen/new binary accuracy | task-specific, unvalidated |
| `C-SEQ` | Temporal order stability | behavioural | `sequence-order-v1` | positional accuracy with over-production penalty | task-specific, unvalidated |
| `C-FOLD` | Mental transformation under folding | behavioural | `fold-v1` | four-choice exact match | task-specific, unvalidated |
| `C-ASSEMBLY` | Object/state manipulation | behavioural | `assembly-v1` | four-choice exact match | task-specific, unvalidated |
| `C-VIVID` | Self-reported vividness | self-report | reflection form | 0–10 single item | unvalidated, subjective |
| `C-CONTROL` | Self-reported controllability | self-report | reflection form | 0–10 single item | unvalidated, subjective |
| `C-COMFORT` | Comfort / tolerability | self-report | preparation and reflection | 0–10 single item | unvalidated, safety-oriented |
| `C-AGENCY` | Sense of agency | self-report | reflection form | 0–10 single item | unvalidated, subjective |
| `C-CONF` | Metacognitive confidence | behavioural metadata | trial answer | 0–10 confidence | unvalidated calibration signal |
| `C-LAT` | Response latency | behavioural metadata | trial answer | milliseconds | process measure, not ability |
| `C-PRESENCE` | Presence in a scripted world | self-report | scenario reflection | 0–10 single item | unvalidated, subjective |
| `C-EXPECT` | Expectancy | self-report | APIT enrollment | 1–7 single item | descriptive covariate only |

**Not constructs in this registry:** “imagination quotient,” “cognitive power,” “neural imagery
content,” “hypnotic depth,” “unconscious access,” “clinical improvement.” The platform does not
measure these.

---

## 2. Construct definitions and limits

### C-ROT — Mental rotation

- **Theoretical definition:** the ability to mentally transform a spatial representation by a
  rotation and compare it with a target, while distinguishing rotation from reflection.
- **Observable:** accuracy on a two-alternative forced-choice judgement after a 3×3 grid is rotated
  by 90°, 180°, or 270° or mirrored.
- **Scoring:** exact match; 1 or 0. Chance is 0.5 only because the item is now generated to have a
  unique valid answer.
- **Limits:** accuracy conflates transformation with perceptual encoding, working-memory load,
  response strategy, and guessing. The item does not record response time or eye movements. Grid
  complexity varies with difficulty but has not been calibrated.
- **Confounders:** display size, colour, viewing distance, motor response, practice with the
  interface, fatigue, and strategy (analytic feature matching versus holistic rotation).
- **Validated paradigm family:** Shepard–Metzler-style mental rotation and later variants. IMAGINA
  is not a validated implementation of that paradigm.
- **Required evidence:** item difficulty and discrimination, test–retest reliability, convergent
  correlation with an established rotation task, and a manipulation check on rotation angle.

### C-NAV — Spatial navigation / perspective updating

- **Theoretical definition:** updating an imagined position and heading through a described path.
- **Observable:** final `[column, row]` on a 5×5 grid after forward and turn commands, with blocked
  edge moves labelled.
- **Scoring:** exact final cell; chance is 1/25 under a uniform guess. The endpoint is sampled
  uniformly and a legal path is constructed to it, so a fixed modal-cell guess does not exceed the
  declared chance level. Human errors are still not expected to be uniform.
- **Limits:** reading comprehension, working-memory span, and counting strategy can dominate.
  The path is textual, not embodied. No viewpoint rotation is required.
- **Confounders:** command length, edge-blocking frequency, strategy, and verbal rehearsal.
- **Required evidence:** accuracy by path length and turn count, correlation with a spatial-span
  task, and a test of whether instructions are understood without external aids.

### C-SCENE — Scene reconstruction

- **Theoretical definition:** retrieval of object identities and attributes from a briefly studied
  scene description.
- **Observable:** a list of `{object, attribute}` pairs; pair F1 over (object, attribute) matches against the studied set.
- **Scoring:** set-based F1 over object/attribute pairs. Positions are context only and are **not
  scored**; the prompt now discloses this. Only exact object-attribute pairs count toward credit.
  The pass threshold is 0.6, so intact object recall with no attribute binding scores 0.5 and does
  not pass. This is a deliberate threshold for attribute binding, not evidence that object memory
  is absent; the raw score is retained.
- **Chance:** no single chance level is defined; the floor depends on item size and guessing
  strategy.
- **Limits:** verbal memory and writing effort are central. The scene is text, not an image.
  The same object may appear with different attributes, and order is ignored.
- **Confounders:** reading time, list length, semantic relatedness, typing, and strategic guessing.
- **Required evidence:** inter-rater scoring agreement for free responses, alternate-form
  reliability, and comparison with a standard scene-memory task.
- **Do not infer:** that the score measures vividness or the richness of a private image.

### C-SOURCE — Source attribution

- **Theoretical definition:** discriminating previously presented words from new words.
- **Observable:** seen/new judgement for one probe after a study list.
- **Scoring:** exact binary; chance 0.5; study list and probe are balanced by construction. The
  study list is hidden before the probe is revealed, so the judgement cannot be answered by visual
  search.
- **Limits:** single-probe trials are noisy; item effects and semantic relatedness are not
  controlled. This is item memory, not source-monitoring of an imagined versus perceived event.
- **Confounders:** word frequency, list length, probe position, and response bias.
- **Required evidence:** hit and false-alarm rates, signal-detection estimates, and a manipulation
  that separates item memory from source memory.

### C-SEQ — Temporal order stability

- **Theoretical definition:** reconstruction of the order of a briefly presented symbol sequence.
- **Observable:** ordered symbol list.
- **Scoring:** positional hits divided by the longer of expected and produced lengths, so extra
  symbols are penalized.
- **Limits:** symbols are visual glyphs and may not render identically across fonts or assistive
  technologies. Chunking, verbal labelling, and working-memory span dominate.
- **Confounders:** glyph familiarity, length, repetition, and output method.
- **Required evidence:** accuracy by length and repetition, reliability, and a comparison with a
  standard serial-order task.

### C-FOLD — Mental transformation under folding

- **Theoretical definition:** tracking how a punched hole maps through a sequence of paper folds.
- **Observable:** a four-choice selection of the unfolded pierced-cell set.
- **Scoring:** exact string match against the computed set. Chance is 0.25 only if all four options
  are equally plausible; they are not guaranteed to be.
- **Limits:** the generator now only folds occupied edges, but the model collapses layer order and
  does not represent paper thickness, creases, or partial overlaps. It is a simplified physical
  puzzle, not a validated spatial-ability test.
- **Confounders:** option similarity, spatial strategy, and verbal labelling.
- **Required evidence:** item-level difficulty, distractor analysis, and correlation with an
  established folding or spatial-transformation task.

### C-ASSEMBLY — Object/state manipulation

- **Theoretical definition:** tracking a sequence of top-block moves across two pegs.
- **Observable:** a four-choice final configuration, read bottom to top.
- **Scoring:** exact string match; chance 0.25 nominally.
- **Limits:** verbal rehearsal and working memory dominate; the physical model is simple and the
  options may differ in plausibility.
- **Confounders:** number of moves, number of blocks, and option structure.
- **Required evidence:** calibration by move count, distractor analysis, and reliability.

### C-VIVID, C-CONTROL, C-AGENCY, C-PRESENCE — Self-report

- **Observable:** single 0–10 items on a reflection form.
- **Limits:** single items have unknown reliability; anchors may be interpreted differently;
  demand characteristics and expectancy can influence ratings. They are not objective measures.
- **Required evidence:** test–retest reliability, known-groups comparisons, and convergent validity
  with established imagery questionnaires. Until then they are **subjective report only**.

### C-COMFORT — Comfort / tolerability

- **Observable:** 0–10 comfort before and after preparation, and per-step checks.
- **Use:** safety and tolerability signal, not an efficacy outcome.
- **Limits:** no validated adverse-event instrument; a low rating is not a diagnosis. The system
  must stop or offer a stop control, not interpret the number clinically.

### C-CONF and C-LAT — Metacognition and process

- **Observable:** confidence 0–10 and latency in milliseconds per trial.
- **Use:** possible calibration and process covariates.
- **Limits:** confidence is not calibration without a scoring rule and enough trials; latency is
  contaminated by device, input method, and reading time. Neither is an ability score.

### C-EXPECT — Expectancy

- **Observable:** 1–7 pre-assignment rating in APIT.
- **Use:** descriptive balance covariate. It is not a mediator, moderator, or treatment effect.

---

## 3. Dimensionality policy

The seven behavioural tasks are **not** assumed to load on one latent “imagination” factor.
The platform:

1. reports each dimension separately;
2. refuses a composite score (`composite: null`);
3. labels Beta intervals descriptive;
4. labels phase contrasts as confounded by order and item differences;
5. reports task-specific chance levels where defined.

A future multidimensional model is justified only after human data show separable dimensions and
adequate reliability. Until then, a single latent score would be a fabricated construct.

---

## 4. Minimum evidence ladder for any construct claim

| Level | Requirement | Current |
| --- | --- | --- |
| 0 | Implemented and deterministic | met for behavioural tasks |
| 1 | Content validity documented and reviewed | partially met; internal review only |
| 2 | Human pilot with completion, timing, and comprehension checks | not met |
| 3 | Reliability (internal consistency or test–retest) with uncertainty | not met |
| 4 | Convergent and discriminant validity against established tasks | not met |
| 5 | Criterion or intervention evidence with an active control | not met |
| 6 | Independent replication and external review | not met |

No construct in this registry is above Level 1. The platform's claim ceiling
`L1_BEHAVIORAL_ASSISTED` is consistent with this position.

---

## 5. Required updates before external use

1. Add citation-backed definitions and a reference list.
2. Freeze item-generation versions and record them in exports.
3. Run comprehension and difficulty pilots.
4. Estimate reliability with confidence intervals.
5. Register the confirmatory measurement model before collecting outcomes.
6. Have an independent reviewer audit the construct-to-task mapping.

This registry is a guardrail against overclaiming, not a validation certificate.
