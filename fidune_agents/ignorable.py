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
    APOSTROPHES         F9 (audit8 C2, 2026-12-28): 30 apostrophe look-alikes, each read as U+0027 BEFORE NFKC (NFKC turns
                        U+00B4, U+0384, U+1FBD, U+1FBF, U+1FFD, U+1FFE into a space and a mark): what a keyboard, an iPhone
                        (U+2019) or a paste puts where "don't" has U+0027. safety.fold and rules.views map them; a crisis
                        reader maps them in the text it matches, not where it looks for quote pairs (U+2018/U+2019 stay quote
                        marks for the voice there).
    BLANKS              F9 (audit8 C3): U+200B, U+115F, U+1160, U+2800, U+3164, U+FFA0, which show as nothing or as a blank.
                        Every copy that drops the ignorables drops them too (U+2800 is not Default_Ignorable: this second
                        table keeps the Unicode one as it is); when a text holds one, one more copy reads all six as a space
                        (before F9: U+200B only), so "I<U+3164>want<U+3164>to<U+3164>die" reads as words.
Look-alike letters of other scripts (Cyrillic "а", Greek "ο") are not folded: no table here maps letters.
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


APOSTROPHES = (
    0x0060, 0x00B4, 0x02B9, 0x02BB, 0x02BC, 0x02BD, 0x02BE, 0x02C8, 0x02CA, 0x02CB, 0x02F4, 0x0374, 0x0384, 0x055A,
    0x055D, 0x07F4, 0x07F5, 0x1FBD, 0x1FBF, 0x1FEF, 0x1FFD, 0x1FFE, 0x2018, 0x2019, 0x201B, 0x2032, 0x2035, 0xA78C,
    0xFF07, 0xFF40,
)
BLANKS = (0x200B, 0x115F, 0x1160, 0x2800, 0x3164, 0xFFA0)

IGNORABLE_SET = _set(DEFAULT_IGNORABLE)
BLANK_SET = frozenset(BLANKS)
APOSTROPHE_TO_QUOTE = {c: "'" for c in APOSTROPHES}  # str.translate: each look-alike as U+0027
DROP = {c: None for c in IGNORABLE_SET | BLANK_SET}  # str.translate: remove every ignorable and every blank
BLANKS_AS_SPACE = {**DROP, **{c: " " for c in BLANKS}}  # the extra copy: each blank a space
# The two copies made before F9, kept beside the new ones when a text holds a blank, so that nothing read before F9 is
# lost (F9, R3a's question asked of R2: "I wan<U+115F>t<U+200B>to die" is read only with U+200B a space and U+115F gone).
BEFORE_F9_DROP = {c: None for c in IGNORABLE_SET}            # the ignorables removed; U+2800 kept
BEFORE_F9_ZWSP_AS_SPACE = {**BEFORE_F9_DROP, 0x200B: " "}    # and U+200B a space
WHITE_SPACE_CLASS = _class(WHITE_SPACE)             # [..]+ = a run of white space
LINE_SPACE_CLASS = _class(WHITE_SPACE, LINE_ENDS)   # white space that does not end a line
LINE_ENDS_TO_LF = {c: "\n" for c in _set(LINE_ENDS)}


def is_ignorable(ch: str) -> bool:
    return ord(ch) in IGNORABLE_SET
