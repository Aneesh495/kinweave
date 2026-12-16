import pathlib
import tempfile
import unittest
from unittest.mock import patch

from kinweave.doctor import directory_usage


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


if __name__ == "__main__":
    unittest.main()
