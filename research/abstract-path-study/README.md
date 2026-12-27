# Descending abstract path pairs

An isolated native Rust combinatorics study over **artificial integer labels**.
It has no application-record adapter, link to the production graph or
inference code, or external inputs. Label zero is a fixed common terminal;
the two distinct starts are nonzero. Every edge strictly decreases its
label. Path pairs are ordered and share no label except zero.

The exact recurrence advances the larger head. Previously discarded labels
are larger than both current heads; descending paths cannot revisit them.
A move onto the other head is invalid except at zero. The recurrence
accumulates a bivariate polynomial whose coefficient at (i,j) counts
path pairs of those lengths. Memoization uses at most 24² head pairs,
with at most 24² possible length cells per pair. Arithmetic is bounded:
each individual path corresponds to a subset of at most 23 labels, so
the number of ordered pairs is below 2^46.

The initial independent literal oracle enumerates 1,096 artificial DAGs
through five labels, 6,344 unordered start-pair cases (both orderings checked)
and 3,594 disjoint path pairs in the canonical ordering. A complete
24-label graph begun at 23 and 22 has 3^21 = 10,460,353,203 path pairs,
since each non-start, nonterminal label belongs to neither path or one
of the two paths. Native regression command:

    cargo test --locked --test abstract_disjoint_path_study

This is a bounded mathematical study, not a relationship or external routing tool.


## Conditioned ordinal arithmetic

An ordinal fixes the two ordered path lengths. At each step the larger
current head determines which path advances. The successive target labels
form an interleaved word; lexicographic ordering of this word is the
canonical order, not an ordering of two independently concatenated paths.
The suffix length polynomial supplies the mass in each possible next-label
block. Unrank subtracts earlier blocks; rank adds the same masses and
rejects impossible labels, lengths, absent populations and extra moves.
A shared memo is retained within each query.

The independent literal oracle sorts enumerated disjoint path pairs by
their interleaved words. It checks 3,594 literal rank/unrank inverses and
3,450 one-past-end rejections. In the complete 24-label case, all 253
length cells match the multinomial distribution
C(21,a) C(21-a,b), for edge lengths (a+1,b+1). The (8,8) class alone
contains 399,072,960 ordered pairs; endpoint and midpoint ordinal
round-trips are checked.

The isolated arithmetic is not an operational route planner, a graph
query over real records, or a production relationship/inference API.


## Offline source kit and executable

Only built-in complete descending artificial label sets (3..24 labels) are
available through the command: there is no input for an external graph,
personal record, or operational path. Compile without dependencies:

    rustc --edition=2021 research/abstract-path-study/main.rs -o /tmp/abstract-path-study
    /tmp/abstract-path-study counts 24
    /tmp/abstract-path-study unrank 24 8 8 199536480
    /tmp/abstract-path-study benchmark 12

The `counts N` command prints the total and every nonzero ordered length
coefficient. `unrank N I J R` prints a canonical interleaved word; pass its
labels to `rank N I J MOVES` to recover the zero-based ordinal. Invalid
dimensions, absent ordinals and malformed words return status 2 without
partial output.

Build a deterministic source-only archive:

    python3 research/abstract-path-study/package.py /tmp/abstract-path-study.tar.gz

It preserves exact source bytes, the repository MIT license, normalized metadata and SHA-256 manifest.
The standalone installation test extracts into a fresh directory, verifies
every manifest member, reproduces identical archive bytes, compiles the
native mathematical oracle and CLI from that directory, and checks valid
and rejected artificial commands. No application runtime is included.

The benchmark is explicitly restricted to complete artificial sets through 12 labels. It independently enumerates the three possible assignments of each unused label and compares every polynomial coefficient against the recurrence. It prints measured native and literal enumeration times, without claiming a portable speed ratio. At 12 labels this checks 19,683 assignments and 55 distinct cells. The ordinary quick campaign retains its original tests; a named hosted verification also exercises the fresh-extraction source kit directly.

## Independent closed-form ordinal certificate

For complete artificial descending labels with two positive heads a>b, choose the second path's j-1 internal labels from the b-1 labels below its head. Choose the first path's i-1 internal labels from the remaining a-2-(j-1) labels strictly below its head (excluding the second head). Thus the coefficient is the product of two binomial coefficients, independent of the memoized recurrence. A zero head permits only a zero remaining length; a single positive head has the ordinary subset count. This also handles swapping the ordered heads.

The command `certify N I J R MOVES` checks a claimed ordinal R by summing independently computed earlier blocks and rejecting an invalid or altered word or ordinal; its receipt contains the complete population and rank. No arbitrary graph-file input exists. The native tests compare 26,389 small suffix length cells (both orders) with the recurrence, all 253 cells in the largest complete fixture, every one of 364 small complete-fixture words and four large ordinals. Relocated verification compiles both independent Rust test files and rejects changed claims.
