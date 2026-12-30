"""Checks that several test files ask for, done once for each run of the tests. The vectors command takes about 23 seconds
on CI's Python 3.10, and eight tests ran it one after the other. No test writes into the clone, so one answer holds for all."""

from __future__ import annotations

import functools
import subprocess
import sys
from pathlib import Path

from tools import vectors

ROOT = Path(__file__).resolve().parent.parent


@functools.lru_cache(maxsize=None)
def command(*argv: str) -> subprocess.CompletedProcess:
    """`python3 -m fidune_agents <argv>` in the clone, as CI and the ports call it."""
    return subprocess.run([sys.executable, "-m", "fidune_agents", *argv], cwd=ROOT, capture_output=True, text=True)


@functools.lru_cache(maxsize=None)
def vector_files() -> dict[str, bytes]:
    """The files of spec/vectors/ as tools/vectors.py makes them, in this process. Read them, do not change them."""
    return vectors.build()
