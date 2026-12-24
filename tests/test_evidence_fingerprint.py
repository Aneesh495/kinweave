"""Evidence hashing must reject special files without waiting for input."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from kinweave.evidence_format import fingerprint


class EvidenceFingerprintTests(unittest.TestCase):
    def test_regular_file_and_symlink(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "contents"
            path.write_bytes(b"source receipt")
            self.assertEqual(fingerprint(path), hashlib.sha256(path.read_bytes()).hexdigest())
            link = Path(root) / "link"
            if hasattr(os, "symlink"):
                link.symlink_to(path)
                with self.assertRaises((OSError, ValueError)):
                    fingerprint(link)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "requires POSIX FIFO")
    def test_fifo_does_not_wait_for_writer(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "fifo"
            os.mkfifo(path)
            result = subprocess.run([sys.executable, "-c",
                "from kinweave.evidence_format import fingerprint; from pathlib import Path; import sys\n"
                "try: fingerprint(Path(sys.argv[1]))\n"
                "except (ValueError, OSError): sys.exit(0)\n"
                "sys.exit(2)", str(path)], timeout=2, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
