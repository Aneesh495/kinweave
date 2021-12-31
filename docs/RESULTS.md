# Full synthetic campaign

Run **kinweave-full-v2-r1** executed from clean source commit [15e909f](https://github.com/Aneesh495/kinweave/commit/15e909fca5e4bd8b9f239915dfc74b44722d647d). The SHA-256 of its verified manifest is `a2be0b797d9fe05cabe2089a0c0f6b7816d6d104fcf531c188b3beb15bcfd7b4`. The saved run includes the full verification bundle, and the release asset includes synthetic raw records and model files.

## Relationship and editor checks

The documented demo contains first-cousin routes through Iona and Silas and a second-cousin route through Hollis. The modeled kinship coefficient is 9/128. Removing the disputed claim preserves the three documented paths. After one informative answer, the leading model weight is approximately 29.6% and the assessment abstains. Seven browser journeys passed, including narrow viewport keyboard use, private file restore, backup history restoration, storage migration and concurrent tab recovery.

The native load profile ran 30 batches of 32 queries on a synthetic graph of 10,000 people. Median batch time was 52.8 ms and p95 was 78.3 ms on the measured Apple M2 host. The benchmark includes process launch and JSON, validation, projection, queries and replay after an edge removal. It is not a browser response-time benchmark. [Benchmark code](../kinweave/bench.py)

## Held-out predictions

The campaign generated 104,000 pairs from 1,300 components. It assigned 65,200 pairs to training, 19,120 to validation and 19,680 to test. The test includes 246 components. The figures use binary64 model calculations and the same frozen set of held-out families for all fits.

| Predictor | Fit grouping | Held-out log loss | Held-out accuracy |
| --- | --- | --- | --- |
| Original records-only network | 3 starts | 1.576 to 1.577 | 36.9% to 37.1% |
| Records plus weak context | 3 starts | 1.557 to 1.559 | 37.8% to 37.9% |
| Records plus simulated sharing | 3 starts | 0.796 to 0.800 | 68.4% to 68.8% |
| Bayesian, record-review prior | Exact | 1.931 | See raw metrics |
| Declared record-review prior alone | Baseline | 2.017 | See raw metrics |

The weak-context model improves mean aggregate log loss, but its loss increases under mixed ascertainment and endogamy compared with records-only. The model using simulated sharing improves this synthetic benchmark with large changes in evidence availability. Neither result establishes field accuracy. The broad prior changes mean total variation by 0.364 compared with the record-review model. Treating every source as independent changes mean total variation by 0.005 and increases Bayesian log loss from 1.931 to 1.936. [Scoring and ablations](../kinweave/evaluate.py)

## Questions and abstention

Adaptive questioning costs 3.337 burden units on average, compared with 3.700 for fixed order. Log loss decreases from 1.9839 to 1.9624, a 0.0215 change above the fixed 0.02 experiment threshold. The paired simulation contains missing responses. The protocol assigns question costs. Human response times were outside the study. [Question model](../kinweave/inference.py), [experiment protocol](EXPERIMENT_PLAN.md)

There are 14,946 synthetic pairs with one to three observed answers. All records-only fits retain zero exact degree predictions at 0.95 confidence. The seed-11 simulated-sharing fit retains 51 pairs, or 0.34%. Its observed precision is 98.0% and its grouped one-sided lower bound is 94.3%. The synthetic selective tier falls short of the target coverage. Real evaluation remains blocked by the lack of independently verified and permissioned data.

## Verification

The verifier replayed 48 held-out posterior probes, recalculated proper scores from saved vectors, checked family partitions, recomputed independent fixture paths and inheritance spans, and rejected five rehashed semantic changes and three integrity/source defects. The full command and strict verifier report the real evaluation gate as blocked. [Verifier](../kinweave/verify.py), [control runner](../kinweave/controls.py), [reproduction](RUNBOOK.md)

## Follow-up v3

Run **kinweave-full-v3-r1** executed from clean source [2427851](https://github.com/Aneesh495/kinweave/commit/2427851657fa2e3432e382755e480fdd61aa3659). The preserved manifest SHA-256 is `3a9cacf4e2c641a52e0f301b1e8fe4fbe916ecb2fe94ebfcc66b2d53101740e9`. Its frozen data hash matches v2, with 104,000 pairs and 19,680 held-out pairs across 246 families. It retrained nine models from the previous protocol. The follow-up provides new evidence for G10 and G15 while G09 is blocked for real predictive calibration. [Protocol](EXPERIMENT_PLAN.md), [research review](RESEARCH_REVIEW.md)

### Duplicate reports and context

Identical-source replay changed zero of 16,642 eligible held-out posteriors. In the counterfactual that counted the copy as an independent source, mean total variation was 0.1165. The guarded maximum was zero in all five generator conditions. The independent verifier repeated the posterior calculation, rebuilt family bootstrap intervals, and checked a rehashed false duplicate-sensitivity result.

The weak cue reduced log loss overall by 0.0187 with a paired family bootstrap interval of [0.0133, 0.0243] for the improvement. It increased loss by 0.0216 in mixed ascertainment and 0.0257 under endogamy. Their intervals for the increases were [0.0145, 0.0275] and [0.0209, 0.0305]. The cue remains outside the interactive inference path. Simulated sharing reduced loss by 0.7774 overall with interval [0.7654, 0.7891] and is still a synthetic fit comparison. [Context study](studies/05-confounding.md)

### Source-aware questions

The revised adaptive survey ranks questions conditional on their planned source group. Average burden was 3.430 versus 3.700 for fixed ordering. Its mean log loss improved by 0.0176 over fixed, with interval [0.0138, 0.0212]. The point estimate fell short of the 0.02 practical improvement threshold. The v2 policy's 0.0215 improvement remains recorded in its own run. [Question study](studies/06-questions.md)

### Editor, scope and verification

The editor reports an exact pedigree coefficient range over exhaustively enumerated declared alternatives, or an observed range when search is bounded. A user can resolve an exclusive group in one undoable revision. GEDCOM import now identifies recognized tags whose values were omitted from the mapped tree and keeps the original source text available. Nine browser tests covered these flows, including redacted export during a pending assessment. The verifier checked eleven rejected bundles, including the amended interval and range controls.

Published close-relative data establish a separate descriptive comparison. The study reports 146 conflicting entries among 7,197 originally reported entries in the selected rows. It includes no Kinweave question answers or independent cousin-degree predictions. Strict acceptance still rejects the missing real calibration panel. [Documented aggregate comparison](studies/09-published-record-disagreement.md)

The native benchmark completed 30 batches of 32 queries on a synthetic graph of 10,000 people. Median batch time was 52.9 ms and p95 was 57.8 ms in this run. Use the recorded executable checkout to reproduce or verify the full run with the commands in the [runbook](RUNBOOK.md).
