"""Independently verify a preserved Kinweave run and replay frozen probes."""

import argparse
from collections import Counter, defaultdict
import hashlib
from functools import lru_cache
from itertools import product
import json
import math
from pathlib import Path
import random
import sys

from kinweave.controls import CASES
from kinweave.evidence_format import fingerprint, index, json_lines, source
from kinweave.inference import BY_KEY, CLASSES, PRIORS, QUALITY, QUESTION_SETS, RELIABILITY, posterior
from kinweave.inheritance import LENGTHS, genomes
from kinweave.native import ROOT
from kinweave.reference import parent_lists, path_oracle
from kinweave.simulate import FULL_FAMILIES, PAIRS_PER_FAMILY, QUICK_FAMILIES, SEED

VARIANTS = ("records", "weak_context", "simulated_dna")
MODEL_SEEDS = (11, 29, 63)
MODELS = tuple(f"{variant}-{seed}" for variant in VARIANTS for seed in MODEL_SEEDS)
PREDICTORS = set(MODELS) | {"declared_prior", "bayesian", "bayesian_broad", "bayesian_separate", "adaptive", "fixed"}
PROBE_FAMILY_INDICES = frozenset((0, 2, 6, 9, 15, 21, 26, 38, 41, 52, 101, 219, 541, 1255))


class Rejection(ValueError):
    pass


def need(test, message):
    if not test:
        raise Rejection(message)


def read(directory, name):
    return json.loads((directory / name).read_text())


def approximately(left, right, tolerance=1e-9):
    return math.isclose(left, right, abs_tol=tolerance, rel_tol=tolerance)


def probabilities(vector):
    need(isinstance(vector, list) and len(vector) == len(CLASSES)
         and all(type(x) in (float, int) and math.isfinite(x) and 0 <= x <= 1 for x in vector)
         and approximately(sum(vector), 1, 2e-9), "Invalid posterior distribution")


def enumerated_evidence(observations, population, grouped=True):
    groups = {}
    for key, value in observations:
        if value == "skip":
            continue
        group = "sourced" if grouped and key in ("parents", "grandparent", "greatGrandparent") else key
        groups.setdefault(group, []).append((key, value))
    result = []
    for cls, prior in enumerate(PRIORS[population]):
        mass = 0.
        for qualities in product(range(len(QUALITY)), repeat=len(groups)):
            weight = prior
            for group, quality in zip(groups.values(), qualities):
                weight *= QUALITY[quality]
                for key, value in group:
                    p = BY_KEY[key].positive[cls]
                    r = RELIABILITY[quality]
                    weight *= r * (p if value == "yes" else 1 - p) + (1 - r) * (1 - p if value == "yes" else p)
            mass += weight
        result.append(mass)
    return result


def posterior_replay(observations, population, grouped=True):
    result = enumerated_evidence(observations, population, grouped)
    return [x / sum(result) for x in result]


SOURCE_QUESTIONS = ("parents", "grandparent", "greatGrandparent")


@lru_cache(maxsize=512)
def expected_question(steps):
    asked = {key for key, _ in steps}
    population = "record_review"
    start = posterior_replay(steps, population)
    entropy = lambda v: -math.fsum(p * math.log2(p) for p in v if p > 0)
    priorities = []
    for key in BY_KEY.keys() - asked:
        # Evaluate the observations by explicitly summing the evidence likelihood
        # over each relationship and source-quality assignment.
        masses = [enumerated_evidence((*steps, (key, value)), population) for value in ("yes", "no")]
        total = math.fsum(masses[0]) + math.fsum(masses[1])
        expected = math.fsum(math.fsum(v) / total * entropy([p / math.fsum(v) for p in v]) for v in masses)
        priorities.append(((entropy(start) - expected) / BY_KEY[key].burden, key))
    return sorted(priorities, key=lambda item: (-item[0], item[1]))[0][1]


@lru_cache(maxsize=512)
def replay_duplicate(observations):
    kept = [(key, answer) for key, answer in observations if answer != "skip"]
    if not kept:
        return None
    entries = [{"key": key, "value": value, "group": "sourced" if key in SOURCE_QUESTIONS else key}
               for key, value in observations]
    repeated = next(row for row in entries if row["value"] != "skip")
    base = posterior_replay(observations, "record_review")
    assert_vector(posterior([*entries, repeated.copy()]), base, "Repeated observation changed guarded posterior")
    single = posterior_replay(kept[:1], "record_review")
    raw = [p * q / prior for p, q, prior in zip(base, single, PRIORS["record_review"])]
    total = math.fsum(raw)
    return math.fsum(abs(p - q / total) for p, q in zip(base, raw)) / 2


def paired_interval(group):
    from numpy.random import default_rng

    totals = [math.fsum(values) for values in group.values()]
    counts = [len(values) for values in group.values()]
    draws = default_rng(845).integers(0, len(group), size=(1000, len(group)))
    sampled = sorted(math.fsum(totals[i] for i in draw) / sum(counts[i] for i in draw) for draw in draws)

    def percentile(fraction):
        place = fraction * (len(sampled) - 1)
        low = int(place)
        return sampled[low] + (place - low) * (sampled[low + 1] - sampled[low])

    return percentile(.025), percentile(.975)


def check_stress(metrics, groups, paired):
    duplicates = metrics["duplicateObservationStress"]
    need(set(duplicates) == set(groups), "Duplicate replay cohort mismatched")
    for condition, values in groups.items():
        row = duplicates[condition]
        need(row["pairs"] == len(values) and row["maxGuardedTotalVariation"] == 0
             and approximately(row["meanIndependentReplayTotalVariation"], math.fsum(values) / len(values)),
             "Duplicate observation sensitivity mismatch")
    comparisons = metrics["pairedFamilyComparison"]
    need(set(comparisons) == set(paired), "Paired comparison list mismatch")
    for name, cohorts in paired.items():
        need(set(comparisons[name]) == set(cohorts), "Paired comparison cohort mismatch")
        for condition, group in cohorts.items():
            row = comparisons[name][condition]
            n = sum(len(values) for values in group.values())
            avg = math.fsum(math.fsum(values) for values in group.values()) / n
            lower, upper = paired_interval(group)
            need(row["pairs"] == n and row["families"] == len(group)
                 and approximately(row["deltaLogLoss"], avg)
                 and approximately(row["lower95"], lower) and approximately(row["upper95"], upper),
                 "Paired family result mismatch")


def learned_replay(row, model):
    dictionary = {"yes": [1, 0], "no": [0, 1], "skip": [0, 0]}
    raw = [x for key in QUESTION_SETS for x in dictionary[row["answers"][key]]]
    gap = row["gap"]
    raw += [min(gap, 130) / 30 if gap is not None else 0, int(gap is None)]
    if model["variant"] == "weak_context":
        raw.append(row["weak"])
    if model["variant"] == "simulated_dna":
        measured = row["transmission"]
        raw.extend([math.log(1 + x) for x in measured] if measured is not None else [0., 0., 0.])
        raw.append(int(measured is None))
    scaled = [(value - mean) / sd for value, mean, sd in zip(raw, model["mean"], model["scale"], strict=True)]
    w, b, v, c = model["parameters"]
    columns = list(zip(*w, strict=True))
    need(len(columns) == len(b) == len(v) and len(columns[0]) == len(scaled), "Wrong model shape")
    activated = [math.tanh(bias + math.fsum(x * y for x, y in zip(scaled, column, strict=True)))
                 for bias, column in zip(b, columns, strict=True)]
    scores = [bias + math.fsum(a * x for a, x in zip(activated, column, strict=True))
              for bias, column in zip(c, zip(*v, strict=True), strict=True)]
    weights = [math.exp((score - max(scores)) / model["temperature"]) for score in scores]
    return [weight / sum(weights) for weight in weights]


def assert_vector(preserved, expected, message):
    probabilities(preserved)
    need(len(preserved) == len(expected) and all(approximately(x, y) for x, y in zip(preserved, expected)), message)


def biological_class(paths):
    categories = set()
    for (left, right), (degree, _) in paths.items():
        x, y = sorted((len(left), len(right)))
        if x == 1:
            categories.add("direct")
        elif y == 2:
            categories.add("sibling")
        elif x == 2:
            categories.add("avuncular")
        else:
            categories.add("cousin1" if degree == 1 else "cousin2" if degree == 2 else "cousin3plus")
    return next(iter(categories)) if len(categories) == 1 else ("mixed" if categories else "unknown")


def audit_walkthrough(directory):
    sample = json.loads((ROOT / "examples/fern-vale.json").read_text())
    equivalences = read(directory, "WALKTHROUGH.json")
    nodes = parent_lists(sample)
    lcas, traces = path_oracle(nodes, "juniper", "elodie")
    for phase, disputed in (("before", 1), ("after", 0)):
        result = equivalences[phase]
        need(set(result["lcas"]) == lcas, "False common ancestor")
        saved = {}
        for path in result["paths"]:
            left, right = tuple(path["left"]), tuple(path["right"])
            need(path["ancestor"] == left[-1] == right[-1] and (left, right) in traces, "False ancestor path")
            need((left, right) not in saved, "Duplicated ancestry path")
            saved[left, right] = (path["degree"], path["removed"])
            expected_label = "1st cousin" if traces[left, right][0] == 1 else "2nd cousin"
            need(path["relation"] == expected_label, "Impossible exact relationship label")
        need(saved == traces and not result["truncated"] and result["disputedAncestralLinks"] == disputed,
             "Inconsistent walkthrough path or revision result")
    alternatives = equivalences["assumptions"]
    bounds = alternatives["kinshipRange"]
    # The two grandparents on the first path contribute 1/16 together.
    # The single common great-grandparent on the second contributes 1/128.
    # The disputed parent leads to neither shared branch.
    expected_phi = 1 / 16 + 1 / 128
    need(alternatives["method"] == "enumeration" and alternatives["attempted"] == 2
         and sorted(case["assumed"] for case in alternatives["cases"]) == [[], ["claim-opal"]]
         and all(case["kinshipPhi"] == expected_phi for case in alternatives["cases"])
         and bounds == {"minimumPhi": expected_phi, "maximumPhi": expected_phi,
                        "evaluatedDistinctCases": 2, "exactForDeclaredAlternatives": True},
         "Kinship scenario range mismatch")
    subset = equivalences["finalAssessment"]
    need(subset["disposition"] == "Insufficient evidence", "Unsupported confident decision")
    got = {row["key"]: row["weight"] for row in subset["candidates"]}
    obs = [(row["key"], row["value"]) for row in equivalences["observations"]]
    assert_vector([got[k] for k in CLASSES], posterior_replay(obs, "record_review"), "Modified walkthrough posterior")


def independent_ibd(a, b):
    spans = []
    for left, right, length in zip(a, b, LENGTHS):
        boundaries = sorted({0., length} | {x for hap in (*left, *right) for x, _ in hap})
        begin = None
        for x, y in zip(boundaries, boundaries[1:]):
            def labels(track):
                return {next(tag for at, tag in reversed(hap) if at <= x) for hap in track}
            if not labels(left).isdisjoint(labels(right)):
                if begin is None:
                    begin = x
            elif begin is not None:
                spans.append((x - begin) * 100)
                begin = None
        if begin is not None:
            spans.append((length - begin) * 100)
    spans = [length for length in spans if length >= 7.]
    return [round(sum(spans), 6), round(max(spans, default=0.), 6), len(spans)]


def audit_pairs(directory, profile):
    families = {}
    for family in json_lines(directory / "families.jsonl"):
        uid = family["id"]
        need(uid not in families, "Repeated family identity")
        bucket = hashlib.sha256(f"{SEED}:component:{uid}".encode()).digest()[:4]
        partition = int.from_bytes(bucket, "big") % 100
        need(family["split"] == ("train" if partition < 65 else "validation" if partition < 82 else "test"),
             "Family assignment differed from the frozen split")
        parents = family["parents"]
        need(all(len(set(row)) == len(row) and len(row) <= 2 and all(0 <= p < i for p in row)
                 for i, row in enumerate(parents)), "Invalid pedigree population")
        families[uid] = family
    expected = FULL_FAMILIES if profile == "full" else QUICK_FAMILIES
    need(len(families) == expected, "Incomplete family workload")
    counts = Counter()
    observed = set()
    observed_pair = defaultdict(set)
    held_out = {}
    genome_cache = {}
    for row in json_lines(directory / "pairs.jsonl"):
        component = row["family"]
        family = families.get(component)
        need(family is not None and family["split"] == row["split"], "Family leakage across splits")
        need(row["id"].startswith(component + ".") and row["id"] not in observed
             and family["condition"] == row["condition"] and row["source"] == "kinweave-synthetic-v1",
             "Pair identity or provenance mismatch")
        observed.add(row["id"])
        counts[component] += 1
        left, right = row["pair"]
        need(type(left) is int and type(right) is int and 0 <= left < right < len(family["parents"]), "Invalid synthetic pair")
        need(row["classId"] in CLASSES and set(row["answers"]) == set(QUESTION_SETS)
             and set(row["answers"].values()) <= {"yes", "no", "skip"}, "Illegal outcome or observation")
        need((left, right) not in observed_pair[component], "Duplicate pair assigned to a family")
        observed_pair[component].add((left, right))
        if row["split"] == "test":
            held_out[row["id"]] = row
        ordinal = int(component.rsplit("-", 1)[1])
        if ordinal in PROBE_FAMILY_INDICES and counts[component] <= 3:
            reachable = {left, right}
            frontier = [left, right]
            while frontier:
                for parent in family["parents"][frontier.pop()]:
                    if parent not in reachable:
                        reachable.add(parent)
                        frontier.append(parent)
            by_child = {node: family["parents"][node] for node in reachable}
            _, traced = path_oracle(by_child, left, right)
            need(biological_class(traced) == row["classId"], "Incorrect known-truth relation")
            if row["transmission"] is not None:
                if ordinal not in genome_cache:
                    genome_cache[ordinal] = genomes([tuple(p) for p in family["parents"]], random.Random(SEED ^ (91753 * ordinal + 9)))
                a, b = genome_cache[ordinal][left], genome_cache[ordinal][right]
                need(independent_ibd(a, b) == row["transmission"], "Inherited segment mass failed independent replay")
    need(len(observed) == expected * PAIRS_PER_FAMILY and set(counts.values()) == {PAIRS_PER_FAMILY},
         "Incomplete pairs workload")
    need(held_out, "No held-out observations")
    return held_out


def audit_predictions(directory, truth):
    data_hash = fingerprint(directory / "pairs.jsonl")
    models = {}
    for key in MODELS:
        model = read(directory, f"models/{key}.json")
        need(model["dataSha256"] == data_hash and key == f'{model["variant"]}-{model["seed"]}'
             and model["completedEpochs"] == 24 and model["parameterChange"] > .001
             and len(model["epochs"]) == 24 and all(e["maxAbsGradient"] > 0 for e in model["epochs"]),
             "Invalid fitted model evidence")
        need(model["temperature"] in (.72, .84, .94, 1., 1.08, 1.19, 1.34, 1.55), "Unsupported calibration value")
        models[key] = model
    metrics = read(directory, "METRICS.json")
    seen = set()
    probes = set(sorted(truth)[::max(1, len(truth) // 48)])
    loss, errors, brier = Counter(), Counter(), Counter()
    groups = defaultdict(list)
    paired = {key: defaultdict(lambda: defaultdict(list))
              for key in ("weakMinusRecords", "sharingMinusRecords", "adaptiveMinusFixed")}
    for saved in json_lines(directory / "predictions.jsonl"):
        identity = saved["id"]
        need(identity in truth and identity not in seen, "Unexpected or repeated prediction identity")
        seen.add(identity)
        row = truth[identity]
        need(saved["family"] == row["family"] and saved["truth"] == row["classId"], "Prediction truth lineage mismatch")
        need(set(saved["probabilities"]) == PREDICTORS, "Missing prediction family")
        correct = CLASSES.index(row["classId"])
        observation = tuple(sorted(row["answers"].items()))
        duplicate = replay_duplicate(observation)
        if duplicate is not None:
            for condition in ("all", row["condition"]):
                groups[condition].append(duplicate)
        pair_losses = {}
        for name, vector in saved["probabilities"].items():
            probabilities(vector)
            pair_losses[name] = -math.log(max(vector[correct], 1e-14))
            loss[name] += pair_losses[name]
            errors[name] += int(max(range(len(vector)), key=vector.__getitem__) != correct)
            brier[name] += sum((p - int(i == correct)) ** 2 for i, p in enumerate(vector))
            if identity not in probes:
                continue
            if name in models:
                expected = learned_replay(row, models[name])
            elif name == "declared_prior":
                expected = PRIORS["record_review"]
            elif name in ("bayesian", "bayesian_broad", "bayesian_separate"):
                expected = posterior_replay(row["answers"].items(), "wide_screen" if name == "bayesian_broad" else "record_review",
                                            grouped=name != "bayesian_separate")
            else:
                steps = saved["survey"][name]["steps"]
                need(len(steps) == len({key for key, _ in steps}) == 3, "Repeated adaptive question")
                need(all(value == row["answers"][key] for key, value in steps), "Question answer lineage mismatch")
                need(approximately(sum(BY_KEY[key].burden for key, _ in steps), saved["survey"][name]["cost"]), "Question cost mismatch")
                for i, (key, _) in enumerate(steps):
                    wanted = expected_question(tuple(sorted(tuple(item) for item in steps[:i]))) if name == "adaptive" else SOURCE_QUESTIONS[i]
                    need(key == wanted, "Survey question choice mismatch")
                expected = posterior_replay(steps, "record_review")
            assert_vector(vector, expected, "Modified held-out posterior")
        means = {variant: math.fsum(pair_losses[f"{variant}-{seed}"] for seed in MODEL_SEEDS) / len(MODEL_SEEDS)
                 for variant in VARIANTS}
        for comparison, delta in (
            ("weakMinusRecords", means["weak_context"] - means["records"]),
            ("sharingMinusRecords", means["simulated_dna"] - means["records"]),
            ("adaptiveMinusFixed", pair_losses["adaptive"] - pair_losses["fixed"]),
        ):
            for condition in ("all", row["condition"]):
                paired[comparison][condition][row["family"]].append(delta)
    check_stress(metrics, groups, paired)
    n = len(truth)
    need(seen == set(truth) and metrics["pairs"] == n and metrics["families"] == len({row["family"] for row in truth.values()}),
         "Held-out accounting mismatch")
    for key in loss:
        stats = metrics["metrics"][key]
        need(approximately(loss[key] / n, stats["logLoss"]) and approximately(1 - errors[key] / n, stats["accuracy"])
             and approximately(brier[key] / n, stats["brier"]), "Raw scoring does not match the metrics")
    return len(probes)


def audit_aggregate_context(directory):
    path = ROOT / "examples/aggregate/kosrae-table-2.json"
    panel = json.loads(path.read_text())
    context = read(directory, "AGGREGATE_CONTEXT.json")
    need(context["scope"] == "descriptive-published-aggregate"
         and context["source"] == panel["source"] and context["sourceSha256"] == fingerprint(path)
         and context["predictiveCalibrationPairs"] == 0, "Aggregate source or scope mismatch")
    n = k = 0
    for reported, published in zip(context["relations"], panel["rows"], strict=True):
        relation, confirmed, conflicts, newly = (published[key] for key in
                                                 ("relation", "confirmed", "conflicting", "newlyDiscovered"))
        need(reported["relation"] == relation and reported["confirmed"] == confirmed
             and reported["conflicting"] == conflicts and reported["newlyDiscovered"] == newly
             and reported["reported"] == confirmed + conflicts
             and approximately(reported["disagreement"] * (confirmed + conflicts), conflicts),
             "Published relation count mismatch")
        n += confirmed + conflicts
        k += conflicts
    need(context["reportedRowEntries"] == n and context["conflictingRowEntries"] == k
         and approximately(context["disagreement"] * n, k), "Published aggregate total mismatch")


def verify(directory: Path, *, pre_controls=False):
    required = {"SOURCE_INPUTS.json", "ENVIRONMENT.json", "DATASETS.json", "COMMANDS.jsonl", "ACCEPTANCE.json",
                "RESOURCE_SAMPLES.jsonl", "COVERAGE.json", "AGGREGATE_CONTEXT.json", "WALKTHROUGH.json", "BENCHMARK.json", "pairs.jsonl",
                "families.jsonl", "predictions.jsonl", "METRICS.json"}
    manifest = read(directory, "MANIFEST.json")
    actual = index(directory)
    if not pre_controls:
        required.add("NEGATIVE_CONTROLS.json")
    need(required <= set(actual) and actual == manifest["files"], "Missing, corrupt or unindexed evidence artifact")
    need(read(directory, "SOURCE_INPUTS.json") == source(), "Executable source identity mismatch")
    acceptance = read(directory, "ACCEPTANCE.json")
    profile = acceptance["profile"]
    need(profile in ("quick", "full") and manifest["profile"] == profile, "Unknown or mismatched profile")
    reported = read(directory, "DATASETS.json")
    for key in ("pairs", "families"):
        need(reported[key]["sha256"] == fingerprint(directory / (key + ".jsonl")), "Dataset file mismatch")
    commands = list(json_lines(directory / "COMMANDS.jsonl"))
    required_commands = {"correctness", "browser", "walkthrough", "stress", "simulate", "aggregate", "train", "evaluate", "docs", "package"}
    need(required_commands <= {command["stage"] for command in commands} and all(command["exit"] == 0 for command in commands),
         "Required campaign work failed or is absent")
    need(sum(p.name in ("pedigree.png", "evidence.png", "narrow.png") for p in directory.rglob("*.png")) >= 3
         and len(list(directory.rglob("trace.zip"))) >= 3, "Missing browser walkthrough evidence")
    audit_aggregate_context(directory)
    audit_walkthrough(directory)
    holdout = audit_pairs(directory, profile)
    probes = audit_predictions(directory, holdout)
    bench = read(directory, "BENCHMARK.json")
    need(bench["people"] == (10_000 if profile == "full" else 8_000) and bench["completedBatches"] == len(bench["milliseconds"])
         and bench["completedBatches"] == (30 if profile == "full" else 6)
         and all(x > 0 and math.isfinite(x) for x in bench["milliseconds"]) and bench["invalidation"], "Stress workload incomplete")
    need(reported["real"]["state"] == "blocked" and reported["real"]["verifiedPairs"] == 0,
         "Real evaluation panel required before reporting real accuracy")
    need(acceptance["state"] == "blocked", "Full acceptance cannot pass without the real panel")
    coverage = read(directory, "COVERAGE.json")
    accounted = {row["gate"]: row["state"] for row in coverage}
    need(len(coverage) == len(accounted) == 16
         and set(accounted) == {f"G{number:02d}" for number in range(1, 17)}
         and accounted["G09"] == "blocked"
         and all(accounted[gate] == ("passed" if profile == "full" else "unverified") for gate in ("G10", "G15", "G16")),
         "Gate coverage or profile scope mismatch")
    if not pre_controls:
        controls = read(directory, "NEGATIVE_CONTROLS.json")
        need(len(controls) == len(CASES) and {row["control"] for row in controls} == {key for key, _ in CASES}
             and all(row["exit"] == 2 and row["expected"] in row["reason"] for row in controls),
             "Semantic negative controls are absent or have an unexpected outcome")
    return {"source": read(directory, "SOURCE_INPUTS.json")["commit"], "profile": profile,
            "heldOutPairs": len(holdout), "replayedPosteriors": probes, "acceptance": "blocked", "syntheticBundle": "verified"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--allow-blocked", action="store_true", help="Verify executed evidence while retaining the real gate as blocked")
    parser.add_argument("--pre-controls", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    try:
        result = verify(args.directory, pre_controls=args.pre_controls)
    except (ValueError, TypeError, KeyError, IndexError, OSError) as error:
        print(f"Verification rejected: {error}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0 if args.allow_blocked else 4


if __name__ == "__main__":
    raise SystemExit(main())
