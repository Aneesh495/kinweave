import random
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from kinweave.inheritance import genomes, segment_spans, summarize, transmit
from kinweave.simulate import CONDITIONS, choose_pairs, family, generate, split


class SimulationTest(unittest.TestCase):
    def test_transmission_switches_and_continuity(self):
        parents = (((0., 1), (.30, 2)), ((0., 3), (.7, 4)))
        self.assertEqual(transmit(parents, 1., 0, [.25, .75]), ((0., 1), (.25, 3), (.7, 4), (.75, 2)))
        self.assertEqual(list(segment_spans(parents, parents, 1.)), [1.])

    def test_parent_child_and_unrelated_founders(self):
        population = genomes([(), (), (0, 1)], random.Random(7), (1.5, .5))
        self.assertEqual(summarize(population[0], population[1], lengths=(1.5, .5)).count, 0)
        child = summarize(population[0], population[2], lengths=(1.5, .5))
        self.assertEqual((child.total_cm, child.longest_cm, child.count), (200., 150., 2))

    def test_segregation_analytical(self):
        # Parents 0 and 1 are outbred. The two siblings share a founder label
        # from each independently transmitted side with probability 1/2.
        counts = [0, 0, 0]
        rng = random.Random(31887)
        for _ in range(2400):
            population = genomes([(), (), (0, 1), (0, 1)], rng, (1.,))
            a = {m[0][1] for m in population[2][0]}
            b = {m[0][1] for m in population[3][0]}
            counts[len(a & b)] += 1
        for count, probability in zip(counts, (.25, .5, .25)):
            self.assertAlmostEqual(count / 2400, probability, delta=.035)

    def test_failed_simulation_can_retry_in_the_same_directory(self):
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            with patch("kinweave.simulate.family", side_effect=OSError("simulated write failure")):
                with self.assertRaisesRegex(OSError, "simulated write failure"):
                    generate(directory, profile="quick")
            self.assertEqual(list(directory.iterdir()), [])
            with patch("kinweave.simulate.QUICK_FAMILIES", 1):
                result = generate(directory, profile="quick")
            self.assertEqual(result["pairs"], 80)
            self.assertEqual({p.name for p in directory.iterdir()}, {"pairs.jsonl", "families.jsonl"})

    def test_existing_partial_from_another_writer_is_not_removed(self):
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            other = directory / "families.jsonl.partial"
            other.write_text("existing work\n")
            with self.assertRaises(FileExistsError):
                generate(directory, profile="quick")
            self.assertEqual(other.read_text(), "existing work\n")
            self.assertFalse((directory / "pairs.jsonl.partial").exists())

    def test_component_profiles_have_eighty_distinct_pairs(self):
        for index, condition in enumerate(CONDITIONS):
            rng = random.Random(index)
            pedigree = family(rng, condition)
            pairs = choose_pairs(pedigree, rng)
            self.assertEqual(len({(a, b) for _, a, b, _ in pairs}), 80)
            self.assertIn("unknown", {label for label, *_ in pairs})
            self.assertTrue(pedigree.social)
        self.assertGreater(len({split(str(i), 1109) for i in range(60)}), 2)


if __name__ == "__main__":
    unittest.main()
