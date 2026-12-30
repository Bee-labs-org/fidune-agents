"""Canonical-JSON vectors (AG-6): spec/vectors/canonical-json-v1.json, written by vectors.py.

    {"format": "fidune.canonical-json-vectors.v1", "spec": "fidune_agents/canonical.py",
     "cases": [{name, json, expect: {canonical, sha256} | {refused: true}, why}]}

`json` is a JSON text; read it with the language's JSON parser and write it with the canonical writer: the result
must be `canonical` exactly (`sha256` is of its UTF-8 bytes), or the parser or the writer must refuse it. Every
`canonical` below is written by hand; `cases()` raises when canonical.py disagrees. Integer literals stay within
+-(2^53 - 1): a JavaScript parser rounds a longer one before any writer sees it (validators refuse them anyway).
"""

from __future__ import annotations

import hashlib
import json

from fidune_agents import canonical

FORMAT = "fidune.canonical-json-vectors.v1"
R = None  # refused

_DEEP_A = "[" * 65 + "1" + "]" * 65
_DEEP_O = '{"a":' * 65 + "1" + "}" * 65

# (name, json text, canonical text or R, why)
CASES = [
    # --- numbers
    ("int", "12", "12", "an integer as it is"),
    ("int-negative", "-7", "-7", "sign kept"),
    ("minus-zero-int", "-0", "0", "-0 is 0"),
    ("minus-zero-float", "-0.0", "0", "-0.0 is integral: 0"),
    ("integral-float", "1.0", "1", "an integral number is an integer (Python wrote 1.0 until 2026-12-27)"),
    ("integral-float-trailing-zeros", "4.000", "4", "trailing zeros"),
    ("integral-exponent", "1E+2", "100", "exponent, capital E"),
    ("integral-zero-exponent", "0e5", "0", "zero with an exponent"),
    ("integral-2-53", "9007199254740992.0", "9007199254740992", "2^53 as a float"),
    ("integral-1e16", "1e16", "10000000000000000", "Python's repr would say 1e+16"),
    ("integral-1-5e16", "1.5e16", "15000000000000000", "exact digits"),
    ("integral-1e21", "1e21", "1000000000000000000000", "JavaScript's own toString says 1e+21"),
    ("integral-1e22", "1e22", "10000000000000000000000", "exact digits of the double"),
    ("integral-1e23", "1e23", "99999999999999991611392", "the double nearest 1e23 is not 10^23"),
    ("fraction", "2.50", "2.5", "shortest digits"),
    ("fraction-negative", "-1.5", "-1.5", "sign kept"),
    ("fraction-tenth", "0.1", "0.1", "shortest digits that read back the same"),
    ("fraction-sum", "0.30000000000000004", "0.30000000000000004", "17 digits when needed"),
    ("fraction-1e-4", "0.0001", "0.0001", "1e-4 still plain"),
    ("fraction-1e-5", "0.00001", "1e-05", "below 1e-4: exponent with two digits"),
    ("fraction-1-5e-7", "1.5e-7", "1.5e-07", "exponent form"),
    ("fraction-big", "123456.789", "123456.789", "plain form"),
    ("fraction-smallest", "5e-324", "5e-324", "the smallest double"),
    ("fraction-1e-300", "1.7976931348623157e-300", "1.7976931348623157e-300", "three exponent digits"),
    ("nan", "NaN", R, "not JSON: the parser or the writer refuses"),
    ("infinity", "Infinity", R, "not JSON"),
    ("overflow", "1e400", R, "reads as infinity: refused"),
    ("number-in-array", "[1.0,2.5,-0.0,3]", "[1,2.5,0,3]", "inside containers too"),
    # --- strings and escapes
    ("controls", '"\\u0000\\u0001\\u001f"', '"\\u0000\\u0001\\u001f"', "C0 controls as \\u00xx, lower-case hex"),
    ("short-escapes", '"\\b\\f\\n\\r\\t"', '"\\b\\f\\n\\r\\t"', "the five short escapes"),
    ("quote-backslash", '"a\\"b\\\\c"', '"a\\"b\\\\c"', "quote and backslash"),
    ("solidus", '"a\\/b"', '"a/b"', "\\/ is written as /"),
    ("del", '"\\u007f"', '"\u007f"', "DEL is not escaped"),
    ("line-separators", '"\\u2028\\u2029"', '"\u2028\u2029"', "U+2028 and U+2029 are not escaped"),
    ("non-ascii", '"\\u00e9 \\u1ea1 \\u5b57"', '"\u00e9 \u1ea1 \u5b57"', "UTF-8 as it is, never \\u escaped"),
    ("raw-non-ascii", '"\u00e9"', '"\u00e9"', "raw UTF-8 in, the same out"),
    # --- surrogates
    ("surrogate-pair", '"\\ud83d\\ude00"', '"\U0001f600"', "a pair is one code point, four UTF-8 bytes"),
    ("surrogate-max", '"\\udbff\\udfff"', '"\U0010ffff"', "U+10FFFF"),
    ("lone-high", '"\\ud800"', R, "a lone surrogate is not UTF-8"),
    ("lone-low", '"a\\udc00b"', R, "a lone surrogate is not UTF-8"),
    ("reversed-pair", '"\\ude00\\ud83d"', R, "low then high: two lone surrogates"),
    ("surrogate-key", '{"\\ud800":1}', R, "in a key too"),
    # --- key order
    ("key-order-case", '{"b":1,"a":2,"B":3}', '{"B":3,"a":2,"b":1}', "by code point: upper case first"),
    ("key-order-code-points", '{"\\ud83d\\ude00":1,"\\uff61":2,"\\u00e9":3,"z":4}',
     '{"z":4,"\u00e9":3,"\uff61":2,"\U0001f600":1}', "U+FF61 before U+1F600 (UTF-16 order puts the emoji first)"),
    ("key-order-prefix", '{"ab":1,"a":2,"a\\u0000":3}', '{"a":2,"a\\u0000":3,"ab":1}', "a prefix first"),
    ("key-order-nested", '{"b":{"d":1,"c":2},"a":[{"f":1,"e":2}]}', '{"a":[{"e":2,"f":1}],"b":{"c":2,"d":1}}',
     "every object, at every level"),
    ("array-order", '[3,1,2]', '[3,1,2]', "arrays keep their order"),
    # --- white space, literals, empties
    ("white-space", ' { "a" : [ 1 , true , null ] , "b" : false } ', '{"a":[1,true,null],"b":false}', "no white space"),
    ("empties", '{"a":{},"b":[],"c":""}', '{"a":{},"b":[],"c":""}', "empty containers and string"),
    ("scalar", "true", "true", "a scalar at the top"),
    # --- depth
    ("depth-65-arrays", _DEEP_A, _DEEP_A, "65 levels: a bundle around a manifest 64 deep (MAX_JSON_DEPTH)"),
    ("depth-65-objects", _DEEP_O, _DEEP_O, "65 levels of objects"),
]


def cases() -> list[dict]:
    out, names = [], set()
    for name, text, want, why in CASES:
        if name in names:
            raise AssertionError(f"duplicate canonical-json vector {name}")
        names.add(name)
        try:
            got = canonical.dumps(json.loads(text))
            got.encode("utf-8")
        except ValueError:
            got = None
        if got != want:
            raise AssertionError(f"canonical-json vector {name}: canonical.py gives {got!r}, the vector says {want!r}")
        expect = {"refused": True} if want is None else \
            {"canonical": want, "sha256": hashlib.sha256(want.encode("utf-8")).hexdigest()}
        out.append({"name": name, "json": text, "expect": expect, "why": why})
    return out
