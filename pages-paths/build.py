"""Capture only author-created synthetic path receipts; no user records or assessment."""
import copy
import json
from pathlib import Path

from kinweave.native import ROOT, call
from kinweave.reference import parent_lists, path_oracle

tree = json.loads((ROOT / "examples/fern-vale.json").read_text())
assert tree["title"] == "Fern & Vale family"
assert all(p.get("provenance", {}).get("consent") == "synthetic" and
           p["provenance"]["visibility"] == "demo" for p in tree["people"])
names = {p["id"]: p["name"] for p in tree["people"]}
rows = []
for state in ("recorded", "omit-claim"):
    fixture = copy.deepcopy(tree)
    if state == "omit-claim":
        fixture["links"] = [link for link in fixture["links"] if link["id"] != "claim-opal"]
    for mode in ("biological", "social"):
        for a, b in (("juniper", "elodie"), ("juniper", "ren"), ("elodie", "soren")):
            actual = call(dict(op="pair", tree=fixture, left=a, right=b, mode=mode))
            lcas, paths = path_oracle(parent_lists(fixture, mode == "social"), a, b)
            assert not actual["truncated"]
            assert set(actual["lcas"]) == lcas
            observed = {(tuple(p["left"]), tuple(p["right"])): (p["degree"], p["removed"])
                        for p in actual["paths"]}
            assert observed == paths
            rows.append(dict(id=f"{state}-{mode}-{a}-{b}", state=state, mode=mode,
                             left=a, right=b, primary=actual["primary"],
                             disputed=actual["disputedAncestralLinks"],
                             paths=[dict(ancestor=x["ancestor"], left=x["left"], right=x["right"],
                                         relation=x["relation"]) for x in actual["paths"]]))
assert len(rows) == 12
assert {x["relation"] for x in rows[0]["paths"]} == {"1st cousin", "2nd cousin"}
assert rows[0]["disputed"] == 1 and rows[6]["disputed"] == 0
assert any(not row["paths"] for row in rows)
out = ROOT / "build-paths"
out.mkdir(exist_ok=True)
(out / "cases.json").write_text(json.dumps({"title": tree["title"], "synthetic": True,
                                         "names": names, "cases": rows}, ensure_ascii=False, indent=2) + "\n")
print("12 native synthetic path receipts checked against the independent path oracle.")
