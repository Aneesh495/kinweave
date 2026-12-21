import pathlib
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from kinweave.doctor import PROJECT_LIMIT, directory_usage, enforce, version


class DirectoryUsageTests(unittest.TestCase):
    def test_disappearing_temp_file_does_not_abort_budget_check(self):
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder)
            stable = root / "snapshot.json"
            stable.write_bytes(b"123")
            temporary = root / "staging"
            temporary.write_bytes(b"xx")
            (root / "alias").symlink_to(stable)
            path_type = type(root)
            original_stat = path_type.stat

            def stat_after_rename(path, *args, **kwargs):
                if path == temporary:
                    # Preserve the first lookup, then model a writer removing
                    # the name before another stat on the same directory entry.
                    result = original_stat(path, *args, **kwargs)
                    path.unlink()
                    return result
                return original_stat(path, *args, **kwargs)

            original_lstat = path_type.lstat

            def lstat_after_listing(path):
                if path == temporary:
                    raise FileNotFoundError(path)
                return original_lstat(path)

            with patch.object(path_type, "stat", stat_after_rename), patch.object(
                path_type, "lstat", lstat_after_listing
            ):
                self.assertEqual(directory_usage(root), 3)


class WorkloadBudgetTests(unittest.TestCase):
    def test_negative_or_noninteger_workload_is_rejected_before_probing(self):
        for value in (-1, 1.5, float("nan"), True):
            with self.subTest(value=value), patch("kinweave.doctor.resources") as resources:
                with self.assertRaisesRegex(ValueError, "nonnegative integer"):
                    enforce(value)
                resources.assert_not_called()

    @patch("kinweave.doctor.platform.system", return_value="Linux")
    def test_zero_and_exact_project_budget_remain_valid(self, _):
        payload = {"projectBytes": PROJECT_LIMIT - 10, "freeBytes": 1_000_000_000}
        for value in (0, 10):
            self.assertIs(enforce(value, payload), payload)
        with self.assertRaisesRegex(RuntimeError, "Project storage budget exceeded"):
            enforce(11, payload)


class VersionProbeTests(unittest.TestCase):
    @patch("kinweave.doctor.shutil.which", return_value="/tools/cargo")
    def test_slow_tool_probe_is_bounded_and_reported_as_unavailable(self, _):
        with patch("kinweave.doctor.subprocess.run",
                   side_effect=subprocess.TimeoutExpired(["cargo", "--version"], 5)) as probe:
            self.assertIsNone(version("cargo", "--version"))
        self.assertEqual(probe.call_args.kwargs["timeout"], 5)

    @patch("kinweave.doctor.shutil.which", return_value="/tools/cargo")
    def test_removed_tool_does_not_abort_diagnostics(self, _):
        with patch("kinweave.doctor.subprocess.run", side_effect=FileNotFoundError):
            self.assertIsNone(version("cargo", "--version"))

    @patch("kinweave.doctor.shutil.which", return_value="/tools/cargo")
    def test_successful_tool_probe_keeps_version(self, _):
        output = subprocess.CompletedProcess(["cargo", "--version"], 0, "cargo 1.88\n")
        with patch("kinweave.doctor.subprocess.run", return_value=output):
            self.assertEqual(version("cargo", "--version"), "cargo 1.88")


if __name__ == "__main__":
    unittest.main()
