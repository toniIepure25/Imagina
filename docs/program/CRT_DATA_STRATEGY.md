# CRT data strategy

**Status:** strategy only. No human CRT data exist, and no public dataset substitutes for the
confirmatory study.

## 1. The short answer

The CRT question requires **new human data** with:

- an experimentally induced latent source (`seen`, `imagined`, `described`, `new`);
- a fixed or observed sequence of source-diagnostic tests;
- a prospective prediction before the outcome;
- a source judgment and confidence;
- repeated occasions for the same participant.

No public dataset in this repository contains that joint structure. Public neuroimaging datasets
cannot answer a source-monitoring question by reanalysis alone.

## 2. Role of each data type

| Data | Role | Can support a CRT claim? |
|---|---|---|
| Synthetic simulations | design, SBC, recovery, power | no |
| Public neuroimaging datasets | methods, neural extension, benchmark | no |
| Pilot behavioural data | task feasibility, variance | no |
| Calibration N=80 | test-likelihood table | no; measurement only |
| Stage 1 confirmatory data | primary model comparison | yes, within the registered claim |
| Web/consumer data | none | no |

## 3. Why public datasets do not substitute

1. **No induced source.** Most imagery datasets do not manipulate whether an item was seen, imagined,
   described, or new.
2. **No diagnostic test sequence.** A passive viewing or imagery run does not contain the
   prediction–test–outcome loop.
3. **No prospective prediction.** Post-hoc confidence is not a prediction of a diagnostic consequence.
4. **Different construct.** Neural decoding of imagery content is not source attribution.
5. **No calibration table.** The source-by-test likelihood cannot be recovered from a dataset that
   never administered the tests.

A public dataset could be used for a **neural extension** or a methods comparison, clearly labelled as
such. It cannot be relabelled as CRT evidence.

## 4. Collection plan

| Stage | N | Data | Gate |
|---|---:|---|---|
| Calibration | 80 | behavioural, no neural | ethics, registration, PI |
| Stage 1 confirmatory | 480 recruited / 432 analysed | behavioural, no neural | calibration pass, frozen table |
| Neural extension (optional) | separate | EEG/fMRI | separate ethics and protocol |

No neural data are collected in the core CRT study. This keeps the privacy surface and the claim
ceiling narrow.

## 5. Governance

- Local-first storage; pseudonymous IDs; key held separately.
- No participant data in this repository, CI, issue trackers, or chat.
- Consent, DPIA, and retention follow
  [CRT_DATA_MANAGEMENT_PLAN.md](CRT_DATA_MANAGEMENT_PLAN.md) and
  [CRT_ETHICS_PACKAGE.md](CRT_ETHICS_PACKAGE.md).
- Calibration and confirmatory analysts are separated.
- The calibration table is frozen and hashed before main-study unblinding.

## 6. Sharing

- Open: code, synthetic benchmark, model specifications, figure scripts.
- Controlled: de-identified summary statistics and analysis code.
- Restricted: participant-level data under a data-use agreement.
- Never: consent records, keys, free-text identifiers.

## 7. Decision rule

If ethics, PI, calibration, or registration is missing, the correct status is **BLOCKED**. Do not
substitute a public dataset, a demo, or a synthetic run for the missing evidence.
