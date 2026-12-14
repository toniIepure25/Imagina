# IMAGINA Phase II — Human Validation Protocol

**Status:** draft for ethics and scientific review. No participants have been recruited, consented,
or measured. Nothing here is evidence of efficacy.

## 1. Studies

### Study A — HYPERION adaptive practice

**Question:** does adaptive task practice improve task-specific performance, retention, or transfer
relative to a credible active control?

- Design: parallel-group randomized controlled trial with a fixed-difficulty active control.
- Primary endpoint: held-out transfer task score at the end of practice.
- Secondary: delayed retention at 7 days, confidence calibration, dropout.
- Randomization: sealed permuted blocks, stratified by baseline score.
- Analysis: intention-to-treat mixed model with baseline covariate; report effect and interval.
- Power: simulation-based, not asserted here; no sample size is final until the analysis plan is
  frozen.

### Study B — EIDOLON intent-preserving construction

**Question:** does intent-preserving interactive construction improve fidelity and interaction
efficiency relative to conventional scene authoring?

- Primary: independent rater fidelity against a prespecified reference specification.
- Secondary: corrections, time on task, perceived control.
- Raters blind to condition.
- Do not describe reference-scene agreement as direct measurement of internal imagery.

### Study C — Integrated rehearsal

**Question:** does integrated preparation plus interactive rehearsal plus adaptive practice improve
public-speaking performance relative to control?

- Factorial or component-ablation design to separate repetition, virtual exposure, guided
  preparation, adaptive feedback, and expectancy.
- Primary: blinded presentation-quality rating.
- Secondary: self-rated anxiety, confidence calibration, withdrawal.
- The integrated workflow is not assumed superior.

## 2. Common requirements

- Ethics approval and institutional sign-off before any recruitment.
- Written informed consent; explicit non-clinical boundary; withdrawal without penalty.
- No deceptive suggestion, memory recovery, subliminal influence, or sleep disruption.
- Adverse-event reporting and stop criteria.
- Data-management plan with local storage, pseudonymization, retention, and deletion.
- Preregistration of primary endpoint, exclusions, and analysis.
- Independent analysis and publication of null results.

## 3. Feasibility before confirmatory

- 8–12 participants per study for usability and burden.
- Check recruitment, completion, missingness, and adverse events.
- Do not pool feasibility data into confirmatory estimates.

## 4. What this protocol is not

It is not an approved study, not a power guarantee, and not evidence that any module works.

## 5. Independent usability and accessibility protocol

**Status: protocol only; no independent audit has been conducted.** The automated Playwright
checks are not a substitute for this protocol.

### 5.1 Independence and roles

- At least one facilitator who did not implement the tested surfaces.
- A separate notetaker; sessions recorded only with explicit consent.
- No member of the implementation team scores task success or interprets barriers.
- Participants are not recruited from the implementation team or close colleagues.

### 5.2 Participants and inclusion

Target 10–12 participants per round, including:

- at least three screen-reader users (NVDA or JAWS on Windows; VoiceOver on macOS/iOS);
- at least two keyboard-only or switch-access users;
- at least two participants using 200% browser zoom;
- participants with varied prior experience with scene editors or cognitive tasks.

Exclusion: acute distress, photosensitivity risk, or inability to consent. Recruitment and
compensation require ethics approval and must follow the common requirements above.

### 5.3 Task script

Each participant attempts, in a counterbalanced order:

1. Create a session, read the consent and non-clinical boundary, and start it.
2. Complete one baseline trial and one training trial, then find the explanation of the metric.
3. Pause, refresh the page, resume, and confirm that no answer or progress is lost.
4. Record a reflection, answer the follow-up, and export the session.
5. In EIDOLON, construct a three-object scene from a written specification and correct one
   property without losing the other confirmed properties.
6. Find and start a non-clinical preparation protocol, pause it, and stop it.
7. Delete the session and confirm what was removed and what remains.
8. With a screen reader, complete the same critical path (create, trial, reflection, export).
9. With keyboard only, reach every control in the critical path and verify visible focus.

### 5.4 Measures

- Task success without assistance (binary, per task).
- Time on task and number of wrong turns.
- Critical errors: data loss, unrecoverable state, wrong-user exposure, blocked export/delete.
- Non-critical barriers: unclear label, missing focus indicator, unannounced state change,
  inaccessible chart, zoom clipping.
- Single Ease Question after each task; SUS or UEQ-S at the end.
- NASA-TLX only if burden is a study endpoint.
- Screen-reader verbosity notes and a transcript of announced names/roles/states.

### 5.5 Assistive-technology and viewport matrix

| Condition | Minimum coverage |
|---|---|
| Chromium + NVDA | Critical path and scene editor |
| Firefox + NVDA | Critical path |
| Safari + VoiceOver | Critical path, if hardware is available |
| Keyboard only | Every route in the script |
| 200% and 400% zoom | No horizontal scrolling for primary controls |
| Reduced motion | No non-essential animation; state changes remain announced |
| 360 px viewport | Critical path remains operable |

Real Safari, mobile hardware, and assistive-technology combinations must be reported only if
actually tested. Browser automation alone is not evidence for this matrix.

### 5.6 Pre-registered acceptance thresholds

- At least 80% of participants complete each critical-path task without assistance.
- Zero critical errors across all participants.
- No critical control is unreachable by keyboard or unnamed to a screen reader.
- Median SEQ at least 5/7 for each critical-path task.
- Every barrier is logged with route, control, assistive technology, and severity.

Failure to meet a threshold is a finding, not a reason to revise the threshold after data collection.

### 5.7 Data handling and reporting

- Store only pseudonymized notes and recordings on the local study machine.
- Do not upload participant data or recordings to public services.
- Report participant count, inclusion, exclusions, missing tasks, barriers, and negative findings.
- Do not generalize beyond the tested configurations or call the result clinical validation.
