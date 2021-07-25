"""Small, deliberately independent oracles for trees and single-locus inheritance."""

from collections import Counter
from fractions import Fraction
from itertools import product


def parent_lists(tree, social=False):
    people = {p["id"]: set() for p in tree["people"]}
    for edge in tree.get("links", []):
        if edge.get("status", "accepted") == "accepted":
            if edge["kind"] == "biological" or (social and edge["kind"] != "unspecified"):
                people[edge["child"]].add(edge["parent"])
    return people


def path_oracle(parents, a, b):
    """Enumerate all simple ancestry walks for small acyclic fixtures."""
    if len(parents) > 70:
        raise ValueError("Tiny fixture exceeds the reference path budget")

    def walks(start):
        yield (start,)
        for parent in parents[start]:
            for tail in walks(parent):
                yield (start, *tail)

    left, right = list(walks(a)), list(walks(b))
    common = {p[-1] for p in left} & {p[-1] for p in right}
    reachable = {p: {w[-1] for w in walks(p)} - {p} for p in common}
    nearest = common - set().union(*reachable.values())
    traces = {}
    for x, y in product(left, right):
        if x[-1] != y[-1] or len(set(x) & set(y)) != 1:
            continue
        depth_x, depth_y = len(x) - 1, len(y) - 1
        degree = min(depth_x, depth_y) - 1 if min(depth_x, depth_y) >= 2 else None
        removed = abs(depth_x - depth_y) if degree is not None else 0
        traces[x, y] = (degree, removed)
    return nearest, traces


def gene_drop_fraction(parents, left, right, *, max_bits=18):
    """Exhaustively enumerate one meiosis bit per inherited allele at one locus."""
    order, pending = [], dict(parents)
    while pending:
        before = len(order)
        for node, sources in list(pending.items()):
            if all(parent in order for parent in sources):
                order.append(node)
                del pending[node]
        if len(order) == before:
            raise ValueError("Cyclic reference pedigree")
    bits = sum(len(parents[node]) for node in order)
    if bits > max_bits:
        raise ValueError("Reference meiosis budget exceeded")
    total = 0
    for choices in product((0, 1), repeat=bits):
        alleles = {}
        choices = iter(choices)
        for node in order:
            sources = sorted(parents[node])
            inherited = [alleles[parent][next(choices)] for parent in sources]
            inherited.extend((node, i) for i in range(len(sources), 2))
            alleles[node] = tuple(inherited)
        a, b = Counter(alleles[left]), Counter(alleles[right])
        total += sum(count * b[tag] for tag, count in a.items())
    return Fraction(total, 4 * (2 ** bits))
