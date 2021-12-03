"""Summarize a published aggregate record-disagreement table without pair data."""

import json

from kinweave.evidence_format import fingerprint
from kinweave.native import ROOT

SOURCE = ROOT / "examples/aggregate/kosrae-table-2.json"


def audit():
    panel = json.loads(SOURCE.read_text())
    results = []
    for row in panel["rows"]:
        reported = row["confirmed"] + row["conflicting"]
        results.append(dict(row, reported=reported, disagreement=row["conflicting"] / reported))
    reported = sum(row["reported"] for row in results)
    conflicts = sum(row["conflicting"] for row in results)
    return {
        "schema": 1, "scope": "descriptive-published-aggregate",
        "source": panel["source"], "sourceSha256": fingerprint(SOURCE),
        "relations": results, "reportedRowEntries": reported, "conflictingRowEntries": conflicts,
        "disagreement": conflicts / reported, "predictiveCalibrationPairs": 0,
    }


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
