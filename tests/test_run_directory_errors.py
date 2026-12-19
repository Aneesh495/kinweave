"""learn and evaluate report a missing run directory on one line instead of a traceback."""

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def run(module, *args):
    return subprocess.run(
        [sys.executable, "-m", f"kinweave.{module}", *map(str, args)],
        cwd=ROOT, capture_output=True, text=True, timeout=120,
    )


class RunDirectoryErrorTests(unittest.TestCase):
    def test_missing_run_directory_is_reported_without_traceback(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            missing = tmp_path / "absent"
            empty = tmp_path / "empty"
            empty.mkdir()
            for module in ("learn", "evaluate"):
                with self.subTest(module=module, case="absent"):
                    result = run(module, missing)
                    self.assertEqual(result.returncode, 2)
                    self.assertEqual(result.stderr.strip(), f"{module}: run directory not found: {missing}")
                    self.assertNotIn("Traceback", result.stderr)
                with self.subTest(module=module, case="empty"):
                    result = run(module, empty)
                    self.assertEqual(result.returncode, 2)
                    self.assertEqual(
                        result.stderr.strip(),
                        f"{module}: {empty} has no pairs.jsonl; run kinweave.simulate first",
                    )
                    self.assertNotIn("Traceback", result.stderr)

    def test_simulated_run_still_trains_and_evaluates(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp) / "run"
            simulated = run("simulate", run_dir)
            self.assertEqual(simulated.returncode, 0, simulated.stderr)
            learned = run("learn", run_dir)
            self.assertEqual(learned.returncode, 0, learned.stderr)
            evaluated = run("evaluate", run_dir)
            self.assertEqual(evaluated.returncode, 0, evaluated.stderr)
            self.assertIn('"pairs"', evaluated.stdout)


if __name__ == "__main__":
    unittest.main()


class UntrainedRunErrorTests(unittest.TestCase):
    def test_evaluate_before_learn_is_reported_without_traceback(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp) / "run"
            simulated = run("simulate", run_dir)
            self.assertEqual(simulated.returncode, 0, simulated.stderr)
            result = run("evaluate", run_dir)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertEqual(
                result.stderr.strip(),
                f"evaluate: {run_dir} has no complete set of trained models; run kinweave.learn first",
            )
            self.assertNotIn("Traceback", result.stderr)

    def test_evaluate_with_a_missing_model_file_is_reported_without_traceback(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp) / "run"
            self.assertEqual(run("simulate", run_dir).returncode, 0)
            self.assertEqual(run("learn", run_dir).returncode, 0)
            (run_dir / "models" / "records-11.json").unlink()
            result = run("evaluate", run_dir)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn("run kinweave.learn first", result.stderr)
            self.assertNotIn("Traceback", result.stderr)
