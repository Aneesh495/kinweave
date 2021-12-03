# Published close-relative record disagreement

Lowe et al. compared reported close relationships with estimated identity by descent in an extended founder pedigree. We transcribed aggregate counts from Table 2 for the stratum where both people had measurements. The paper makes the table available under a Creative Commons Attribution License. Kinweave uses the three category totals without collecting any individual records or genotypes. [Article and license](https://doi.org/10.1371/journal.pgen.1000365), [published table](https://doi.org/10.1371/journal.pgen.1000365.t002)

| Relationship as reported | Confirmed | Conflicting | Conflicting among originally reported |
| --- | ---: | ---: | ---: |
| Parent and child | 2,553 | 2 | 0.08% |
| Full siblings | 4,147 | 72 | 1.71% |
| Half siblings | 351 | 72 | 17.02% |

The calculation divides conflicting reports by the sum of conflicting and confirmed reports. It keeps newly discovered relationships out of that denominator. There are 146 conflicts among 7,197 originally reported row entries across the three strata. These are counts in the paper's relation rows and may share individuals and pedigree branches. The linked population and lack of independent family-level units rule out a precision or confidence claim for Kinweave.

The study compares reported relationships with a separate measurement method for close relatives. It does not supply per-pair inputs to the Kinweave questionnaire, cousin labels, a partial-document subset or a household sampling frame with independent family units. The contrast explains why accepting all reported parentage at face value would be unsafe in this cohort. It supplies zero prospectively held-out predictive calibration pairs and leaves the real calibration gate blocked.

Run `python3 -m kinweave.aggregate` for the arithmetic and the hash of the [transcribed data](../../examples/aggregate/kosrae-table-2.json).
