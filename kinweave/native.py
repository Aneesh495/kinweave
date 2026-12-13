"""Bounded JSON bridge to the native CLI."""

import json
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
MAX_REQUEST = 4 * 1024 * 1024


class NativeError(ValueError):
    """The request could not be evaluated."""


def call(request, *, executable=None):
    executable = executable or os.environ.get("KINWEAVE_BIN") or ROOT / "target/release/kinweave"
    encoded = json.dumps(request, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
    if len(encoded) > MAX_REQUEST:
        raise NativeError("Native request exceeds the 4 MiB limit")
    try:
        result = subprocess.run(
            [str(executable)], input=encoded, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, timeout=12, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise NativeError("Native engine is unavailable or exceeded its time limit") from exc
    try:
        value = json.loads(result.stdout)
    except (ValueError, UnicodeDecodeError) as exc:
        raise NativeError("Native engine returned an invalid response") from exc
    if result.returncode:
        if result.returncode == 2 and isinstance(value, dict) and isinstance(value.get("error"), str):
            raise NativeError(value["error"])
        raise NativeError("Native engine stopped while processing the request")
    # Native operations return a record or a list of records, never a scalar.
    if not isinstance(value, (dict, list)):
        raise NativeError("Native engine returned an invalid response")
    return value
