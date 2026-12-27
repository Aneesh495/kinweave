"""Independent install and reproducibility gate for the local artificial study."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
STUDY = Path("research/abstract-path-study")
EXPECTED = {
    "LICENSE",
    "research/abstract-path-study/README.md",
    "research/abstract-path-study/disjoint.rs",
    "research/abstract-path-study/closed_form.rs",
    "research/abstract-path-study/main.rs",
    "research/abstract-path-study/package.py",
    "tests/abstract_disjoint_path_study.rs",
    "tests/abstract_path_certificate.rs",
    "tests/test_abstract_path_study_package.py",
    "source-manifest.json",
}


def run(*args, check=True, cwd=None):
    return subprocess.run(args, text=True, capture_output=True,
                          check=check, timeout=120, cwd=cwd)


class AbstractPathStudyPackageTests(unittest.TestCase):
    def test_source_archive_relocated_native_cli_and_oracle(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first, other = root / "first.tar.gz", root / "other.tar.gz"
            run(sys.executable, str(ROOT / STUDY / "package.py"), str(first))
            run(sys.executable, str(ROOT / STUDY / "package.py"), str(other))
            self.assertEqual(first.read_bytes(), other.read_bytes())
            print(f"archive bytes={first.stat().st_size} sha256={hashlib.sha256(first.read_bytes()).hexdigest()}", flush=True)
            relocated = root / "relocated"
            relocated.mkdir()
            with tarfile.open(first, "r:gz") as archive:
                members = archive.getmembers()
                self.assertEqual({member.name for member in members}, EXPECTED)
                self.assertEqual([m.name for m in members], sorted(EXPECTED))
                for member in members:
                    self.assertTrue(member.isfile())
                    self.assertEqual((member.uid, member.gid, member.mtime, member.mode),
                                     (0, 0, 0, 0o644))
                archive.extractall(relocated, filter="data")
            manifest = json.loads((relocated / "source-manifest.json").read_text())
            self.assertEqual(set(manifest), EXPECTED - {"source-manifest.json"})
            for name, expected in manifest.items():
                self.assertEqual(hashlib.sha256((relocated / name).read_bytes()).hexdigest(),
                                 expected)
            repacked = root / "repacked.tar.gz"
            run(sys.executable, str(relocated / STUDY / "package.py"), str(repacked), cwd=relocated)
            self.assertEqual(first.read_bytes(), repacked.read_bytes())
            sysroot = Path(run("rustc", "--print", "sysroot", cwd=ROOT).stdout.strip())
            compiler = str(sysroot / "bin" / "rustc")
            native = root / "native-tests"
            run(compiler, "--edition=2021", "--test", "-D", "warnings",
                str(relocated / "tests/abstract_disjoint_path_study.rs"), "-o", str(native), cwd=relocated)
            result = run(str(native), "--test-threads=1", cwd=relocated)
            print(result.stdout, flush=True)
            self.assertIn("4 passed", result.stdout)
            proof = root / "certificate-tests"
            run(compiler, "--edition=2021", "--test", "-D", "warnings",
                str(relocated / "tests/abstract_path_certificate.rs"), "-o", str(proof), cwd=relocated)
            proof_output = run(str(proof), "--test-threads=1", cwd=relocated)
            print(proof_output.stdout, flush=True)
            self.assertIn("2 passed", proof_output.stdout)
            cli = root / "abstract-path-study"
            run(compiler, "--edition=2021", "-D", "warnings", str(relocated / STUDY / "main.rs"), "-o", str(cli), cwd=relocated)
            self.assertEqual(run(str(cli), "counts", "5", cwd=relocated).stdout.splitlines()[0], "total=9")
            output = run(str(cli), "counts", "24", cwd=relocated).stdout.splitlines()
            self.assertEqual(output[0], "total=10460353203")
            self.assertIn("8,8,399072960", output)
            self.assertEqual(len(output), 254)
            for ordinal in (0, 1, 199536480, 399072959):
                result = run(str(cli), "unrank", "24", "8", "8", str(ordinal), cwd=relocated).stdout.strip()
                self.assertTrue(result.startswith("moves="))
                moves = result.removeprefix("moves=").split()
                self.assertEqual(len(moves), 16)
                self.assertEqual(run(str(cli), "rank", "24", "8", "8", *moves, cwd=relocated).stdout,
                                 f"rank={ordinal}\n")
                receipt = run(str(cli), "certify", "24", "8", "8", str(ordinal), *moves, cwd=relocated)
                self.assertEqual(receipt.stdout, f"population=399072960\nrank={ordinal}\nverified=true\n")
                altered = run(str(cli), "certify", "24", "8", "8", str(ordinal + 1),
                              *moves, cwd=relocated, check=False)
                self.assertEqual(altered.returncode, 2)
                self.assertEqual(altered.stdout, "")
            bench = run(str(cli), "benchmark", "12", cwd=relocated).stdout
            print(bench, flush=True)
            self.assertIn("labels=12 total=19683 cells=55", bench)
            for args in (("benchmark", "13"), ("counts", "25"), ("unrank", "24", "8", "8", "399072960"),
                         ("rank", "24", "1", "1", "22", "0"), ("rank", "24", "1", "1", "0")):
                fail = run(str(cli), *args, check=False, cwd=relocated)
                self.assertEqual(fail.returncode, 2)
                self.assertEqual(fail.stdout, "")


if __name__ == "__main__":
    unittest.main()
