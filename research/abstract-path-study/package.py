"""Deterministic source-only kit for the artificial integer-label study."""

import gzip
import hashlib
import io
import json
from pathlib import Path
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[2]
MEMBERS = (
    "LICENSE",
    "research/abstract-path-study/README.md",
    "research/abstract-path-study/disjoint.rs",
    "research/abstract-path-study/closed_form.rs",
    "research/abstract-path-study/main.rs",
    "research/abstract-path-study/package.py",
    "tests/abstract_disjoint_path_study.rs",
    "tests/abstract_path_certificate.rs",
    "tests/test_abstract_path_study_package.py",
)


def package_bytes(root=ROOT):
    payloads = {name: (root / name).read_bytes() for name in MEMBERS}
    manifest = {name: hashlib.sha256(data).hexdigest()
                for name, data in sorted(payloads.items())}
    payloads["source-manifest.json"] = (
        json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        for name, data in sorted(payloads.items()):
            member = tarfile.TarInfo(name)
            member.size = len(data)
            member.mode = 0o644
            member.mtime = member.uid = member.gid = 0
            archive.addfile(member, io.BytesIO(data))
    out = io.BytesIO()
    with gzip.GzipFile(filename="", fileobj=out, mode="wb", mtime=0, compresslevel=0) as gz:
        gz.write(stream.getvalue())
    return out.getvalue()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: package.py OUTPUT.tar.gz")
    data = package_bytes()
    Path(sys.argv[1]).write_bytes(data)
    print(f"abstract path source archive {len(data)} bytes sha256 {hashlib.sha256(data).hexdigest()}")
