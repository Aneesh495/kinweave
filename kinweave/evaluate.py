"""Evaluate frozen synthetic families with matched likelihood and survey controls."""

import argparse
from collections import defaultdict
from functools import lru_cache
import json
from pathlib import Path

from kinweave.inference import BY_KEY, CLASSES, PRIORS, QUALITY, QUESTION_SETS, posterior, rank_questions, yes_probability
from kinweave.learn import SEEDS, VARIANTS, feature_vector, file_hash, np, predict, rows, write_json

THRESHOLDS = (.5, .7, .9, .95)
FIXED = ("parents", "grandparent", "greatGrandparent")
BOOTSTRAP_SEED = 845
GROUP_PLAN = {key: "source-a" for key in FIXED}


def entries(observations):
    return [{"key": key, "value": answer, "group": "source-a" if key in FIXED else key}
            for key, answer in observations]


@lru_cache(maxsize=3500)
def reference(observations, population="record_review", *, grouped=True):
    facts = entries(observations) if grouped else [{"key": key, "value": value} for key, value in observations]
    return posterior(facts, population)


@lru_cache(maxsize=3500)
def select(observations):
    proposed = rank_questions(entries(observations), "record_review", proposed_groups=GROUP_PLAN)
    return proposed[0][1].key if proposed else ""


def survey(answers, adaptive):
    steps = []
    for step in range(3):
        key = select(tuple(sorted(steps))) if adaptive else FIXED[step]
        if not key:
            break
        steps.append((key, answers[key]))
    cost = sum(BY_KEY[key].burden for key, _ in steps)
    return {"steps": steps, "probabilities": reference(tuple(sorted(steps))), "cost": cost}


def statistics(probabilities, truth):
    winners = probabilities.argmax(axis=1)
    confidence = probabilities.max(axis=1)
    correct = winners == truth
    stated = probabilities[np.arange(len(truth)), truth]
    order = np.argsort(-probabilities, axis=1, kind="stable")
    sorted_probabilities = np.take_along_axis(probabilities, order, axis=1)
    included = (np.cumsum(sorted_probabilities, axis=1) - sorted_probabilities) < .90
    ece = 0.
    for lower in np.linspace(0., .9, 10):
        band = (confidence >= lower) & ((confidence < lower + .1) if lower < .899 else (confidence <= 1.))
        if band.any():
            ece += float(band.mean()) * abs(float(correct[band].mean()) - float(confidence[band].mean()))
    return {
        "rows": int(len(truth)), "accuracy": float(correct.mean()),
        "logLoss": float(-np.log(stated.clip(1e-14, 1)).mean()),
        "brier": float((np.sum(probabilities**2, axis=1) + 1. - 2. * stated).mean()),
        "credibleCoverage90": float((included & (order == truth[:, None])).any(axis=1).mean()),
        "credibleMeanSize90": float(included.sum(axis=1).mean()),
        "adaptiveCalibrationError10": float(ece),
        "selective": [
            {"threshold": threshold, "coverage": float((confidence >= threshold).mean()),
             "precision": float(correct[confidence >= threshold].mean()) if (confidence >= threshold).any() else None,
             "retained": int((confidence >= threshold).sum())}
            for threshold in THRESHOLDS
        ],
    }


def grouped_lower_95(prob, targets, family, threshold, eligible=None):
    blocks = defaultdict(lambda: [0, 0])
    if eligible is None:
        eligible = np.ones(len(targets), dtype=bool)
    for p, truth, component, include in zip(prob, targets, family, eligible):
        block = blocks[component]
        if include and max(p) >= threshold:
            block[0] += int(int(p.argmax()) == truth)
            block[1] += 1
    values = np.asarray(list(blocks.values()))
    n = len(values)
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    indices = rng.integers(0, n, size=(500, n))
    totals = values[indices].sum(axis=1)
    totals = totals[totals[:, 1] > 0]
    if len(totals) < 475:
        return None
    return float(np.quantile(totals[:, 0] / totals[:, 1], .05))


def confident_degree(probabilities, truth, rows):
    partial = np.array([1 <= sum(value != "skip" for value in row["answers"].values()) <= 3 for row in rows])
    overall = int(partial.sum())
    if not overall:
        return {"eligible": 0, "retained": 0, "coverage": 0., "precision": None, "lower95": None}
    scores, targets = probabilities[partial], truth[partial]
    families = [row["family"] for row, eligible in zip(rows, partial) if eligible]
    predictions = scores.argmax(axis=1)
    picks = np.isin(predictions, [CLASSES.index("cousin1"), CLASSES.index("cousin2")])
    retained = picks & (scores.max(axis=1) >= .95)
    return {
        "eligible": overall, "retained": int(retained.sum()),
        "coverage": float(retained.mean()),
        "precision": float((predictions[retained] == targets[retained]).mean()) if retained.any() else None,
        "lower95": grouped_lower_95(scores, targets, families, .95, picks),
        "degrees": {name: int((predictions[retained] == CLASSES.index(name)).sum()) for name in ("cousin1", "cousin2")},
    }


@lru_cache(maxsize=3500)
def duplicate_posteriors(observations):
    answers = entries(observations)
    repeated = next((row for row in answers if row["value"] != "skip"), None)
    if repeated is None:
        return None
    baseline = posterior(answers)
    guarded = posterior([*answers, repeated.copy()])
    question, answer = BY_KEY[repeated["key"]], repeated["value"]
    yes = [sum(weight * yes_probability(question, i, q) for q, weight in enumerate(QUALITY))
           for i in range(len(CLASSES))]
    unguarded = [p * (q if answer == "yes" else (1 - q)) for p, q in zip(baseline, yes)]
    total = sum(unguarded)
    return baseline, guarded, [value / total for value in unguarded]


def total_variation(a, b):
    return sum(abs(x - y) for x, y in zip(a, b)) / 2


def duplicate_stress(answers, rows):
    all_conditions = defaultdict(list)
    for observations, row in zip(answers, rows):
        vectors = duplicate_posteriors(observations)
        if vectors is None:
            continue
        base, guarded, unguarded = vectors
        res = (total_variation(base, guarded), total_variation(base, unguarded))
        all_conditions["all"].append(res)
        all_conditions[row["condition"]].append(res)
    return {condition: {
        "pairs": len(records),
        "maxGuardedTotalVariation": max(guarded for guarded, _ in records),
        "meanIndependentReplayTotalVariation": float(np.mean([unguarded for _, unguarded in records])),
    } for condition, records in all_conditions.items()}


def paired_bootstrap(deltas, families):
    blocks = defaultdict(lambda: [0., 0])
    for delta, family in zip(deltas, families):
        blocks[family][0] += delta
        blocks[family][1] += 1
    values = np.asarray(list(blocks.values()))
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    choices = rng.integers(len(values), size=(1000, len(values)))
    sample = values[choices].sum(axis=1)
    lower, upper = np.quantile(sample[:, 0] / sample[:, 1], [.025, .975])
    return {"pairs": len(deltas), "families": len(blocks), "deltaLogLoss": float(np.mean(deltas)),
            "lower95": float(lower), "upper95": float(upper)}


def paired_results(results, rows, truth, conditions):
    index = np.arange(len(truth))
    losses = {name: -np.log(mat[index, truth].clip(1e-14, 1)) for name, mat in results.items()}
    scores = {name: np.mean([losses[f"{name}-{seed}"] for seed in SEEDS], axis=0) for name in VARIANTS}
    comparisons = {
        "weakMinusRecords": scores["weak_context"] - scores["records"],
        "sharingMinusRecords": scores["simulated_dna"] - scores["records"],
        "adaptiveMinusFixed": losses["adaptive"] - losses["fixed"],
    }
    cohorts = {"all": index, **conditions}
    return {name: {condition: paired_bootstrap(delta[indices], [rows[i]["family"] for i in indices])
                   for condition, indices in cohorts.items()} for name, delta in comparisons.items()}


def evaluate(directory: Path):
    data = directory / "pairs.jsonl"
    fingerprint = file_hash(data)
    test = [row for row in rows(data) if row["split"] == "test"]
    if not test:
        raise ValueError("Empty held-out set")
    ids = [row["family"] for row in test]
    truth = np.asarray([CLASSES.index(row["classId"]) for row in test])
    features = {variant: np.asarray([feature_vector(row, variant) for row in test]) for variant in VARIANTS}
    learned = {}
    for variant in VARIANTS:
        for seed in SEEDS:
            identity = f"{variant}-{seed}"
            model = json.loads((directory / "models" / f"{identity}.json").read_text())
            if model["dataSha256"] != fingerprint:
                raise ValueError("Prediction data identity mismatch")
            learned[identity] = predict(model, features[variant])
    answers = [tuple(sorted(row["answers"].items())) for row in test]
    bayesian = np.asarray([reference(item) for item in answers])
    broad = np.asarray([reference(item, "wide_screen") for item in answers])
    separate = np.asarray([reference(item, grouped=False) for item in answers])
    prior = np.tile(PRIORS["record_review"], (len(test), 1))
    attempts = {kind: [survey(row["answers"], adaptive=kind == "adaptive") for row in test]
                for kind in ("adaptive", "fixed")}
    surveys = {key: np.asarray([row["probabilities"] for row in items]) for key, items in attempts.items()}
    results = learned | {"declared_prior": prior, "bayesian": bayesian, "bayesian_broad": broad, "bayesian_separate": separate} | surveys
    if any(not np.all(np.isfinite(mat)) for mat in results.values()):
        raise ValueError("Nonfinite held-out output")
    truth_index = np.arange(len(test))
    strata = dict()
    for kind in ("condition", "classId", "missingness"):
        parties = defaultdict(list)
        for i, row in enumerate(test):
            category = row[kind] if kind in row else str(sum(value == "skip" for value in row["answers"].values()))
            parties[category].append(i)
        strata[kind] = parties
    metrics = {name: statistics(mat, truth) for name, mat in results.items()}
    for name in learned:
        metrics[name]["clusterLower95PrecisionAt90"] = grouped_lower_95(results[name], truth, ids, .9)
    strata_metrics = {
        group: {value: {name: statistics(mat[indices], truth[indices]) for name, mat in results.items()}
                for value, indices in labels.items()}
        for group, labels in strata.items()
    }
    tmp = directory / "predictions.jsonl.partial"
    if (directory / "predictions.jsonl").exists():
        raise ValueError("Evaluation artifact already exists")
    with tmp.open("x") as output:
        for index, row in enumerate(test):
            record = {
                "id": row["id"], "family": row["family"], "truth": row["classId"],
                "probabilities": {name: mat[index].tolist() for name, mat in results.items()},
                "survey": {name: {"steps": entries[index]["steps"], "cost": entries[index]["cost"]}
                           for name, entries in attempts.items()},
            }
            print(json.dumps(record, separators=(",", ":"), allow_nan=False), file=output)
    tmp.replace(directory / "predictions.jsonl")
    sensitivity = float(np.abs(broad - bayesian).sum(axis=1).mean() / 2)
    score = {
        "profile": "synthetic-family-held-out-v3",
        "families": len(set(ids)), "pairs": len(test), "metrics": metrics, "strata": strata_metrics,
        "priorMeanTotalVariation": sensitivity,
        "duplicateObservationStress": duplicate_stress(answers, test),
        "pairedFamilyComparison": paired_results(results, test, truth, strata["condition"]),
        "sharedSourceMeanTotalVariation": float(np.abs(separate - bayesian).sum(axis=1).mean() / 2),
        "syntheticConfidentDegree": {name: confident_degree(mat, truth, test) for name, mat in results.items()},
        "dataSha256": fingerprint,
        "surveys": {variant: {"averageBurden": float(np.mean([row["cost"] for row in items])),
                              "averageAnswered": float(np.mean([sum(value != "skip" for _, value in row["steps"]) for row in items])),
                              "averageLogLoss": metrics[variant]["logLoss"]}
                    for variant, items in attempts.items()},
        "compared": int(truth_index.size),
        "realEvaluation": {"state": "blocked", "verifiedPairs": 0, "reason": "No independent permissioned panel"},
    }
    write_json(directory / "METRICS.json", score)
    return {"pairs": score["pairs"], "families": score["families"], "logLoss": {name: row["logLoss"] for name, row in metrics.items()},
            "surveys": score["surveys"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    if not args.directory.is_dir():
        parser.exit(2, f"evaluate: run directory not found: {args.directory}\n")
    if not (args.directory / "pairs.jsonl").is_file():
        parser.exit(2, f"evaluate: {args.directory} has no pairs.jsonl; run kinweave.simulate first\n")
    models = args.directory / "models"
    if any(not (models / f"{variant}-{seed}.json").is_file() for variant in VARIANTS for seed in SEEDS):
        parser.exit(2, f"evaluate: {args.directory} has no complete set of trained models; run kinweave.learn first\n")
    print(json.dumps(evaluate(args.directory), indent=2))


if __name__ == "__main__":
    main()
