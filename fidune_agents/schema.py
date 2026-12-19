"""A small JSON Schema validator for the subset of draft 2020-12 that fidune_agents/fidune-agent-v1.schema.json uses.

Supported keywords: type, required, properties, additionalProperties (boolean), enum, pattern,
minLength, maxLength, minimum, maximum, items, minItems, maxItems, uniqueItems. `type` may be a list of names
(`["integer", "null"]`) and "null" is a type: the component data schemas (spec/components/) use both; the package
schemas do not.
Anything else in a schema is a programming error and raises, so the schema file and this
validator cannot silently drift apart.
"""

from __future__ import annotations

import re
from typing import Any

SUPPORTED = {
    "$schema", "$id", "title", "description",
    "type", "required", "properties", "additionalProperties", "enum", "pattern",
    "minLength", "maxLength", "minimum", "maximum", "items", "minItems", "maxItems", "uniqueItems",
}

_TYPES = {
    "object": dict,
    "array": list,
    "string": str,
    "boolean": bool,
}


def _is_type(value: Any, name) -> bool:
    if isinstance(name, list):
        return any(_is_type(value, n) for n in name)
    if name == "null":
        return value is None
    if name == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if name == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return isinstance(value, _TYPES[name])


def _anchor_end(pattern: str) -> str:
    """A pattern ending in `$` must end at the end of the string, as in Rust's regex: Python's `$` also matches
    before a final newline, so "1.0.0\n" would pass "^[0-9]+...$". Rewrite that `$` as `\\Z`."""
    if pattern.endswith("$") and not pattern.endswith("\\$"):
        return pattern[:-1] + r"\Z"
    return pattern


def validate(value: Any, schema: dict, path: str = "$") -> list[str]:
    """Return a list of human-readable errors; empty means valid."""
    unknown = set(schema) - SUPPORTED
    if unknown:
        raise ValueError(f"schema at {path} uses unsupported keywords: {sorted(unknown)}")
    errors: list[str] = []
    expected = schema.get("type")
    if expected and not _is_type(value, expected):
        want = " or ".join(expected) if isinstance(expected, list) else expected
        return [f"{path}: expected {want}, got {type(value).__name__}"]
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: {value!r} is not one of {schema['enum']}")
    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            errors.append(f"{path}: shorter than {schema['minLength']} characters")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            errors.append(f"{path}: longer than {schema['maxLength']} characters")
        if "pattern" in schema and not re.search(_anchor_end(schema["pattern"]), value):
            errors.append(f"{path}: {value!r} does not match {schema['pattern']}")
    if _is_type(value, "number"):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path}: {value} is below {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{path}: {value} is above {schema['maximum']}")
    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{path}: missing required field '{key}'")
        props = schema.get("properties", {})
        for key, item in value.items():
            if key in props:
                errors.extend(validate(item, props[key], f"{path}.{key}"))
            elif schema.get("additionalProperties") is False:
                errors.append(f"{path}: unknown field '{key}'")
    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            errors.append(f"{path}: needs at least {schema['minItems']} items")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errors.append(f"{path}: has more than {schema['maxItems']} items")
        if schema.get("uniqueItems"):
            seen = []
            for item in value:
                if item in seen:
                    errors.append(f"{path}: duplicate item {item!r}")
                seen.append(item)
        if "items" in schema:
            for i, item in enumerate(value):
                errors.extend(validate(item, schema["items"], f"{path}[{i}]"))
    return errors
