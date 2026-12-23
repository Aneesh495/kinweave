"""Package the exact committed source as a preview archive."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile

from kinweave.evidence_format import fingerprint, git, write
from kinweave.native import ROOT


def build_package(directory):
    commit = git("rev-parse", "HEAD").decode().strip()
    name = f"kinweave-{commit[:12]}"
    directory.mkdir(parents=True, exist_ok=True)
    archive = directory / f"{name}.tar.gz"
    with tempfile.TemporaryDirectory(prefix=".kinweave-package-", dir=directory) as staging:
        temporary = Path(staging) / archive.name
        with temporary.open("wb") as output:
            subprocess.run(["git", "archive", "--format=tar.gz", f"--prefix={name}/", commit],
                           cwd=ROOT, stdout=output, check=True)
        with tarfile.open(temporary, "r:gz") as package:
            paths = package.getnames()
        for required in ("README.md", "Cargo.lock", "package-lock.json", "web/index.html", "kinweave/server.py", "docs/BUILD_STATUS.md"):
            if f"{name}/{required}" not in paths:
                raise RuntimeError("Release is missing a required committed file")
        for banned in (".agent-local/", "evidence/runs/", "node_modules/", "target/"):
            if any(f"/{banned}" in path for path in paths):
                raise RuntimeError("Release contains untracked or private material")
        # Never silently replace an existing candidate with different bytes.
        # Link atomically to claim the final name, including concurrent builds.
        try:
            os.link(temporary, archive)
        except FileExistsError:
            if archive.is_symlink() or not archive.is_file() or fingerprint(archive) != fingerprint(temporary):
                raise RuntimeError(f"Refusing to overwrite a different existing archive: {archive}")
    result = {"archive": archive.name, "sha256": fingerprint(archive), "bytes": archive.stat().st_size,
              "commit": commit, "label": "source preview"}
    write(directory / "RELEASE.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path(os.environ.get("KINWEAVE_PACKAGE_DIR", str(ROOT / "evidence" / "runs" / "packages"))))
    print(json.dumps(build_package(parser.parse_args().directory), indent=2))


if __name__ == "__main__":
    main()
