"""`fidune.bundle.v1`: one package as one byte string (plan 20261207-1021, D-ST3).

    {"files":{"rel/path":"utf8 text",...},"format":"fidune.bundle.v1","manifest":{...}}

Written once, here, as canonical JSON (sorted keys, "," and ":" separators, ensure_ascii=False,
UTF-8). The digest is sha256 of those exact bytes; the plane and the enclave hash the bytes they
store or receive and nobody re-serialises. `files` holds every file the manifest names (instructions,
knowledge, content, programs, update texts, tests), nothing else.
"""

from __future__ import annotations

import hashlib
import json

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
    data = json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    if len(data) > MAX_BYTES:
        raise pkgmod.PackageError([f"[bundle.size] the bundle is {len(data)} bytes; at most {MAX_BYTES}"])
    return data


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_bundle(data: bytes, pii: bool = False):
    """Parse bundle bytes (caps checked before parsing) and run every package rule on them."""
    if len(data) > MAX_BYTES:
        raise pkgmod.PackageError([f"[bundle.size] the bundle is {len(data)} bytes; at most {MAX_BYTES}"])
    try:
        doc = json.loads(data.decode("utf-8"))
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
    pkg = pkgmod.build(manifest, pkgmod._bundle_reader(files), root=None, pii=pii)
    extra = sorted(set(files) - set(pkg.files))
    if extra:
        raise pkgmod.PackageError([f"[bundle.files] files the manifest does not name: {extra}"])
    return pkg
