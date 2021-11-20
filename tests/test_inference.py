from itertools import product
import math
import unittest

from kinweave.inference import (
    BY_KEY, CLASSES, PRIORS, QUALITY, RELIABILITY, assessment, posterior,
    entropy, rank_questions, sample_posterior,
)


class InferenceTest(unittest.TestCase):
    def test_exact_grouped_against_joint_enumeration(self):
        answers = [{"key": "parents", "value": "no", "group": "A"},
                   {"key": "grandparent", "value": "yes", "group": "A"},
                   {"key": "sameGeneration", "value": "yes", "group": "B"}]
        result = posterior(answers)
        totals = [0.] * len(CLASSES)
        for index, q1, q2 in product(range(len(CLASSES)), range(2), range(2)):
            mass = PRIORS["record_review"][index] * QUALITY[q1] * QUALITY[q2]
            for row in answers:
                q = q1 if row["group"] == "A" else q2
                signal = BY_KEY[row["key"]].positive[index]
                ans = signal if row["value"] == "yes" else 1 - signal
                mass *= ans * RELIABILITY[q] + (1 - ans) * (1 - RELIABILITY[q])
            totals[index] += mass
        for expected, actual in zip(totals, result):
            self.assertTrue(math.isclose(expected / sum(totals), actual))
        self.assertEqual(result, posterior(list(reversed(answers))))
        approx = sample_posterior(answers, "record_review", 419, 45_000)
        self.assertLess(sum(abs(a - b) for a, b in zip(approx, result)), .035)

    def test_skip_and_abstention(self):
        skipped = [{"key": "parents", "value": "skip"}]
        self.assertEqual(posterior(skipped), posterior([]))
        self.assertNotIn("parents", [question.key for _, question in rank_questions(skipped, "record_review")])
        result = assessment([{"key": "parents", "value": "yes"}])
        self.assertEqual(result["disposition"], "Insufficient evidence")
        self.assertGreaterEqual(result["credibleMass"], .9)
        self.assertAlmostEqual(sum(row["weight"] for row in result["candidates"]), 1)

    def test_duplicate_and_bad_answer(self):
        row = {"key": "olderAncestor", "value": "yes"}
        self.assertEqual(posterior([row]), posterior([row, row.copy()]))
        self.assertEqual(assessment([row]), assessment([row, row.copy()]))
        self.assertEqual(assessment([row, row | {"group": "olderAncestor"}])["answered"], 1)
        for different in ({"value": "no"}, {"group": "later source"}):
            with self.assertRaisesRegex(ValueError, "Conflicting submissions"):
                posterior([row, row | different])
        with self.assertRaises(ValueError):
            posterior([row | {"value": "unsure"}])

    def test_question_gain_conditions_on_existing_source(self):
        old = {"key": "parents", "value": "yes", "group": "same"}
        key = "grandparent"
        q = BY_KEY[key]
        start = posterior([old])
        expected_entropy = 0.
        for answer in ("yes", "no"):
            incoming = {"key": key, "value": answer, "group": "same"}
            likelihoods = []
            for i in range(len(CLASSES)):
                joint = marginal = 0.
                for q_index, weight in enumerate(QUALITY):
                    reliability = RELIABILITY[q_index]
                    facts = BY_KEY["parents"].positive[i], q.positive[i]
                    p_old, p_new = [r * reliability + (1 - r) * (1 - reliability) for r in facts]
                    marginal += weight * p_old
                    joint += weight * p_old * (p_new if answer == "yes" else 1 - p_new)
                likelihoods.append(joint / marginal)
            chance = sum(p * q for p, q in zip(start, likelihoods))
            expected_entropy += chance * entropy(posterior([old, incoming]))
        gain, selected = rank_questions([old], "record_review", [key], proposed_groups={key: "same"})[0]
        self.assertEqual(selected.key, key)
        self.assertAlmostEqual(gain, (entropy(start) - expected_entropy) / q.burden)
        independent, _ = rank_questions([old], "record_review", [key])[0]
        self.assertNotAlmostEqual(gain, independent)


if __name__ == "__main__":
    unittest.main()
