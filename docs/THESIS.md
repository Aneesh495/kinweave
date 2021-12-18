# When a pedigree supports a relationship

A family relationship answer has three scopes. A recorded claim has a source and an assertion status. An exact graph answer follows from a specified projection of accepted claims. An inferred relationship weighs possibilities with assumptions about how the observations and sampled population arise. The first two are auditable independently of the third.

## Mathematical model

Let the accepted graph be a parent DAG. A path from person A to ancestor X has depth a, and a path from person B to X has depth b. Their interiors and starting vertices must share no node. The pair therefore joins at X rather than counting the higher continuation of an already-shared branch. For a and b at least two, the degree is min(a,b) minus one and removal is abs(a-b). At depth zero direct ancestry takes precedence. A depth of one leads to sibling or avuncular cases instead of a degree of zero. A nearest common ancestor has no common descendant in this projection. An eligible disjoint path pair may also reach a more distant shared ancestor via another branch. The result preserves both facts.

For a known ordered biological pedigree, kinship phi(i,j) is the probability that one allele drawn from each individual at a randomly considered locus is identical by descent under unrelated founders. For j preceding i, phi(i,j) is the mean of phi(parent1,j) and phi(parent2,j), treating missing parent slots as distinct founders. The diagonal is half of one plus the kinship of the parents. Inbreeding of i is twice the diagonal minus one. This calculation is about expectations. A millimorgan-scale recombinant segment and a detected cM estimate describe individual inheritance and measurement. [Coefficient code](../src/coefficient.rs), [analytical and exact tests](../tests/test_exact.py).

The evidence model includes relationship class C and a source reliability Q for each declared source group. It multiplies likelihoods within a quality state and then averages over group quality states. The prior comes from an explicitly declared illustrative sampling frame. After summing over classes and normalizing, the survey computes the expected entropy decrement of each next question divided by its burden. Skip removes no probability mass. Neither the prior nor the reliability table is estimated from a real cohort. [Evidence model](../kinweave/inference.py), [joint enumeration check](../tests/test_inference.py).

## What the studies can establish

The exact tests use path enumeration, exhaustive single-locus transmission for tiny pedigrees and known directed labels. The mixed example contains two collateral labels, a common parent pair and an unaccepted parent hypothesis. Subtracting the hypothesis changes the uncertainty record and leaves the documented paths available.

The research models learn from generated components with fixed splits, three independent initialization seeds and matching feature variants. The scoring code reports proper losses, subgroup results, selection precision and burden. The held-out sets share the generator and its assumptions. Missingness, correlated errors and ascertainment can differ in any practical use. Genetic summary units and thresholds differ across data collection methods. Published reports characterize overlap and bias, and leave real-person accuracy unverified here.

A field evaluation would require independently sourced labels on the fixed eligibility subset, explicit rights and family-level sampling. The real confident-degree criterion is blocked. No synthetic result satisfies it. The current interface separates exact graph deductions from illustrative weights and abstains from unique degree inference when reviewing partial evidence.

## Studies

- [Pedigree definition and path multiplicity](studies/01-paths.md)
- [Kinship and finite-locus simulation](studies/02-inheritance.md)
- [Observation dependence and priors](studies/03-likelihood.md)
- [Training and family-held-out design](studies/04-held-out.md)
- [Ascertainment and context ablation](studies/05-confounding.md)
- [Question utility and missing answers](studies/06-questions.md)
- [Confidence, selection and blocked real evaluation](studies/07-calibration.md)
- [Interchange, consent and reproducible evidence](studies/08-evidence.md)

- [Published close-relative record disagreement](studies/09-published-record-disagreement.md)

[Measured results and run identity](RESULTS.md) · [Research evidence review](RESEARCH_REVIEW.md)
