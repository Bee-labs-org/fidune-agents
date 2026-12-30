"""Canonical JSON (AG-6): the one way this package writes the JSON bytes it hashes or compares.

    dumps(value) -> str      encode(value) -> bytes (UTF-8)

- Keys sorted by code point (Python `str` order; never by UTF-16 unit), "," and ":" separators, no white space.
- Strings as they are in UTF-8; only `"`, `\\` and C0 controls escaped (\\b \\f \\n \\r \\t, the others as \\u00xx).
  DEL, U+2028 and U+2029 are written as they are. A lone surrogate is refused (it is not UTF-8).
- A number whose value is integral is written as an integer: its exact decimal digits (1.0 -> 1, 1e16 ->
  10000000000000000, -0.0 -> 0), as every JavaScript writer sees it. Any other number is written as Python's `repr`
  (the shortest digits that read back the same, exponent form below 1e-4: 1e-05, 1.5e-07). NaN and infinities
  are refused.

Vectors: spec/vectors/canonical-json-v1.json (canonical_vectors.py). These writers use it: bundles
(`bundle.make_bundle`, `experience.canonical_bundle`), hosted release manifests (`hosted.canonical`), templates
(`templates.dump_json`), publications, proposals, scenario reports (`report.dumps`) and the surface caps
(`surface.canonical`); the portal's `lib/bundle.js` and the ports replay the same file. Two hashes do not, because
their bytes are stored or recorded (review A-S3): `state.payload_hash` (kept in every instance's cases and sent back to
approve) and the package fingerprint (`package.build`, printed by validate and submit).
Until 2026-12-27 the Python writers wrote an integral float as `1.0` and the portal as `1` (review AG-6).
"""

from __future__ import annotations

import json
import math
from typing import Any


def _ints(value: Any) -> Any:
    """A copy with every integral float as an int; NaN and infinities refused. Iterative (no depth limit here)."""
    def num(v: float) -> Any:
        if not math.isfinite(v):
            raise ValueError(f"{v!r} is not JSON")
        return int(v) if v.is_integer() else v

    if isinstance(value, float):
        return num(value)
    if not isinstance(value, (dict, list)):
        return value
    root: Any = {} if isinstance(value, dict) else []
    stack = [(value, root)]
    while stack:
        src, dst = stack.pop()
        items = src.items() if isinstance(src, dict) else enumerate(src)
        for k, v in items:
            if isinstance(v, float):
                v = num(v)
            elif isinstance(v, (dict, list)):
                child: Any = {} if isinstance(v, dict) else []
                stack.append((v, child))
                v = child
            if isinstance(dst, dict):
                dst[k] = v
            else:
                dst.append(v)
    return root


def dumps(value: Any) -> str:
    return json.dumps(_ints(value), sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def encode(value: Any) -> bytes:
    """UTF-8 bytes of `dumps(value)`; a lone surrogate raises UnicodeEncodeError (a ValueError)."""
    return dumps(value).encode("utf-8")
