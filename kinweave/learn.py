"""Original NumPy classifier with deterministic grouped training and calibration."""

import argparse
import hashlib
import json
import math
import os
from pathlib import Path

# Keep small matrix workloads deterministic and bounded.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("VECLIB_MAXIMUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")
import numpy as np

from kinweave.inference import CLASSES, QUESTION_SETS
from kinweave.simulate import CONDITIONS

SEEDS = (11, 29, 63)
VARIANTS = ("records", "weak_context", "simulated_dna")
SPLITS = ("train", "validation", "test")
EPOCHS = 24
HIDDEN = 24
BATCH = 512
RATE = .095
MOMENTUM = .82
PENALTY = .002
TEMPERATURES = (.72, .84, .94, 1., 1.08, 1.19, 1.34, 1.55)
FAMILY_SOURCE = "kinweave-synthetic-v1"


def file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_json(path: Path, value):
    tmp = path.with_suffix(path.suffix + ".partial")
    with tmp.open("w") as stream:
        json.dump(value, stream, indent=2, allow_nan=False)
        stream.write("\n")
    tmp.replace(path)


def rows(path):
    with path.open() as source:
        for line in source:
            yield json.loads(line)


def feature_vector(row, variant):
    base = [flag for key in QUESTION_SETS for flag in (int(row["answers"][key] == "yes"), int(row["answers"][key] == "no"))]
    gap = row["gap"]
    base.extend((0. if gap is None else min(gap, 130) / 30, int(gap is None)))
    if variant == "weak_context":
        base.append(row["weak"])
    if variant == "simulated_dna":
        ibd = row["transmission"]
        base.extend(math.log1p(x) for x in (ibd or (0., 0., 0)))
        base.append(int(ibd is None))
    return base


def dataset(directory, variant):
    inputs = {key: [] for key in SPLITS}
    outputs = {key: [] for key in SPLITS}
    splits = {}
    ids = set()
    for row in rows(directory / "pairs.jsonl"):
        part = row["split"]
        previous = splits.setdefault(row["family"], part)
        if previous != part or row["id"] in ids or row["source"] != FAMILY_SOURCE or row["condition"] not in CONDITIONS:
            raise ValueError("Training identity, source or split is inconsistent")
        ids.add(row["id"])
        inputs[part].append(feature_vector(row, variant))
        outputs[part].append(CLASSES.index(row["classId"]))
    if any(not value for value in inputs.values()):
        raise ValueError("Each experiment split needs families and pairs")
    return {key: (np.array(inputs[key], dtype=np.float64), np.array(outputs[key], dtype=np.int64)) for key in SPLITS}


def logits(params, x):
    w, b, v, c = params
    hidden = np.tanh(x @ w + b)
    return hidden, hidden @ v + c


def softmax(scores):
    weights = np.exp(scores - np.max(scores, axis=1, keepdims=True))
    return weights / np.sum(weights, axis=1, keepdims=True)


def log_loss(probabilities, targets):
    observed = probabilities[np.arange(len(targets)), targets]
    return float(-np.log(np.maximum(observed, 1e-14)).mean())


def restore_arrays(saved, key):
    return [np.asarray(item, dtype=np.float64) for item in saved[key]]


def fit(directory, variant, seed, inputs, fingerprint, resume=False):
    x, y = inputs["train"]
    valid_x, valid_y = inputs["validation"]
    rng = np.random.default_rng(seed)
    mu, scale = x.mean(axis=0), x.std(axis=0)
    scale = np.where(scale > .02, scale, 1.)
    x = (x - mu) / scale
    valid_x = (valid_x - mu) / scale
    parameters = [
        rng.normal(0, 1 / math.sqrt(x.shape[1]), (x.shape[1], HIDDEN)), np.zeros(HIDDEN),
        rng.normal(0, 1 / math.sqrt(HIDDEN), (HIDDEN, len(CLASSES))), np.zeros(len(CLASSES)),
    ]
    initial = [p.copy() for p in parameters]
    velocity = [np.zeros_like(p) for p in parameters]
    history = []
    model_id = f"{variant}-{seed}"
    savepoint = directory / f"{model_id}.checkpoint.json"
    destination = directory / f"{model_id}.json"
    start = 0
    if savepoint.exists() or destination.exists():
        if not resume:
            raise ValueError(f"Use --resume to continue the existing model {model_id}")
        checkpoint = json.loads((destination if destination.exists() else savepoint).read_text())
        if checkpoint["dataSha256"] != fingerprint or checkpoint["variant"] != variant or checkpoint["seed"] != seed or checkpoint["config"] != config():
            raise ValueError("Checkpoint configuration mismatch")
        if destination.exists():
            return checkpoint
        parameters = restore_arrays(checkpoint, "parameters")
        velocity = restore_arrays(checkpoint, "momentumState")
        rng.bit_generator.state = checkpoint["rngState"]
        history = checkpoint["epochs"]
        start = checkpoint["completedEpochs"]
    model = {}
    for epoch in range(start, EPOCHS):
        order = rng.permutation(y.size)
        max_gradient = 0.
        learning_rate = RATE * (1. - .70 * epoch / EPOCHS)
        for ids in np.array_split(order, math.ceil(len(order) / BATCH)):
            batch = x[ids]
            hidden, scores = logits(parameters, batch)
            error = softmax(scores)
            error[np.arange(len(ids)), y[ids]] -= 1
            error /= len(ids)
            back = (error @ parameters[2].T) * (1. - hidden**2)
            gradients = [batch.T @ back + PENALTY * parameters[0], back.sum(axis=0),
                         hidden.T @ error + PENALTY * parameters[2], error.sum(axis=0)]
            max_gradient = max(max_gradient, max(float(np.max(np.abs(g))) for g in gradients))
            for p, v, gradient in zip(parameters, velocity, gradients):
                v *= MOMENTUM
                v -= learning_rate * gradient
                p += v
        valid_logits = logits(parameters, valid_x)[1]
        history.append({"epoch": epoch + 1, "validationLogLoss": log_loss(softmax(valid_logits), valid_y),
                        "maxAbsGradient": max_gradient, "learningRate": learning_rate})
        model = {
            "schema": 1, "dataSha256": fingerprint, "variant": variant, "seed": seed, "config": config(),
            "mean": mu.tolist(), "scale": scale.tolist(), "parameters": [p.tolist() for p in parameters],
            "momentumState": [v.tolist() for v in velocity], "rngState": rng.bit_generator.state,
            "epochs": history, "completedEpochs": epoch + 1,
            "parameterChange": sum(float(np.linalg.norm(p - orig)) for p, orig in zip(parameters, initial)),
            "splitCounts": {key: int(y.size) for key, (_, y) in inputs.items()},
        }
        if epoch + 1 in (6, 12, 18):
            write_json(savepoint, model)
    if not model or not np.isfinite(parameters[0]).all() or model["parameterChange"] < 1e-3:
        raise ValueError("Fit produced no valid parameter update")
    losses = [(log_loss(softmax(valid_logits / temperature), valid_y), temperature) for temperature in TEMPERATURES]
    model["temperatureLosses"] = dict((str(temperature), loss) for loss, temperature in losses)
    model["temperature"] = min(losses)[1]
    write_json(destination, model)
    savepoint.unlink(missing_ok=True)
    return model


def config():
    return dict(epochs=EPOCHS, hidden=HIDDEN, batch=BATCH, rate=RATE, momentum=MOMENTUM,
                penalty=PENALTY, temperatures=list(TEMPERATURES), optimizer="momentum-minibatch-sgd")


def train(directory: Path, *, resume=False):
    models = directory / "models"
    models.mkdir(exist_ok=True)
    fingerprint = file_hash(directory / "pairs.jsonl")
    summaries = []
    for variant in VARIANTS:
        inputs = dataset(directory, variant)
        summaries.extend(fit(models, variant, seed, inputs, fingerprint, resume) for seed in SEEDS)
    return [{key: model[key] for key in ("variant", "seed", "temperature", "parameterChange")} for model in summaries]


def predict(model, x):
    x = (x - np.asarray(model["mean"])) / np.asarray(model["scale"])
    return softmax(logits(restore_arrays(model, "parameters"), x)[1] / model["temperature"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if not args.directory.is_dir():
        parser.exit(2, f"learn: run directory not found: {args.directory}\n")
    if not (args.directory / "pairs.jsonl").is_file():
        parser.exit(2, f"learn: {args.directory} has no pairs.jsonl; run kinweave.simulate first\n")
    print(json.dumps(train(args.directory, resume=args.resume), indent=2))


if __name__ == "__main__":
    main()
