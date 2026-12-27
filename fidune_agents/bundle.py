"""`fidune.bundle.v1`: one package as one byte string (plan 20261207-1021, D-ST3).

    {"files":{"rel/path":"utf8 text",...},"format":"fidune.bundle.v1","manifest":{...}}

Written as canonical JSON (`canonical.py`: sorted keys, "," and ":" separators, UTF-8, integral numbers as
integers). The digest is sha256 of those exact bytes; the plane and the enclave hash the bytes they store or receive.
Bundles have more than one writer: this one, the portal's `lib/bundle.js`, and `experience.build_experience`, which
writes an experience manifest again to digest it. They give the same bytes for the same value because each replays
spec/vectors/canonical-json-v1.json (AG-6); a port that compares the digest of bytes it did not write must still hash
the bytes it holds. `files` holds every file the manifest names (instructions,
knowledge, content, programs, update texts, tests), nothing else. A `fidune.experience.v1` manifest (experience or
Space) names no files, so its `files` is `{}`; `load_bundle` dispatches on `manifest.format`.
"""

from __future__ import annotations

import hashlib

from . import canonical
from . import package as pkgmod

FORMAT = "fidune.bundle.v1"
MAX_BYTES = 64 * 1024
MAX_FILES = 64


def make_bundle(pkg) -> bytes:
    """The canonical bytes of a loaded package. Refused over 64 KB or 64 files (`bundle.size`)."""
    files = dict(pkg.files)
    if len(files) > MAX_FILES:
        raise pkgmod.PackageError([f"[bundle.files] {len(files)} files; at most {MAX_FILES}"])
    doc = {"files": files, "format": FORMAT, "manifest": pkg.manifest}
    try:
        data = canonical.encode(doc)
    except ValueError as e:  # NaN, an infinity or a lone surrogate: not JSON or not UTF-8
        raise pkgmod.PackageError([f"[bundle.format] not canonical JSON: {e}"]) from None
    if len(data) > MAX_BYTES:
        raise pkgmod.PackageError([f"[bundle.size] the bundle is {len(data)} bytes; at most {MAX_BYTES}"])
    return data


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_bundle(data: bytes, pii: bool = False, today=None):
    """Parse bundle bytes (caps checked before parsing) and run every package rule on them."""
    if len(data) > MAX_BYTES:
        raise pkgmod.PackageError([f"[bundle.size] the bundle is {len(data)} bytes; at most {MAX_BYTES}"])
    from . import experience
    try:
        doc, dups = experience.parse_json(data.decode("utf-8"), in_bundle=True)  # refuses deep nesting first
    except pkgmod.PackageError:
        raise
    except (UnicodeDecodeError, ValueError):
        raise pkgmod.PackageError(["[bundle.format] not UTF-8 JSON"]) from None
    if not isinstance(doc, dict) or set(doc) != {"files", "format", "manifest"} or doc["format"] != FORMAT:
        raise pkgmod.PackageError([f"[bundle.format] expected exactly files, format = {FORMAT!r}, manifest"])
    files, manifest = doc["files"], doc["manifest"]
    if not isinstance(files, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in files.items()):
        raise pkgmod.PackageError(["[bundle.format] files must map paths to text"])
    if len(files) > MAX_FILES:
        raise pkgmod.PackageError([f"[bundle.files] {len(files)} files; at most {MAX_FILES}"])
    if not isinstance(manifest, dict):
        raise pkgmod.PackageError(["[bundle.format] manifest must be an object"])
    if experience.is_experience(manifest):  # fidune.experience.v1: everything inline, files is {}
        if dups:  # anywhere in the bundle; an agent bundle keeps the old last-key-wins parse
            raise pkgmod.PackageError(experience.duplicate_key_errors(dups))
        if files:
            raise pkgmod.PackageError([f"[bundle.files] files the manifest does not name: {sorted(files)}"])
        return experience.build_experience(manifest, pii=pii, today=today)
    pkg = pkgmod.build(manifest, pkgmod._bundle_reader(files), root=None, pii=pii)
    extra = sorted(set(files) - set(pkg.files))
    if extra:
        raise pkgmod.PackageError([f"[bundle.files] files the manifest does not name: {extra}"])
    return pkg
