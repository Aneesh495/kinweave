"""Run a source-bound synthetic campaign and retain the blocked real gate."""

import argparse
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import time

from kinweave import controls
from kinweave.doctor import directory_usage, enforce, report, resources
from kinweave.evidence_format import clock, fingerprint, git, index, source, write
from kinweave.native import ROOT

COVERAGE = (
    ("G01", "passed", "DATASETS.json", "Synthetic source and provenance only. Real panel state appears under G09."),
    ("G02", "passed", "logs/correctness.log", "Cycle and date failures, edge type, duplicate, merge and local undo."),
    ("G03", "passed", "WALKTHROUGH.json", "Bounded independent enumeration and known direction cases."),
    ("G04", "passed", "WALKTHROUGH.json", "Half and collapse tests; mixed paths; simulator endogamy condition."),
    ("G05", "passed", "logs/browser.log", "GEDCOM 7 partial extension preservation and guarded mapping."),
    ("G06", "passed", "families.jsonl", "Segregation test and independent inherited span replay."),
    ("G07", "passed", "METRICS.json", "Exact latent likelihood and sampled posterior verified on small cases."),
    ("G08", "passed", "models/", "Nine original fits with three random starts and whole-family splits."),
    ("G09", "blocked", "AGGREGATE_CONTEXT.json", "A licensed published close-relative disagreement analysis ran. No independently adjudicated pair-level calibration panel is available."),
    ("G10", "passed", "METRICS.json", "Synthetic weak-context, sharing, duplicate-input and subgroup sensitivity verified. Real-pair calibration is tracked by G09."),
    ("G11", "passed", "predictions.jsonl", "Same held-out answers and burden for adaptive and fixed ordering."),
    ("G12", "passed", "browser/", "Integrated browser journey with narrow view, export, erase and restoration."),
    ("G13", "passed", "logs/browser.log", "Local IndexedDB persistence, erasure and anonymous fixture."),
    ("G14", "passed", "BENCHMARK.json", "Batched indexed analysis and mutation invalidation."),
    ("G15", "passed", "logs/docs.log", "Research review and thesis map all nine studies to exact, synthetic or scoped aggregate evidence."),
    ("G16", "passed", "NEGATIVE_CONTROLS.json", "Rehashed semantic controls rejected by the real verifier."),
)


def append(path, value):
    with path.open("a") as stream:
        print(json.dumps(value, allow_nan=False), file=stream)


def sample(directory, stage, upcoming=0):
    measured = resources()
    if not directory.is_relative_to(ROOT):
        measured["projectBytes"] += directory_usage(directory.parent)
    additional = os.environ.get("KINWEAVE_ATTRIBUTABLE_CHECKOUT")
    if additional and Path(additional).resolve() != ROOT:
        alternate = Path(additional).resolve()
        measured["projectBytes"] += directory_usage(alternate)
        if directory.is_relative_to(alternate):
            measured["projectBytes"] -= directory_usage(directory.parent)
    enforce(anticipated=upcoming, payload=measured)
    append(directory / "RESOURCE_SAMPLES.jsonl", {"stage": stage, "at": clock(), **measured})


def command(directory, stage, args, timeout=240, extra=None):
    began = time.monotonic()
    started = clock()
    sample(directory, stage)
    path = directory / "logs" / (stage + ".log")
    environment = os.environ | (extra or {})
    result = None
    with path.open("x") as log:
        with subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT, cwd=ROOT, env=environment) as job:
            try:
                while job.poll() is None:
                    remaining = timeout - (time.monotonic() - began)
                    if remaining <= 0:
                        raise subprocess.TimeoutExpired(args, timeout)
                    try:
                        job.wait(min(8., remaining))
                    except subprocess.TimeoutExpired:
                        sample(directory, stage)
                result = job.returncode
            except (subprocess.TimeoutExpired, RuntimeError):
                job.kill()
                result = job.wait()
            finally:
                append(directory / "COMMANDS.jsonl",
                       {"stage": stage, "argv": args, "start": started, "completed": clock(), "exit": result,
                        "seconds": round(time.monotonic() - began, 4), "log": str(path.relative_to(directory))})
    if result != 0:
        raise RuntimeError(f"Stage {stage} failed. See {path}.")
    return path


def campaign(profile, run_id, base):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", run_id):
        raise ValueError("Set RUN_ID to a new alphanumeric run identity")
    if git("status", "--porcelain"):
        raise ValueError("Run from a clean committed checkout")
    trusted = source()
    if profile == "full":
        remote = git("ls-remote", "origin", "refs/heads/main").decode().split()
        if not remote or remote[0] != trusted["commit"]:
            raise ValueError("Full campaign requires the verified hosted main source commit")
    directory = base.resolve() / run_id
    directory.mkdir(parents=True, exist_ok=False)
    (directory / "logs").mkdir()
    try:
        sample(directory, "budget", 500 * 1024 * 1024)
        write(directory / "SOURCE_INPUTS.json", trusted)
        write(directory / "ENVIRONMENT.json", report())
        print(f"Running {profile} campaign {run_id}", flush=True)
        command(directory, "correctness", ["make", "test"])
        command(directory, "browser", ["npm", "run", "browser", "--", "--reporter=line"],
                extra={"KINWEAVE_BROWSER_ARTIFACTS": str(directory / "browser")})
        for stage, module, filename, args in (
                ("walkthrough", "walkthrough", "WALKTHROUGH.json", []),
                ("stress", "bench", "BENCHMARK.json",
                 ["--people", "10000", "--repeats", "30"] if profile == "full" else ["--people", "8000", "--repeats", "6"])):
            log = command(directory, stage, [sys.executable, "-m", "kinweave." + module, *args])
            write(directory / filename, json.loads(log.read_text()))
        stage = command(directory, "simulate", [sys.executable, "-m", "kinweave.simulate", str(directory), "--profile", profile])
        simulation = json.loads(stage.read_text())
        write(directory / "DATASETS.json", {
            "schema": 1,
            "source": {"key": "kinweave-synthetic-v1", "rights": "MIT code, generated-only values", "provenance": "author-created", "consent": "synthetic"},
            "families": {"sha256": fingerprint(directory / "families.jsonl"), "count": simulation["families"]},
            "pairs": {"sha256": fingerprint(directory / "pairs.jsonl"), "count": simulation["pairs"], "splitCounts": simulation["splitCounts"]},
            "simulationSeed": simulation["seed"],
            "real": {"state": "blocked", "verifiedPairs": 0, "scope": "No verified permissioned pairs or licensed panel"},
        })
        aggregate = command(directory, "aggregate", [sys.executable, "-m", "kinweave.aggregate"])
        write(directory / "AGGREGATE_CONTEXT.json", json.loads(aggregate.read_text()))
        command(directory, "train", [sys.executable, "-m", "kinweave.learn", str(directory)])
        command(directory, "evaluate", [sys.executable, "-m", "kinweave.evaluate", str(directory)])
        command(directory, "docs", ["make", "docs"])
        command(directory, "package", [sys.executable, "-m", "kinweave.package", "--directory", str(directory / "package")])
        write(directory / "COVERAGE.json", [
            dict(gate=gate, state=(state if profile == "full" or state != "passed" else "unverified"),
                 artifact=artifact, scope=scope) for gate, state, artifact, scope in COVERAGE
        ])
        write(directory / "ACCEPTANCE.json", {
            "state": "blocked", "profile": profile, "run": run_id, "completed": clock(), "source": trusted["commit"],
            "blockers": ["Independent real-data evaluation under confirmed data rights"],
        })
        write(directory / "MANIFEST.json", {"schema": 1, "profile": profile, "run": run_id, "files": index(directory)})
        preliminary = subprocess.run([sys.executable, "-m", "kinweave.verify", str(directory), "--allow-blocked", "--pre-controls"], check=False)
        if preliminary.returncode != 0:
            raise RuntimeError("Preserved run failed semantic verification")
        controls.run(directory)
        sample(directory, "verified")
        write(directory / "MANIFEST.json", {"schema": 1, "profile": profile, "run": run_id, "files": index(directory)})
        final = subprocess.run([sys.executable, "-m", "kinweave.verify", str(directory), "--allow-blocked"], check=False)
        if final.returncode != 0:
            raise RuntimeError("Final verifier rejected the campaign")
        return 4 if profile == "full" else 0
    except (ValueError, RuntimeError, OSError) as error:
        write(directory / "FAILURE.json", {"run": run_id, "at": clock(), "reason": str(error), "platform": platform.platform()})
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("quick", "full"), default="quick")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--directory", type=Path,
                        default=Path(os.environ.get("KINWEAVE_EVIDENCE_ROOT", str(ROOT / "evidence" / "runs"))))
    args = parser.parse_args()
    try:
        return campaign(args.profile, args.run_id, args.directory)
    except (ValueError, RuntimeError, OSError) as error:
        print(f"Campaign stopped: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
