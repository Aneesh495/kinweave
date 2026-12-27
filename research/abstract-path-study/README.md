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

This is a scoped first milestone, not a relationship or external routing
tool. Subsequent milestones may add exact conditioned ordinal arithmetic,
independent bounded-table replay, and standalone local source packaging.
