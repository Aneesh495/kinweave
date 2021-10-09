# Pedigree definition and path multiplicity

A pedigree query can ask for the nearest shared ancestor, the shortest relation, or every relation supported by a disjoint path pair. These definitions coincide in a single chain and diverge under collapse. Intersection of two reachability sets gives all common ancestors. A common ancestor is dominated when it has a child in the intersection. The full common set is upward closed, so checking these immediate children removes every common ancestor that has a lower common descendant.

The Fern and Vale fixture reaches Iona and Silas by sibling branches. The same people independently reach Hollis by longer branches. It therefore produces three trace pairs and two displayed labels. The independent implementation enumerates tiny paths recursively and compares the endpoints, exact degrees and removals. Reversing the inputs swaps the trace sides. A directional ancestor label changes meaning as expected.

One shared known parent is compatible with two shared parents when a slot is unknown. A half label requires two accepted biological parents on both sides and exactly one shared. Reaching the same older ancestor through an already-shared individual fails the disjoint path rule. This distinguishes a duplicate trace from a genuinely separate branch.

The production cap can truncate enumeration while the nearest set remains exact. The interface shows a truncation warning. [Native graph](../../src/graph.rs), [reference](../../kinweave/reference.py), [fixtures](../../tests/test_exact.py).
