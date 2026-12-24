"""Shared file contract for source-bound evidence."""

from datetime import datetime, timezone
import hashlib
import json
import os
import stat
from pathlib import Path
import subprocess
import tempfile

from kinweave.native import ROOT


def clock():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def fingerprint(path):
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode):
        raise ValueError("Evidence fingerprint requires a regular file")
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags)
    with os.fdopen(fd, "rb") as stream:
        opened = os.fstat(stream.fileno())
        if not stat.S_ISREG(opened.st_mode) or (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino):
            raise ValueError("Evidence file changed before hashing")
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write(path, value):
    with tempfile.TemporaryDirectory(prefix=".kinweave-json-", dir=path.parent) as staging:
        temporary = Path(staging) / path.name
        with temporary.open("w") as stream:
            json.dump(value, stream, indent=2, sort_keys=True, allow_nan=False)
            stream.write("\n")
        temporary.replace(path)


def git(*args, root=ROOT):
    return subprocess.check_output(["git", "-C", str(root), *args])


def source(root=ROOT):
    root = Path(root)
    paths = git("ls-files", "-z", root=root).decode().rstrip("\0").split("\0")
    return {"commit": git("rev-parse", "HEAD", root=root).decode().strip(),
            "tree": git("rev-parse", "HEAD^{tree}", root=root).decode().strip(),
            "files": {name: fingerprint(root / name) for name in paths}}


def index(directory, *, excluded=None):
    excluded = {"MANIFEST.json"} if excluded is None else excluded
    result = {}
    for path in sorted(directory.rglob("*")):
        if path.is_symlink():
            raise ValueError("Evidence must not contain symlinks")
        if path.is_file():
            key = path.relative_to(directory).as_posix()
            if key not in excluded:
                result[key] = {"bytes": path.stat().st_size, "sha256": fingerprint(path)}
        elif not path.is_dir():
            raise ValueError("Evidence must contain only regular files and directories")
    return result


def json_lines(path):
    with path.open() as stream:
        for line in stream:
            yield json.loads(line)
