"""Generate anonymous pedigrees and record observations with frozen family splits."""

import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack
from dataclasses import dataclass
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import random

from kinweave.inference import BY_KEY, CLASSES, QUESTION_SETS
from kinweave.inheritance import genomes, summarize

SEED = 1109
FULL_FAMILIES = 1300
QUICK_FAMILIES = 45
PAIRS_PER_FAMILY = 80
CONDITIONS = ("balanced", "sparse", "contradictory", "mixedAscertainment", "endogamy")


@dataclass(slots=True)
class Family:
    parents: list[tuple[int, ...]]
    years: list[int]
    generation: list[int]
    location: list[int]
    recorded: list[bool]
    living: list[bool]
    social: list[tuple[int, int]]
    condition: str


def family(rng: random.Random, condition: str) -> Family:
    pedigree = Family([], [], [], [], [], [], [], condition)

    def add(parents: tuple[int, ...], generation: int, location: int) -> int:
        index = len(pedigree.parents)
        year = 1850 + 26 * generation + rng.randrange(-6, 7)
        pedigree.years.append(year)
        pedigree.parents.append(parents)
        pedigree.generation.append(generation)
        pedigree.location.append(location if rng.random() > .21 else rng.randrange(7))
        pedigree.recorded.append(rng.random() > (.48 if condition == "sparse" else .22))
        mortality = min(.99, max(.02, (2026 - year - 38) / 65))
        pedigree.living.append(rng.random() > mortality)
        return index

    roots = [add((), 0, index % 3) for index in range(6)]
    branches = []
    for i, root in enumerate(roots[::2]):
        partner = roots[2 * i + 1]
        branches.extend(add((root, partner), 1, i) for _ in range(3))
    generation2 = []
    for i, parent in enumerate(branches):
        partner = add((), 1, i % 3)
        generation2.extend(add((parent, partner), 2, i % 3) for _ in range(2))
        if i % 3 == 0:
            generation2.append(add((parent, add((), 1, i % 3)), 2, i % 3))
    generation3 = []
    for i, parent in enumerate(generation2):
        if i % 2:
            continue
        if condition == "endogamy" and i % 3 == 0:
            partner = generation2[(i + 7) % len(generation2)]
        else:
            partner = add((), 2, i % 3)
        generation3.extend(add((parent, partner), 3, i % 3) for _ in range(2))
        if i % 5 == 0:
            adoptive = rng.choice(generation2)
            pedigree.social.append((generation3[-1], adoptive))
    for index, parent in enumerate(generation3[::3]):
        partner = add((), 3, index % 3)
        add((parent, partner), 4, index % 3)
        add((parent, partner), 4, index % 3)
    return pedigree


def all_walks(parents):
    paths = []
    for person, sources in enumerate(parents):
        record = defaultdict(list)
        record[person].append((0, 1 << person))
        for parent in sources:
            for ancestor, walks in paths[parent].items():
                record[ancestor].extend((depth + 1, mask | (1 << person)) for depth, mask in walks)
        paths.append(record)
    return paths


def measures(paths, a, b):
    shared = paths[a].keys() & paths[b].keys()
    depths = set()
    for ancestor in shared:
        for x, mask_a in paths[a][ancestor]:
            for y, mask_b in paths[b][ancestor]:
                if mask_a & mask_b == (1 << ancestor):
                    depths.add(tuple(sorted((x, y))))
    return depths


def truth(depths):
    kinds = set()
    for a, b in depths:
        if a == 0:
            kinds.add("direct")
        elif (a, b) == (1, 1):
            kinds.add("sibling")
        elif a == 1:
            kinds.add("avuncular")
        else:
            kinds.add(("cousin1", "cousin2", "cousin3plus")[min(2, a - 2)])
    if not kinds:
        return "unknown"
    return "mixed" if len(kinds) > 1 else next(iter(kinds))


def choose_pairs(pedigree, rng):
    walks = all_walks(pedigree.parents)
    pools = {label: [] for label in CLASSES}
    for a, b in combinations(range(len(walks)), 2):
        distances = measures(walks, a, b)
        pools[truth(distances)].append((a, b, distances))
    for bucket in pools.values():
        rng.shuffle(bucket)
    sequence = [label for label in CLASSES if label != "unknown"] + ["unknown"] * (4 if pedigree.condition == "mixedAscertainment" else 2)
    result = []
    while len(result) < PAIRS_PER_FAMILY:
        if not any(pools.values()):
            raise ValueError("Synthetic family exhausted its pair pool")
        for label in sequence:
            if pools[label] and len(result) < PAIRS_PER_FAMILY:
                result.append((label, *pools[label].pop()))
    rng.shuffle(result)
    return result


def ancestors_at(parents, node, level):
    current = {node}
    for _ in range(level):
        current = {parent for child in current for parent in parents[child]}
    return current


def observed(pedigree, a, b, rng):
    present_a, present_b = pedigree.recorded[a], pedigree.recorded[b]
    at = lambda node, level: ancestors_at(pedigree.parents, node, level)
    truths = {
        "parents": bool(at(a, 1) & at(b, 1)),
        "grandparent": bool(at(a, 2) & at(b, 2)),
        "greatGrandparent": bool(at(a, 3) & at(b, 3)),
        "sameGeneration": pedigree.generation[a] == pedigree.generation[b],
        "olderAncestor": bool((at(a, 3) | at(a, 4)) & (at(b, 3) | at(b, 4))),
    }
    answers = {}
    bad_source = rng.random() < (.30 if pedigree.condition == "contradictory" else .11)
    availability = .61 if present_a and present_b else .34
    if pedigree.condition == "sparse":
        availability *= .55
    for key in QUESTION_SETS:
        p = .87 if truths[key] else .09
        if bad_source:
            p = 1 - p if key in ("parents", "grandparent", "greatGrandparent") else .55
        value = "yes" if rng.random() < p else "no"
        can_answer = rng.random() < availability / BY_KEY[key].burden
        answers[key] = value if can_answer else "skip"
    weak = int(pedigree.location[a] == pedigree.location[b])
    if pedigree.condition in ("mixedAscertainment", "endogamy"):
        weak = int(rng.random() < .45)
    gap = abs(pedigree.years[a] - pedigree.years[b]) if present_a and present_b else None
    return answers, weak, gap


def split(family_id, seed):
    block = int(sha256(f"{seed}:component:{family_id}".encode()).hexdigest()[:8], 16) % 100
    return "train" if block < 65 else "validation" if block < 82 else "test"


def generate(directory: Path, *, profile: str, seed: int = SEED):
    directory.mkdir(parents=True, exist_ok=True)
    names = ("pairs.jsonl", "families.jsonl")
    if any((directory / name).exists() for name in names):
        raise ValueError("Simulation output already exists")
    count = FULL_FAMILIES if profile == "full" else QUICK_FAMILIES
    report = Counter()
    temporary = [directory / (name + ".partial") for name in names]
    owned = []
    try:
        # Exclusive opens are intentional: an interrupted or concurrent writer
        # may own either path. Clean up only files opened by this call.
        with ExitStack() as files:
            output = files.enter_context(temporary[0].open("x"))
            owned.append(temporary[0])
            families = files.enter_context(temporary[1].open("x"))
            owned.append(temporary[1])
            for index in range(count):
                rng = random.Random(seed + 87613 * index)
                condition = CONDITIONS[index % len(CONDITIONS)]
                pedigree = family(rng, condition)
                pairs = choose_pairs(pedigree, rng)
                inheritance = genomes(pedigree.parents, random.Random(seed ^ (91753 * index + 9)))
                family_id = f"synthetic-{seed}-{index}"
                cohort = split(family_id, seed)
                families.write(json.dumps(dict(id=family_id, split=cohort, condition=condition,
                                               parents=pedigree.parents, social=pedigree.social), separators=(",", ":")) + "\n")
                for rank, (label, a, b, _) in enumerate(pairs):
                    answers, weak, gap = observed(pedigree, a, b, rng)
                    visibility = rng.random() < .65
                    ibd = summarize(inheritance[a], inheritance[b]) if visibility else None
                    record = dict(id=f"{family_id}.{rank}", family=family_id, split=cohort, classId=label,
                                  condition=condition, pair=[a, b], answers=answers, weak=weak, gap=gap,
                                  transmission=None if ibd is None else [ibd.total_cm, ibd.longest_cm, ibd.count],
                                  source="kinweave-synthetic-v1", truthLevel="pedigree", eligibleLiving=pedigree.living[a] and pedigree.living[b])
                    output.write(json.dumps(record, separators=(",", ":"), allow_nan=False) + "\n")
                    report[cohort] += 1
        for path, name in zip(temporary, names):
            path.replace(directory / name)
            owned.remove(path)
    finally:
        for path in owned:
            path.unlink(missing_ok=True)
    return {"families": count, "pairs": sum(report.values()), "splitCounts": dict(report), "seed": seed}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--profile", choices=("quick", "full"), default="quick")
    args = parser.parse_args()
    print(json.dumps(generate(args.directory, profile=args.profile), indent=2))


if __name__ == "__main__":
    main()
