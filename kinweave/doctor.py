"""Report the CPU environment and enforce local campaign storage ceilings."""

import importlib.metadata
import json
import os
import platform
from pathlib import Path
import shutil
import stat
import subprocess

from kinweave.native import ROOT

PROJECT_LIMIT = 5_000_000_000
HOST_LIMIT = 400_000_000_000


def directory_usage(path):
    size = 0
    for file in path.rglob("*"):
        try:
            entry = file.lstat()
        except FileNotFoundError:
            # A staging file may disappear between listing and accounting.
            continue
        if stat.S_ISREG(entry.st_mode):
            size += entry.st_size
    return size


def resources(path=ROOT):
    project = directory_usage(path)
    volume = shutil.disk_usage("/System/Volumes/Data" if platform.system() == "Darwin" else path)
    return dict(projectBytes=project, freeBytes=volume.free, volumeUsedBytes=volume.used,
                projectLimitBytes=PROJECT_LIMIT, macLimitBytes=HOST_LIMIT)


def enforce(anticipated=0, payload=None):
    if type(anticipated) is not int or anticipated < 0:
        raise ValueError("Anticipated storage must be a nonnegative integer number of bytes")
    measured = payload or resources()
    if measured["projectBytes"] + anticipated > PROJECT_LIMIT:
        raise RuntimeError("Project storage budget exceeded")
    if platform.system() == "Darwin" and measured["volumeUsedBytes"] + anticipated > HOST_LIMIT:
        raise RuntimeError("Mac storage budget exceeded")
    if measured["freeBytes"] < anticipated + 100 * 1024 * 1024:
        raise RuntimeError("Insufficient free space for bounded workload")
    return measured


def version(name, *args):
    binary = shutil.which(name)
    if not binary:
        return None
    try:
        result = subprocess.run(
            [binary, *args], text=True, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, check=False, timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        # Tooling may disappear after discovery or hang while initializing.
        return None
    return result.stdout.strip().split("\n")[0] if result.returncode == 0 else None


def report():
    try:
        numpy = importlib.metadata.version("numpy")
    except importlib.metadata.PackageNotFoundError:
        numpy = None
    return {
        "platform": platform.platform(), "machine": platform.machine(), "cpuCount": os.cpu_count(),
        "processor": version("sysctl", "-n", "machdep.cpu.brand_string") or platform.processor(),
        "gpu": "No GPU backend in this project",
        "precision": {"mantissaBits": __import__("sys").float_info.mant_dig, "learning": "float64"},
        "tools": {"python": platform.python_version(), "numpy": numpy, "rust": version("rustc", "--version"),
                  "cargo": version("cargo", "--version"), "node": version("node", "--version"),
                  "npm": version("npm", "--version"), "graphviz": version("dot", "-V")},
        "data": {"synthetic": True, "permissionedReal": False, "rawGenotypeIngest": False},
        "permissions": {"workspaceWrite": os.access(ROOT, os.W_OK), "paidResources": False, "server": "loopback"},
        "storage": enforce(),
    }


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
