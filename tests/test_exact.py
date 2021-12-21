import json
from pathlib import Path
import random
import unittest

from kinweave.native import NativeError, call
from kinweave.reference import gene_drop_fraction, parent_lists, path_oracle

ROOT = Path(__file__).resolve().parents[1]


def make_tree(rows):
    nodes = set(rows) | {parent for parents in rows.values() for parent in parents}
    return dict(schema=1, title="Anonymous fixture",
                people=[dict(id=id, name=id) for id in sorted(nodes)],
                links=[dict(id=f"l{i}-{j}", child=child, parent=parent, kind="biological")
                       for i, (child, parents) in enumerate(rows.items()) for j, parent in enumerate(parents)])


class ExactTest(unittest.TestCase):
    def pair(self, tree, a, b, mode="biological"):
        return call(dict(op="pair", tree=tree, left=a, right=b, mode=mode))

    def check_reference(self, tree, a, b, mode="biological"):
        expected_lcas, expected_paths = path_oracle(parent_lists(tree, mode == "social"), a, b)
        pair = self.pair(tree, a, b, mode)
        self.assertFalse(pair["truncated"])
        self.assertEqual(set(pair["lcas"]), expected_lcas)
        self.assertEqual({(tuple(p["left"]), tuple(p["right"])): (p["degree"], p["removed"])
                          for p in pair["paths"]}, expected_paths)

    def test_mixed_and_reordered(self):
        tree = json.loads((ROOT / "examples/fern-vale.json").read_text())
        self.check_reference(tree, "juniper", "elodie")
        pair = self.pair(tree, "juniper", "elodie")
        self.assertEqual(sorted({p["relation"] for p in pair["paths"]}), ["1st cousin", "2nd cousin"])
        self.assertEqual(pair["couples"], [["iona", "silas"]])
        self.assertEqual(pair["disputedAncestralLinks"], 1)
        tree["people"].reverse()
        tree["links"].reverse()
        self.assertEqual(self.pair(tree, "juniper", "elodie"), pair)
        reverse = self.pair(tree, "elodie", "juniper")
        self.assertEqual([(p["right"], p["left"]) for p in reverse["paths"]],
                         [(p["left"], p["right"]) for p in pair["paths"]])
        self.assertEqual(call(dict(op="kinship", tree=tree, left="juniper", right="elodie"))["phi"], 9 / 128)

    def test_random_tiny_pedigrees(self):
        rng = random.Random(1905)
        for _ in range(35):
            ids = [f"p{i}" for i in range(rng.randint(3, 11))]
            rows = {node: rng.sample(ids[:i], rng.randint(0, min(i, 2))) for i, node in enumerate(ids)}
            tree = make_tree(rows)
            for a, b in [rng.sample(ids, 2), (ids[-1], ids[-1])]:
                self.check_reference(tree, a, b)
                fraction = gene_drop_fraction(parent_lists(tree), a, b)
                phi = call(dict(op="kinship", tree=tree, left=a, right=b))["phi"]
                self.assertEqual(phi, fraction)

    def test_half_relationship_and_social_projection(self):
        tree = make_tree({"p": ["x", "y"], "q": ["x", "z"], "a": ["p"], "b": ["q"], "c": ["b"]})
        self.assertEqual(self.pair(tree, "p", "q")["primary"], "half sibling")
        self.assertEqual(self.pair(tree, "a", "c")["primary"], "half 1st cousin, 1 removed")
        self.assertEqual(self.pair(tree, "x", "c")["primary"], "great-grandparent")
        self.assertEqual(self.pair(tree, "p", "b")["primary"], "half aunt or uncle")
        self.assertEqual(self.pair(tree, "b", "p")["primary"], "half nibling")
        tree["links"].append(dict(id="social", child="a", parent="z", kind="adoptive"))
        self.check_reference(tree, "a", "b", "social")
        tree["links"].append(dict(id="cycle", child="x", parent="c", kind="step"))
        with self.assertRaisesRegex(NativeError, "social parent links contain a cycle"):
            call(dict(op="inspect", tree=tree))
        tree["links"][-1]["status"] = "disputed"
        call(dict(op="inspect", tree=tree))
        result = call(dict(op="scenarios", tree=tree, left="a", right="b", mode="social"))
        self.assertEqual(result["invalidCases"], 1)

    def test_double_first_cousins_and_inbreeding(self):
        tree = make_tree({
            "p": ["a", "b"], "q": ["a", "b"], "r": ["c", "d"], "s": ["c", "d"],
            "left": ["p", "r"], "right": ["q", "s"], "offspring": ["left", "right"],
        })
        self.check_reference(tree, "left", "right")
        result = self.pair(tree, "left", "right")
        self.assertEqual(result["parallelFirstCousinBranches"], 2)
        self.assertEqual(result["couples"], [["a", "b"], ["c", "d"]])
        coefficient = call(dict(op="kinship", tree=tree, left="left", right="right"))
        self.assertEqual(coefficient["phi"], 1 / 8)
        self.assertEqual(call(dict(op="kinship", tree=tree, left="offspring", right="left"))["leftInbreeding"], 1 / 8)

    def test_direct_social_roles_and_affinity(self):
        tree = make_tree({"child": ["parent"], "step": [], "partner": []})
        tree["links"].append(dict(id="step-record", child="child", parent="step", kind="step"))
        tree["unions"] = [dict(id="partner-record", left="partner", right="parent"), dict(id="step-union", left="parent", right="step")]
        self.assertEqual(self.pair(tree, "step", "child", "social")["primary"], "step-parent")
        self.assertEqual(self.pair(tree, "child", "step", "social")["primary"], "step-child")
        self.assertIn("inferred step", self.pair(tree, "partner", "child", "social")["primary"])
        self.assertEqual(self.pair(tree, "partner", "parent", "social")["affinity"], "spouse or recorded partner")
        self.assertIsNone(self.pair(tree, "step", "child")["primary"])

    def test_scenario_sampling_and_exclusive_groups(self):
        tree = make_tree({"a": [], "b": [], **{f"x{i}": [] for i in range(10)}})
        for i in range(10):
            tree["links"].append(dict(id=f"candidate{i}", child="a", parent=f"x{i}",
                                      kind="biological", status="disputed", alternative=f"slot-{i // 2}"))
        kwargs = dict(op="scenarios", tree=tree, left="a", right="b")
        result = call(kwargs)
        self.assertEqual(result["method"], "boundedSample")
        self.assertEqual(result["attempted"], 64)
        self.assertTrue(result["truncated"])
        self.assertFalse(result["kinshipRange"]["exactForDeclaredAlternatives"])
        self.assertEqual(sum(case["occurrences"] for case in result["cases"]) + result["invalidCases"], 64)
        for case in result["cases"]:
            self.assertLessEqual(len(case["assumed"]), 2)
            slots = {int(identifier.removeprefix("candidate")) // 2 for identifier in case["assumed"]}
            self.assertEqual(len(slots), len(case["assumed"]))
        tree["links"].reverse()
        self.assertEqual(result, call(kwargs))

    def test_alternative_kinship_range_against_gene_drop(self):
        tree = make_tree({"left": ["shared"], "right": [], "unrelated": []})
        alternatives = []
        for parent in ("shared", "unrelated"):
            link = dict(id=parent + "-claim", child="right", parent=parent, kind="biological",
                        status="disputed", alternative="one-slot")
            alternatives.append(link)
        tree["links"].extend(alternatives)
        request = dict(op="scenarios", tree=tree, left="left", right="right")
        report = call(request)
        self.assertEqual(report["kinshipRange"], dict(minimumPhi=0.0, maximumPhi=.125,
                             evaluatedDistinctCases=3, exactForDeclaredAlternatives=True))
        for case in report["cases"]:
            parents = parent_lists(tree)
            for link in alternatives:
                if link["id"] in case["assumed"]:
                    parents["right"].add(link["parent"])
            self.assertEqual(case["kinshipPhi"], gene_drop_fraction(parents, "left", "right"))
        self.assertIsNone(call(request | {"mode": "social"})["kinshipRange"])

    def test_duplicate_import_and_merge_guards(self):
        tree = make_tree({"a": ["parent"], "b": ["parent"]})
        tree["people"][0]["name"] = tree["people"][1]["name"] = "Example Alias"
        self.assertEqual(len(call(dict(op="duplicates", tree=tree))), 1)
        result = call(dict(op="merge", tree=tree, keep="a", retire="b"))
        self.assertEqual(result["retiredDuplicateRecords"], 1)
        self.assertEqual(len(tree["people"]), 3)
        self.assertEqual(len(result["tree"]["people"]), 2)
        with self.assertRaisesRegex(NativeError, "self-parent"):
            call(dict(op="merge", tree=tree, keep="a", retire="parent"))

    def test_exclusive_claim_resolution_keeps_rejected_evidence(self):
        tree = make_tree({"a": ["x"], "b": [], "y": []})
        claims = [
            dict(id="chosen", child="b", parent="x", kind="biological", status="disputed", alternative="slot"),
            dict(id="other", child="b", parent="y", kind="biological", status="disputed", alternative="slot",
                 provenance=dict(source="Fictional archival note")),
            dict(id="pending", child="b", parent="a", kind="biological", status="disputed", alternative="other-slot"),
        ]
        tree["links"].extend(claims)
        resolved = call(dict(op="resolveAlternative", tree=tree, chosen="chosen"))
        by_id = {link["id"]: link for link in resolved["links"]}
        self.assertEqual((by_id["chosen"]["status"], by_id["chosen"]["alternative"]), ("accepted", ""))
        self.assertEqual(by_id["other"]["status"], "rejected")
        self.assertEqual(by_id["other"]["provenance"]["source"], "Fictional archival note")
        self.assertEqual(by_id["pending"]["status"], "disputed")
        self.assertEqual(self.pair(tree, "a", "b")["primary"], None)
        self.assertEqual(self.pair(resolved, "a", "b")["primary"], "sibling")
        tree["links"].append(dict(id="cycle-option", child="x", parent="a", kind="biological",
                                  status="disputed", alternative="cycle-slot"))
        with self.assertRaisesRegex(NativeError, "cycle"):
            call(dict(op="resolveAlternative", tree=tree, chosen="cycle-option"))

    def test_gedcom_round_trip_and_ambiguous_mapping(self):
        text = ("0 HEAD\n1 GEDC\n2 VERS 7.0\n0 @I1@ INDI\n1 NAME Fiction /One/\n"
                "1 BIRT\n2 DATE ABT 1920\n1 _KEEP example\n"
                "0 @I2@ INDI\n1 NAME Fiction /Two/\n0 @I3@ INDI\n1 NAME Fiction /Three/\n"
                "1 FAMC @F1@\n2 PEDI ADOPTED\n2 STAT PROVEN\n"
                "0 @F1@ FAM\n1 HUSB @I1@\n1 WIFE @I2@\n1 CHIL @I3@\n0 TRLR\n")
        result = call(dict(op="importGedcom", text=text, trustProvenSingleParent=True))
        self.assertEqual(result["disputed"], 2)
        self.assertEqual(result["tree"]["gedcomUnmapped"], ["1 BIRT", "2 DATE ABT 1920", "1 _KEEP example"])
        self.assertEqual(result["unmappedLines"], 3)
        self.assertEqual(call(dict(op="exportGedcom", tree=result["tree"]))["omitted"], 3)
        self.assertEqual(call(dict(op="exportGedcom", tree=result["tree"], original=True))["text"], text)
        document = make_tree({"b": ["a"]})
        document["people"][0]["birth"] = "1920-05/1920-07-31"
        output = call(dict(op="exportGedcom", tree=document))["text"]
        restored = call(dict(op="importGedcom", text=output, trustProvenSingleParent=True))["tree"]
        self.assertEqual(restored["people"][0]["birth"], "1920-05/1920-07-31")
        self.assertEqual(self.pair(restored, "g-person-0", "g-person-1")["primary"], "parent")
        self.assertEqual(call(dict(op="importGedcom", text=output))["disputed"], 1)


if __name__ == "__main__":
    unittest.main()
