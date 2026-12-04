"""Run the mixed-path demo through the same operations as the browser."""

import json

from kinweave.inference import assessment
from kinweave.native import ROOT, call


def demo():
    tree = json.loads((ROOT / "examples/fern-vale.json").read_text())
    selection = {"left": "juniper", "right": "elodie", "mode": "biological"}
    before = call(dict(op="pair", tree=tree, **selection))
    alternatives = call(dict(op="scenarios", tree=tree, **selection))
    tree["links"] = [link for link in tree["links"] if link["id"] != "claim-opal"]
    after = call(dict(op="pair", tree=tree, **selection))
    starting = assessment([])
    first = starting["question"]["key"]
    observations = [{"key": first, "value": "yes"}]
    final = assessment(observations)
    if {path["degree"] for path in before["paths"]} != {1, 2} or after["disputedAncestralLinks"] != 0:
        raise ValueError("The mixed path walkthrough lost required paths or edit")
    if final["disposition"] != "Insufficient evidence" or final["candidates"] == starting["candidates"]:
        raise ValueError("Question walkthrough did not update and abstain")
    return {"before": before, "assumptions": alternatives, "after": after,
            "initialAssessment": starting, "observations": observations, "finalAssessment": final}


if __name__ == "__main__":
    print(json.dumps(demo(), indent=2))
