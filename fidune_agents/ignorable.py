"""Code points nobody sees, white space and line ends, as fixed tables (review A-S4, 2026-12-27).

One table for every rule that reads a phrase, a link or a name through text a person typed or pasted: the safety
floor's matching copies (safety.readings) and the link, pressure and ads views (rules.views). The enclave's crates
and the app take the same tables (spec/FORMAT.md "The code safety floor"); a port must not derive them from its own
regex engine (Python's, Rust's and ICU's `\\s` differ) or from a newer Unicode version without a reviewed change here.

    DEFAULT_IGNORABLE   Unicode Default_Ignorable_Code_Point (DerivedCoreProperties.txt, Unicode 16.0): 4,174 code
                        points, as inclusive ranges. NFKC maps U+3164 and U+FFA0 to U+1160, also in the table.
    WHITE_SPACE         what a run of white space is made of: Python's `\\s` on str = Unicode White_Space (25) plus
                        U+001C..U+001F (29 code points; Rust's char::is_whitespace and ICU's \\s lack U+001C..U+001F).
    LINE_ENDS           the WHITE_SPACE code points that end a line (str.splitlines): U+000A..U+000D, U+001C..U+001E,
                        U+0085, U+2028, U+2029.
"""

from __future__ import annotations

DEFAULT_IGNORABLE = (
    (0x00AD, 0x00AD), (0x034F, 0x034F), (0x061C, 0x061C), (0x115F, 0x1160), (0x17B4, 0x17B5), (0x180B, 0x180F),
    (0x200B, 0x200F), (0x202A, 0x202E), (0x2060, 0x206F), (0x3164, 0x3164), (0xFE00, 0xFE0F), (0xFEFF, 0xFEFF),
    (0xFFA0, 0xFFA0), (0xFFF0, 0xFFF8), (0x1BCA0, 0x1BCA3), (0x1D173, 0x1D17A), (0xE0000, 0xE0FFF),
)
WHITE_SPACE = (
    (0x0009, 0x000D), (0x001C, 0x0020), (0x0085, 0x0085), (0x00A0, 0x00A0), (0x1680, 0x1680), (0x2000, 0x200A),
    (0x2028, 0x2029), (0x202F, 0x202F), (0x205F, 0x205F), (0x3000, 0x3000),
)
LINE_ENDS = ((0x000A, 0x000D), (0x001C, 0x001E), (0x0085, 0x0085), (0x2028, 0x2029))


def _set(ranges) -> frozenset:
    return frozenset(c for a, b in ranges for c in range(a, b + 1))


def _class(ranges, exclude=()) -> str:
    """A regex character class body (no brackets) of `ranges` minus `exclude`."""
    keep = sorted(_set(ranges) - _set(exclude))
    out, i = [], 0
    while i < len(keep):
        j = i
        while j + 1 < len(keep) and keep[j + 1] == keep[j] + 1:
            j += 1
        out.append(f"\\U{keep[i]:08x}" if i == j else f"\\U{keep[i]:08x}-\\U{keep[j]:08x}")
        i = j + 1
    return "".join(out)


IGNORABLE_SET = _set(DEFAULT_IGNORABLE)
DROP = {c: None for c in IGNORABLE_SET}             # str.translate: remove every ignorable
WHITE_SPACE_CLASS = _class(WHITE_SPACE)             # [..]+ = a run of white space
LINE_SPACE_CLASS = _class(WHITE_SPACE, LINE_ENDS)   # white space that does not end a line
LINE_ENDS_TO_LF = {c: "\n" for c in _set(LINE_ENDS)}


def is_ignorable(ch: str) -> bool:
    return ord(ch) in IGNORABLE_SET
