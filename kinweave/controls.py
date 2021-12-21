"""Run rehashed semantic mutations against the actual verifier subprocess."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from kinweave.evidence_format import fingerprint, index, write

CASES = (
    ("false_ancestor", "False ancestor path"),
    ("doubled_inheritance", "Inherited segment mass"),
    ("impossible_exact_label", "Impossible exact relationship label"),
    ("family_leak", "Family leakage"),
    ("modified_posterior", "Modified walkthrough posterior"),
    ("duplicate_sensitivity", "Duplicate observation sensitivity mismatch"),
    ("paired_family_interval", "Paired family result mismatch"),
    ("kinship_range", "Kinship scenario range mismatch"),
    ("corrupt_file", "Missing, corrupt or unindexed"),
    ("missing_artifact", "Missing, corrupt or unindexed"),
    ("source_mismatch", "Executable source identity mismatch"),
)


def read(path):
    return json.loads(path.read_text())


def update_jsonl(path, update):
    temporary = path.with_name(path.name + ".partial")
    changed = False
    with path.open() as source, temporary.open("x") as destination:
        for line in source:
            if not changed:
                row = json.loads(line)
                if update(row):
                    line = json.dumps(row, separators=(",", ":"), allow_nan=False) + "\n"
                    changed = True
            destination.write(line)
    if not changed:
        raise RuntimeError("Failed to place semantic test mutation")
    temporary.replace(path)


def change(folder, case):
    if case == "missing_artifact":
        (folder / "WALKTHROUGH.json").unlink()
        return False
    if case == "corrupt_file":
        target = folder / "ENVIRONMENT.json"
        target.unlink()
        target.write_text("{}\n")
        return False
    if case == "source_mismatch":
        target = folder / "SOURCE_INPUTS.json"
        data = read(target)
        data["commit"] = "0" * 40
        write(target, data)
    elif case in {"family_leak", "doubled_inheritance"}:
        def alter(row):
            if case == "family_leak":
                row["split"] = "test" if row["split"] != "test" else "train"
                return True
            if row["family"] in (f"synthetic-1109-{i}" for i in (0, 2, 6, 9, 15)) and int(row["id"].rsplit(".", 1)[1]) < 3:
                value = row["transmission"]
                if value and value[0] > 0:
                    value[0] = round(2 * value[0], 6)
                    return True
            return False
        target = folder / "pairs.jsonl"
        update_jsonl(target, alter)
        metadata = folder / "DATASETS.json"
        data = read(metadata)
        data["pairs"]["sha256"] = fingerprint(target)
        write(metadata, data)
    elif case in {"duplicate_sensitivity", "paired_family_interval"}:
        target = folder / "METRICS.json"
        data = read(target)
        if case == "duplicate_sensitivity":
            data["duplicateObservationStress"]["all"]["maxGuardedTotalVariation"] = .25
        else:
            data["pairedFamilyComparison"]["adaptiveMinusFixed"]["all"]["lower95"] -= .05
        write(target, data)
    else:
        target = folder / "WALKTHROUGH.json"
        data = read(target)
        if case == "false_ancestor":
            data["before"]["paths"][0]["ancestor"] = "vera"
        elif case == "kinship_range":
            data["assumptions"]["kinshipRange"]["maximumPhi"] *= 2
        elif case == "impossible_exact_label":
            data["before"]["paths"][0]["relation"] = "parent"
        else:
            candidates = data["finalAssessment"]["candidates"]
            candidates[0]["weight"], candidates[1]["weight"] = candidates[1]["weight"], candidates[0]["weight"]
        write(target, data)
    return True


def run(directory: Path):
    outcomes = []
    for case, expected in CASES:
        with tempfile.TemporaryDirectory(dir=directory.parent, prefix=".control-") as temp:
            alternate = Path(temp) / "bundle"
            shutil.copytree(directory, alternate, copy_function=os.link)
            if change(alternate, case):
                manifest = read(alternate / "MANIFEST.json")
                manifest["files"] = index(alternate)
                write(alternate / "MANIFEST.json", manifest)
            args = [sys.executable, "-m", "kinweave.verify", str(alternate), "--allow-blocked", "--pre-controls"]
            result = subprocess.run(args, text=True, capture_output=True, timeout=150, check=False)
            outcomes.append({"control": case, "expected": expected, "reason": result.stderr.strip(),
                             "exit": result.returncode, "argv": args})
            if result.returncode != 2 or expected not in result.stderr:
                write(directory / "NEGATIVE_CONTROLS.json", outcomes)
                raise RuntimeError(f"Verifier did not reject {case} for the expected reason: {result.stderr.strip()}")
    write(directory / "NEGATIVE_CONTROLS.json", outcomes)
    return outcomes
