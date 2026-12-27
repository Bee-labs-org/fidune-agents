"""The pinned type check (AG-10): mypy MYPY on fidune_agents/ for Python 3.10 (pyproject.toml [tool.mypy]).

    python3 -m pip install mypy==1.15.0
    python3 tools/typecheck.py --check     # CI: no error that is not in tools/mypy-baseline.txt, and none of it fixed
    python3 tools/typecheck.py --write     # rewrite the baseline (after fixing errors; never to hide a new one)

The baseline holds the errors the package had when the check was added (2026-12-27), one per line, as
`path: error: message [code]` without line numbers, so moving code does not fail the check. A new error fails; an
error that is gone also fails until the baseline loses its line, so the list only gets shorter.
"""

from __future__ import annotations

import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASELINE = ROOT / "tools" / "mypy-baseline.txt"
MYPY = "1.15.0"
_LINE = re.compile(r"^([^:]+):\d+(?::\d+)?: error: (.*)$")


def errors() -> list[str]:
    try:
        import mypy.version
    except ImportError:
        sys.exit(f"mypy is not installed: python3 -m pip install mypy=={MYPY}")
    if mypy.version.__version__ != MYPY:
        sys.exit(f"mypy {mypy.version.__version__} is installed; the check is pinned to {MYPY}")
    out = subprocess.run([sys.executable, "-m", "mypy", "--no-error-summary", "--no-pretty", "--show-error-codes",
                          "--hide-error-context", "--no-color-output"], cwd=ROOT, capture_output=True, text=True)
    if out.returncode not in (0, 1) or out.stderr.strip():
        sys.exit(f"mypy did not run: {out.stderr.strip() or out.returncode}")
    found = []
    for line in out.stdout.splitlines():
        m = _LINE.match(line)
        if m:
            found.append(f"{m.group(1)}: error: {re.sub(r'line [0-9]+', 'line N', m.group(2))}")
    return sorted(found)


def main(argv: list[str]) -> int:
    if argv not in (["--check"], ["--write"]):
        print(__doc__)
        return 2
    now = errors()
    if argv == ["--write"]:
        BASELINE.write_text("".join(e + "\n" for e in now), encoding="utf-8")
        print(f"{BASELINE.relative_to(ROOT)}: {len(now)} errors")
        return 0
    base = Counter(BASELINE.read_text(encoding="utf-8").splitlines())
    got = Counter(now)
    new, gone = got - base, base - got
    for e in sorted(new.elements()):
        print("new: " + e)
    for e in sorted(gone.elements()):
        print("fixed (remove it from tools/mypy-baseline.txt): " + e)
    if new or gone:
        return 1
    print(f"type check: no new error ({sum(base.values())} in the baseline, mypy {MYPY})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
