# Research evidence review

This review traces each study to the evidence used for its conclusion. The review covers exact graph correctness, synthetic experiments and one published aggregate comparison. Gate G09 owns the separate requirement for predictive validation on real, independently adjudicated pairs.

| Study | Evidence reviewed | Boundary carried into the conclusion |
| --- | --- | --- |
| [Pedigree paths](studies/01-paths.md) | Independently enumerated traces and the mixed-branch walkthrough | Reported degree is conditional on the projected records and path limits. |
| [Inheritance and kinship](studies/02-inheritance.md) | Mendelian single-locus enumeration, tracked transmitted spans and disputed graph alternatives | A pedigree coefficient and the observed segment length answer different questions. |
| [Observations and priors](studies/03-likelihood.md) | Joint enumeration, seeded sampling, misplaced independence comparison and identical-input replay | Prior and source-quality parameters describe an illustrative population. |
| [Family-held-out design](studies/04-held-out.md) | Frozen family manifest, nine final fits, raw held-out predictions and source hash | Families share simulation assumptions even when their records are disjoint. |
| [Context and ascertainment](studies/05-confounding.md) | Paired family comparisons, matched feature variants, five condition strata and exact duplicate stress | Weak synthetic context can improve aggregate loss while making a subgroup worse. |
| [Question utility](studies/06-questions.md) | Same latent answers for both policies, independent question-ranking replay and family bootstrap | Burden units were assigned by design and do not measure actual interview time. |
| [Calibration](studies/07-calibration.md) | Diagonal reliability summaries, selective coverage, grouped lower precision bounds and unsupported degree labels | The synthetic study cannot establish the real confident-degree threshold. |
| [Interchange and consent](studies/08-evidence.md) | Browser import and restore, original GEDCOM payload, field mapping review and backup restoration | The original file and exports remain sensitive once a user saves them. |
| [Published disagreement](studies/09-published-record-disagreement.md) | Three attributed category totals and review of the published method | Published aggregate row counts lack questionnaire inputs and independent family groups. |

The [thesis](THESIS.md) defines the graph and likelihood models together and identifies the assumptions behind each conclusion. The [results](RESULTS.md) record the source-bound run identities and separate earlier results from the follow-up.
