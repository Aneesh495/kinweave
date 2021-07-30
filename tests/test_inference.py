from itertools import product
import math
import unittest

from kinweave.inference import (
    BY_KEY, CLASSES, PRIORS, QUALITY, RELIABILITY, assessment, posterior,
    rank_questions, sample_posterior,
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
        with self.assertRaises(ValueError):
            posterior([row, row])
        with self.assertRaises(ValueError):
            posterior([row | {"value": "unsure"}])


if __name__ == "__main__":
    unittest.main()
