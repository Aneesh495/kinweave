"""Exercise real committed-source packaging in a temporary repository."""

from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from kinweave import package
from kinweave.evidence_format import git


class PackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "source"
        self.root.mkdir()
        self.directory = Path(self.temp.name) / "output"
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        for name in ("README.md", "Cargo.lock", "package-lock.json", "web/index.html",
                     "kinweave/server.py", "docs/BUILD_STATUS.md"):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(name)
        subprocess.run(["git", "-C", str(self.root), "add", "."], check=True)
        subprocess.run(["git", "-C", str(self.root), "-c", "user.name=Fixture",
                        "-c", "user.email=fixture@example.invalid", "commit", "-qm", "fixture"], check=True)
        self.commit = git("rev-parse", "HEAD", root=self.root).decode().strip()
        self.archive = self.directory / f"kinweave-{self.commit[:12]}.tar.gz"

    def build(self):
        with patch.object(package, "ROOT", self.root), patch.object(
            package, "git", side_effect=lambda *args: git(*args, root=self.root)
        ):
            return package.build_package(self.directory)

    def test_refuses_to_overwrite_different_existing_archive(self):
        self.directory.mkdir()
        self.archive.write_bytes(b"previous artifact")
        with self.assertRaisesRegex(RuntimeError, "existing archive"):
            self.build()
        self.assertEqual(self.archive.read_bytes(), b"previous artifact")
        self.assertFalse((self.directory / "RELEASE.json").exists())

    def test_identical_rerun_is_idempotent(self):
        first = self.build()
        prior = self.archive.read_bytes()
        second = self.build()
        self.assertEqual(first, second)
        self.assertEqual(self.archive.read_bytes(), prior)

class EvidenceIndexTests(unittest.TestCase):
    def test_index_rejects_nonregular_file(self):
        import os
        from kinweave.evidence_format import index
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ordinary.json").write_text("{}")
            self.assertIn("ordinary.json", index(root))
            os.mkfifo(root / "unexpected")
            with self.assertRaisesRegex(ValueError, "regular"):
                index(root)
