# IMAGINA Measurement Validity Matrix

**Scope:** the seven HYPERION behavioural tasks, the four core self-report items, confidence and
latency metadata, and the APIT retention/transfer measures.

**Status date:** Phase II Round 1.
**Evidence:** code inspection, deterministic generation tests, scoring tests, and the construct
registry. **No human psychometric data exist.**

Legend:

- **Met** — supported by code-level evidence only.
- **Partial** — some structural support, but no human evidence.
- **Not assessed** — no evidence.
- **Not claimed** — the platform explicitly does not make this claim.

---

## 1. Matrix

| Facet | C-ROT | C-NAV | C-SCENE | C-SOURCE | C-SEQ | C-FOLD | C-ASSEMBLY | Self-report |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Operational definition | met | met | met | met | met | met | met | met |
| Deterministic generation | met | met | met | met | met | met | met | n/a |
| Server-held answer key | met | met | met | met | met | met | met | n/a |
| Unique correct answer | met (Round 1) | met | partial | met | met | partial | partial | n/a |
| Content validity reviewed externally | not assessed | not assessed | not assessed | not assessed | not assessed | not assessed | not assessed | not assessed |
| Comprehension pilot | not assessed | not assessed | not assessed | not assessed | not assessed | not assessed | not assessed | not assessed |
| Internal consistency | not assessed | not assessed | not assessed | not assessed | not assessed | not assessed | not assessed | not assessed |
| Test–retest reliability | not assessed | not assessed | not assessed | not assessed | not assessed | not assessed | not assessed | not assessed |
| Alternate-form reliability | not assessed | not assessed | not assessed | not assessed | not assessed | not assessed | not assessed | not assessed |
| Inter-rater agreement | n/a | n/a | not assessed | n/a | n/a | n/a | n/a | n/a |
| Convergent validity | not assessed | not assessed | not assessed | not assessed | not assessed | not assessed | not assessed | not assessed |
| Discriminant validity | not assessed | not assessed | not assessed | not assessed | not assessed | not assessed | not assessed | not assessed |
| Criterion validity | not assessed | not assessed | not assessed | not assessed | not assessed | not assessed | not assessed | not assessed |
| Responsiveness to practice | not assessed | not assessed | not assessed | not assessed | not assessed | not assessed | not assessed | not assessed |
| Floor effects | not assessed | not assessed | not assessed | not assessed | not assessed | not assessed | not assessed | not assessed |
| Ceiling effects | not assessed | not assessed | not assessed | not assessed | not assessed | not assessed | not assessed | not assessed |
| Practice/fatigue control | partial (fixed baseline) | partial | partial | partial | partial | partial | partial | not assessed |
| Guessing control | nominal + random-response check | nominal + random-response check | partial | nominal + random-response check | partial | nominal + random-response check | nominal + random-response check | n/a |
| Measurement invariance | not assessed | not assessed | not assessed | not assessed | not assessed | not assessed | not assessed | not assessed |
| Missing-data handling | partial | partial | partial | partial | partial | partial | partial | partial |
| Calibrated uncertainty | not claimed | not claimed | not claimed | not claimed | not claimed | not claimed | not claimed | not claimed |

“Nominal chance” means the generator defines a chance value, not that human guessing has been
measured. A deterministic computational check now draws uniform random responses over 4,000–5,000
seeded items and confirms that observed accuracy matches the nominal chance for rotation, source
attribution, fold, assembly, and navigation within Monte Carlo error. This validates the scoring
implementation's chance floor, not human response bias, option attractiveness, or floor/ceiling
effects in participants.

---

## 2. Scoring and uncertainty by instrument

### Rotation

- **Score:** binary exact match.
- **Chance:** 0.5 by construction.
- **Uncertainty:** none reported per trial; the progress view reports a Beta-style point estimate
  and a Clopper-Pearson interval explicitly labelled descriptive, because adaptive selection and
  item dependence violate the independent-Bernoulli assumption.
- **Validity risk:** accuracy conflates perception, working memory, strategy, and rotation.
- **Round 1 change:** chiral-shape rejection ensures a unique answer. A 500-seed test checks that
  rotated items are not equal to the left grid and that their mirror is not a rotation.

### Navigation

- **Score:** exact final cell; 1 or 0.
- **Chance:** 1/25; endpoints are uniformly sampled, and a fixed-seed test caps the modal endpoint below 8%.
- **Validity risk:** text comprehension and counting dominate; a single cell gives no partial
  credit for near misses. Difficulty adds out-and-back excursions at the target, so forward load
  rises with difficulty while the endpoint remains uniform over the 24 non-start cells.
- **Uncertainty:** none per trial.

### Scene reconstruction

- **Score:** set F1 over `(object, attribute)` pairs.
- **Chance:** no single chance level is defined; the free-response F1 floor depends on item size and guessing strategy, so the API reports `chance_level: null` rather than zero.
- **Validity risk:** verbal fluency and typing; positions are not scored and are now disclosed.
- **Uncertainty:** none per trial; F1 is not a calibrated probability.

### Source attribution

- **Score:** binary seen/new.
- **Chance:** 0.5; study/probe balance is controlled by construction.
- **Validity risk:** one probe per trial is highly noisy; item memory is not source monitoring. The
  earlier UI showed the study list beside the probe, allowing visual search; the probe and response
  buttons are now hidden until the list is hidden.
- **Uncertainty:** none per trial.

### Sequence order

- **Score:** positional hits divided by max(expected length, produced length).
- **Chance:** no single chance level is defined for the binary outcome; the old 1/8 figure was the graded per-position floor, not the probability of passing the 0.8 threshold. The API reports `chance_level: null`.
- **Round 1 change:** extra symbols now reduce the score.
- **Validity risk:** glyph rendering, chunking, and working memory.

### Fold

- **Score:** exact four-choice match.
- **Chance:** 0.25 nominal, but options are not guaranteed equally attractive.
- **Round 1 change:** folds are restricted to occupied edges; a 300-seed test validates the
  sequence.
- **Validity risk:** layer order and paper thickness are not modelled; this is a simplified puzzle.

### Assembly

- **Score:** exact four-choice match.
- **Chance:** 0.25 nominal.
- **Validity risk:** option similarity and working-memory load are not calibrated.

### Self-report (vividness, control, comfort, agency, presence)

- **Score:** 0–10 single item.
- **Reliability:** unknown; single items are not a validated scale.
- **Use:** subjective context and safety, never an objective outcome.
- **Important:** a self-report of vividness is not a measure of neural content or imagery accuracy.

### Confidence and latency

- **Confidence:** 0–10; `trial_analysis` reports descriptive Brier (score) and five-bin ECE against the 0–1 trial score, while progress reports Brier (binary) against the `correct` flag. The two targets are labelled separately and are not interchangeable. These are scoring rules, not evidence that confidence is a validated metacognitive measure.
- **Latency:** milliseconds; contaminated by device, input method, and reading time.
- **Use:** descriptive process covariates, not ability.

---

### Difficulty policy

The generator accepts difficulties from 0.0 to 1.0. The adaptive policy deliberately caps its
target at 0.9 (`OPERATIONAL_DIFFICULTY_MAX`) so that a high-ability learner still receives some
headroom and the staircase does not claim a perfectly calibrated maximum. This operational cap is
not a measurement ceiling and does not change the generation range.

## 3. Discriminant-validity hazards

The following alternative explanations are plausible and have not been ruled out:

| Hazard | Affected constructs | Why it matters |
| --- | --- | --- |
| Reading comprehension | navigation, scene, sequence | a person who reads slowly may score lower without a spatial deficit |
| Working-memory span | rotation, sequence, fold, assembly | task demands overlap with general WM |
| Interface familiarity | all behavioural tasks | repeated exposure can improve performance independent of ability |
| Response bias | source, rotation | a tendency to choose one option inflates or deflates accuracy |
| Verbal labelling | scene, sequence, assembly | language strategy can substitute for imagery |
| Perceptual encoding | rotation, fold | the item is visible; poor perception looks like poor transformation |
| Fatigue and time of day | all | not manipulated or recorded |
| Expectancy | self-report, APIT | participants may report what they think is expected |
| Device and input | all | latency and typing differ by hardware |

No task currently includes a manipulation check that isolates the intended construct from these
alternatives.

---

## 4. Reliability plan (not yet executed)

| Study | Design | Minimum useful output |
| --- | --- | --- |
| Comprehension pilot | 8–12 adults, think-aloud, no outcome analysis | instruction clarity, item ambiguity, completion time |
| Internal consistency | ≥100 participants, all items | ordinal alpha or omega with interval |
| Test–retest | 2 occasions, 7–14 days, same items and alternate forms | ICC with confidence interval, practice effect |
| Convergent/discriminant | established rotation, spatial-span, scene-memory, source-memory tasks | correlation matrix, disattenuated correlations |
| Criterion | independent performance or observer rating where justified | prespecified association, not a composite |
| Responsiveness | randomized practice versus active control | effect with interval, retention, transfer |

These are proposals. They are not evidence and must not be reported as completed.

---

## 5. What may be said now

Allowed:

- “The platform administers deterministic behavioural tasks with server-side scoring.”
- “It reports task-specific descriptive performance and uncertainty, without a composite ability
  score.”
- “It is a research prototype; the tasks are not validated measures of imagination.”

Not allowed:

- “The platform measures imagination ability.”
- “Scores reflect neural imagery content.”
- “Practice improves imagery or clinical outcomes.”
- “The instrument is reliable or validated.”
- “A high score means strong mental imagery.”

---

## 6. Required updates before any validation claim

1. Freeze instrument versions and item banks.
2. Register the measurement model and primary endpoints.
3. Collect human data under approved ethics.
4. Estimate reliability and validity with uncertainty.
5. Test measurement invariance across relevant groups.
6. Independent review of scoring and construct mapping.
7. Publish negative or inconclusive results as well as positive ones.

Until then, this matrix supports **content and implementation auditing only**, not psychometric
validation.

---

## 7. Round 2 correction log

The following implementation-level threats were found and changed in the working tree. None of them
validates a construct; they remove shortcuts that made a task score uninterpretable.

| Task / metric | Threat found | Change |
| --- | --- | --- |
| Scene reconstruction | Fixed object-to-attribute map; a constant canonical list scored 0.667–0.889; object-only answers passed the binary threshold | Attributes drawn from a larger pool; score is pair F1 over exact object-attribute matches, and binary correctness requires the 0.6 pair-F1 threshold |
| Assembly | Final state equalled the displayed initial state for most 2- and 4-move items | Generation retries until the answer differs from the prompt |
| Navigation | Blocked-move annotations and omitted start pose | Blocked forwards are no longer displayed; the prompt states the start, facing, wall rule and row orientation |
| Fold | Punch always the centre | Punch sampled from the folded footprint |
| Sequence | Extra symbols were partially rewarded | Length-normalised score; binary correctness now requires the exact expected length |
| APIT transfer | Sequence/scene visible beside the answer field | Explicit hide step in both research surfaces |
| APIT difficulty | Adaptive staircase applied to baseline, transfer, and retention | Fixed 0.5 for outcomes; staircase only in practice |
| Progress trend | Newest-first order produced the wrong sign | Chronological sort before `late − early` |
| Confidence interval | Normal approximation anti-conservative at n=2–3 | Clopper–Pearson exact binomial interval; simulated coverage 99.2% at n=5 (conservative) |
| Binary posterior | Fractional scene/sequence scores summed as successes | Task `correct` flag drives the Beta; mean score is reported separately |
| Progress calibration | One missing confidence discarded the whole Brier score; graded tasks paired confidence with partial score | Pairwise Brier over available confidence+binary-correctness trials; `brier_observations` exposed |
| Empty binary evidence | Prior 50% was rendered as an estimate when no `correct` values existed | Binary estimate and interval hidden when `binary_observations = 0` |
| Policy coverage | Raw trial count could satisfy the floor without any binary correctness | Coverage floor counts `beta_n`; raw `coverage` and `binary_coverage` are both exposed |
| Phase contrast | Different task families compared | Restricted to a shared exercise family |

**Fixed in Round 109–110:** the summary now uses the task's binary `correct` flag. Fractional
F1/k-of-L scores remain available as `mean_score` but are no longer summed as Bernoulli successes.
The interval is a Clopper–Pearson exact binomial interval, not a likelihood for the continuous
score. It is conservative: a 2,000-replicate simulation at n=5, p=0.4 covered the true rate 99.2%
of the time. Chance labels are nominal and not empirically calibrated for every task variant.
These remain limitations,
not validation evidence.

### EIDOLON revision comparison and restore conflict semantics (Round 235)

`compare_world_revisions` reports object add/remove/move, ordering, per-object `interactive`,
name/time/weather, and palette/lighting/audio. `changed` is true for a reorder-only or presentation-only
edit; it is a structural diff, not a fidelity score. Restoring any revision older than the current
revision requires `expected_updated_at`; omission returns 409 rather than overwriting a newer edit.
Restore keeps the current name by design, so the new revision digest differs from the source digest;
since v042 each restored revision records `restored_from_revision` and `restored_from_digest`, making the
source verifiable. World export includes the current revision, content digest and updated_at, and import
regenerates the recipe and rejects a bundle whose digest does not match. The current revision summary
includes revision, updated_at and content_digest. These are specification-integrity controls, not
evidence about a person's imagination.

