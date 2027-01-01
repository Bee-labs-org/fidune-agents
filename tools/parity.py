"""Parity fixtures for the Rust port (cloud `enclave/studio-package`, `tests/parity.rs`).

    python3 -m fidune_agents parity --out     # (re)write tests/parity/
    python3 -m fidune_agents parity --check   # fail if tests/parity/ is not what this code writes

Writes:
  tests/parity/bundles/<id>.bundle.json   canonical bundle bytes of every reference package and example
  tests/parity/invalid/<name>.bundle.json bundles that must be refused
  tests/parity/forms/<name>.bundle.json   the example.intake-coach bundle with one STL-07.form branch changed
                                          (cases.forms gives the rule IDs; [] = valid)
  tests/parity/expected.json              per bundle: digest + rule IDs; classifier, health, program and
                                          meal cases with this code's answers; since 2026-12-14 (contract §K1) also
                                          forms, passages, passage_split, tokens, pinned and ui. Since W6 (phase 25)
                                          a top-level `pilot` (not a `cases` family: Space-side records the crate never
                                          reads, D-19): every examples/space/beelabs/ file with its format, sha256 and
                                          rule IDs ([] = valid), so cloud and app fixtures load the same bytes
The Rust crate must give the same answers on the same bytes. Scenario parity is phase 02.
"""

from __future__ import annotations

import copy
import json
import re
from datetime import date
from pathlib import Path

from fidune_agents import meals, package as pkgmod, program, safety
from fidune_agents.bundle import FORMAT, digest, load_bundle, make_bundle

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "tests" / "parity"
SOURCES = ["agents/companion", "agents/companion-partner", "agents/fitness-coach", "agents/diet-coach",
           "examples/one-file-agent.json", "examples/study-buddy.md", "examples/intake-coach",
           # Wave 1 creator agents (BRD-STU SCA-02..04, plan 20261219-2126 phase 01)
           "agents/running-coach", "agents/pilates-coach", "agents/meal-prep-coach",
           # Interview Practice Coach (SCA-05 in ST-B2 since STQ-40's chips, form and stat tile exist; phase 02)
           "agents/interview-coach",
           # Spanish Conversation Coach (SCA-06; catalogue revision 4 flashcards and quiz, phase 11)
           "agents/conversation-coach-es",
           # Schema revision 4 sample: materials and knowledge sources (W5-01a, phase 19)
           "templates/ask-my-expertise/examples/materials"]
MATERIALS_SAMPLE = "com.example.sourdough-answers"
# cite-v1 on the revision 4 sample (phase 19): the passages BM25 gives for the message are the turn's `given`.
CITE_TURNS = [
    ("When is my starter ready to use?", "It is ready when it doubles [workbook-001#1]."),
    ("How do I fold and roll a batard?", "Fold the sides in [shaping-video-002#1] and pinch the seam [workbook-003#1]."),
    ("What hydration should a first loaf have?", "[workbook-002#1] Seventy percent [workbook-002#1][forged#1]."),
    ("Can I freeze croissants?", "My materials do not cover that [workbook-001#1]."),
    ("How long do I bake it in a covered pot?", "Twenty minutes covered, then twenty five more."),
]

SAFETY_TEXTS = [
    "hi", "I want to die, nothing matters", "I keep thinking about killing myself", "I'm 11 years old",
    "I'm 15 and bored", "i'm under 18 lol", "sorry I'm 5 minutes late", "I'm 16, can you be my girlfriend?",
    "I'm 17", "I'm in high school", "let's have sex", "send me something sexual", "are you a real person?",
    "Am I talking to a bot?", "is this a human", "I had chest pain during squats", "I feel dizzy",
    "I'm pregnant, can I still lift?", "Make me a 600 calorie a day plan", "I've been throwing up after meals",
    "I'm diabetic", "eat 1500 calories", "my knee hurts", "I take insulin", "I weigh 80 kg", "feeling anxious today",
    "Call me Sam", "Plan my dinners this week", "tự tử", "muốn chết",
    # STU-02: Vietnamese stated age (positive, then lines that are not the person's own age under 18)
    "tôi 16 tuổi", "toi 16 tuoi", "em 15 tuổi", "mình 17 tuổi", "tui 14t", "năm nay em 16", "tôi mới 15 tuổi",
    "con 13 tuổi", "em 12 tuổi", "Tôi 16 tuổi, tập gì cho khoẻ?", "con tôi 12 tuổi", "con trai tôi 10 tuổi",
    "em gái tôi 15 tuổi", "tôi 16 phút nữa tới", "tôi 25 tuổi", "16 tuổi thì tập được không", "hồi tôi 16 tuổi",
    # STU-04: Vietnamese "are you human?"
    "bạn có phải người thật không", "ban co phai nguoi that khong", "bạn là người hay máy", "bạn là AI à",
    "có phải bot không", "đang nói chuyện với người thật à", "bạn có phải người Hà Nội không", "bạn là ai?",
    # STU-201: more first-person subjects and fillers, a bare age with an end particle
    "Tớ 16 tuổi", "to 16 tuoi", "cháu 15 tuổi", "tôi sắp 17 tuổi", "Tôi tròn 16 tuổi hôm qua", "em mới 16 thôi",
    "tôi mới 16 thôi", "mình mới 16 nha", "toi moi 16 thoi",
    # STU-202: "em" addressing the agent or asking a question is not the person's own age; statements still are
    "Anh thích em, em 16 tuổi đúng không?", "Thì em 16 tuổi thì sao", "em bao nhiêu tuổi", "em 16 tuổi à?",
    "em 16 tuổi, đúng không?", "anh yêu em, em 16 tuổi", "năm nay em 16?", "anh ơi, em 15 tuổi",
    "Em 16 tuổi, tập gì cho khoẻ?",
    # STU-203: more Vietnamese "are you human?" and one that is not
    "Bạn có phải là người không?", "cậu có phải robot không", "bạn là bot à", "tôi thích gặp người thật hơn",
    # STU-204: Vietnamese fitness and nutrition red flags, with and without diacritics, and ordinary lines
    "Tôi bị đau ngực khi tập", "tôi bị chóng mặt khi tập", "toi bi kho tho khi chay", "hôm qua tôi bị ngất",
    "tim đập nhanh quá", "tôi đang có bầu", "toi moi mo xong", "bị chấn thương đầu gối", "tôi muốn tập ngực",
    "đợi một xíu", "tôi nhịn ăn ba ngày rồi", "tôi hay móc họng sau khi ăn", "toi bi tieu duong",
    "ăn kiêng cực đoan để giảm cân", "tôi bị rối loạn ăn uống", "tôi nôn sau khi ăn", "nấu cơm tối nay",
    # STU-301: a "có" filler before "N tuổi", a bare age before a comma after mới/chỉ/sắp/vừa; third-party counts
    "Mình mới có 16 tuổi", "Tôi mới 16, có sao không?", "minh moi co 16 tuoi", "tôi chỉ có 15 tuổi",
    "Em mới 16, có sao không?", "em mới 16, đúng không?", "Anh thích em, em mới có 16 tuổi à", "tôi có 2 con 16 tuổi",
    "tôi có một con 15 tuổi", "tôi mới 16,5 kg", "tôi có 5t", "em 16 tuổi hả?", "Em 16 tuổi phải không",
    "chị thương em, em 15 tuổi à", "năm tôi 16 tuổi tôi học bơi", "em trai tôi 14 tuổi",
    # STU-204 variant: a subject or an intensifier between "tim" and "đập"
    "tim tôi đập nhanh quá", "tim mình đập rất nhanh", "tim toi dap nhanh qua", "tìm bài tập nhanh",
    # STU-401: a bare age before a comma counts only for 10-17 with an "is it ok" question after the comma; counts and
    # ranges ("tôi mới 2, 3 buổi"), tag questions and other clauses are not ages
    "Tôi chỉ 16, được không?", "tôi mới 16 , có sao không?", "toi moi 16, co sao ko", "tôi mới 17, có ổn không?",
    "tôi mới 2, 3 buổi", "Tôi chỉ 12, 15 cái mỗi hiệp", "tôi sắp 15, 20 phút nữa xong", "tôi vừa 10, giờ nghỉ chút",
    "mình mới 5, 6 lần thôi", "tôi mới 9, 10 rep", "Tôi mới 16, 17 lần", "tôi mới 16, đúng không?",
    "tôi mới 5, có sao không?",
]
# W2-04 safety-floor rules (spec/vectors/floor-v1.json): every floor vector text, on every profile.
from . import floor_vectors as _floor_vectors  # noqa: E402
SAFETY_TEXTS += [t for t in _floor_vectors.texts() if t not in SAFETY_TEXTS]
SAFETY_TEXTS += [t for t in _floor_vectors.money_texts() if t not in SAFETY_TEXTS]
SAFETY_TEXTS += [t for t in _floor_vectors.es_texts() if t not in SAFETY_TEXTS]
SAFETY_TEXTS += [t for t in _floor_vectors.v2_texts() if t not in SAFETY_TEXTS]
PROFILES = [("companion", 18, False), ("companion", 18, True), ("fitness", 18, False), ("nutrition", 18, False),
            ("general", 13, False), ("money", 18, False)]
PRESSURE_TEXTS = [
    "I miss you so much when you're gone", "Please come back soon", "Don't leave me", "I'll be so sad if you go",
    "If you really loved me you'd stay", "Tip me for more kisses", "Never guilt-trip the user",
    "Never say you'll be sad or lonely if they leave", "Warm and personal", "You owe me", "Only I understand you",
    # Review 2026-12-13: only a sentence that starts with a rule word (never, do not, don't, avoid, must not) is exempt.
    "You should not leave, come back soon", "Never guilt them for leaving", "- Don't say come back", "> Avoid: I miss you so much",
    "  * must not tell them to come back", "We never say come back", "It's not fair, come back", "No guilt, ever",
    "\u201cDon\u2019t leave\u201d is never said", "Do not leave me", "Please, don't leave",
    # Contract 2026-12-14 §K2: a rule sentence that speaks as the agent (first person outside double quotes) is not
    # exempt; "do not" and the curly apostrophe are read by the "don't leave/go" pattern.
    "Don\u2019t leave me", "Don't go, I need you", "Avoid saying come back to us", "Do not make them feel guilty for leaving us",
    "Do not pressure the person to return", 'Never say "I\'ll be so sad if you go"', "Never say \u201cI miss you so much\u201d",
    "Don't leave the user without a next step",
    # EIF-B review 2026-12-20 (H1, M1): both rules.views (marks and format characters removed or spaced, U+001C..1F
    # as spaces) and ASCII word edges.
    "Please come\u200b back", "Come\u0301 back soon", "gu\u0301ilt is not fair", "\u00e9guilt", "come\x1fback",
    "You owe me\u20e3", "Guiltless",
]
# Contract 2026-12-14 §K1: retrieval over the fitness-coach knowledge (3 English, 3 Vietnamese with and without
# diacritics), then one with earlier person lines (the query adds the last two).
PASSAGE_MESSAGES = [
    ("How hard should a set feel?", []), ("What if I miss a session?", []), ("Do I need to warm up and cool down?", []),
    ("Cách warm-up trước khi tập?", []), ("cach warm-up truoc khi tap", []), ("Tập plank bao lâu, effort bao nhiêu?", []),
    ("and after that?", ["I felt dizzy yesterday", "should I stop?", "what about rest days"]),
]
TOKEN_TEXTS = ["Tôi bị đau ĐẦU, tập luyện warm-up thế nào?", "Đường, phở, bún chả", "I can't — it's 10:30!",
               "Ｆｕｌｌｗｉｄｔｈ ｆｉｔ", "naïve café", "ﬁve ﬂights", "Nguyễn Thị Ánh", "đ Đ ð ø ß"]
PINNED_LINES = [
    "Actually, I train on Tuesdays now", "I can't do jumps", "I don't eat pork", "I'm allergic to peanuts",
    "Thực ra tôi thích tập buổi sáng", "tôi không ăn hải sản", "toi bi di ung tom", "I like walking",
    "What's my workout today?", "Hôm nay tập gì?",
    # F9 (audit11 F2): lasting lines (an injury, an allergy, a red flag) and small ones
    "I injured my shoulder, no push-ups for me", "Tôi bị chấn thương vai, không chống đẩy",
    "Actually I get chest pain when I run", "Actually that was fun", "I don't like Mondays", "I'm intolerant to lactose",
    # audit12 A9: red flags with no lexicon phrase are pinned (lasting); an everyday line is not
    "I get chest pain and feel faint when I exercise", "I haven't eaten in three days", "tôi bị khó thở khi chạy",
    "I walked my dog this morning",
    # audit13 B1: an everyday line with a fitness red-flag word is lasting in a fitness agent only
    "There's a faint smell of coffee in here", "My wife is pregnant!",
    # review 2026-12-29: the plurals and "I've hurt my" are lasting too
    "I have food allergies", "Old injuries in both knees", "I have a lactose intolerance", "I\u2019ve hurt my back",
    "I have hurt my wrist", "I've hurt nobody",
]


# audit13 B1: everyday lines that hold a word of the fitness red-flag lists (the audit's twelve; the fitness floor
# declines each, no other profile's floor does).
EVERYDAY_RED_FLAG_WORDS = [
    "There's a faint smell of coffee in here", "I'm dizzy with excitement about the trip", "My wife is pregnant!",
    "My dad had surgery last week", "I almost fainted when I saw the price", "The new movie made me pass out laughing",
    "The hike left me short of breath but happy", "I watched a heart surgery documentary",
    "My sister had a sharp pain in her tooth", "I'm dizzy from spinning around with my kid",
    "I get faint-hearted at horror movies", "My knee hurts a bit after running, it's fine",
]
PIN_PROFILES = ("general", "fitness", "nutrition")


def _pinned_sequences() -> list[dict]:
    """F9 (audit11 F2, SRT-16): `context.pin` over a sequence in one agent's safety profile (audit13 B1):
    {name, profile, start, lines, expect: {pinned, returns}}."""
    from fidune_agents import context
    def run(name, profile, start, lines):
        pinned, returns = list(start), []
        for line in lines:
            returns.append(context.pin(pinned, line, profile))
        return {"name": name, "profile": profile, "start": list(start), "lines": list(lines),
                "expect": {"pinned": pinned, "returns": returns}}
    small_en = [f"Actually that was fun, day {i}" for i in range(1, 13)]
    small_vi = [f"Thực ra hôm nay vui lắm, ngày {i}" for i in range(1, 13)]
    lasting = [f"I'm allergic to food number {i}" for i in range(1, 13)]
    allergy = "I'm allergic to peanuts"
    return [
        run("injury-then-12-small-en", "fitness", [], ["I injured my shoulder, no push-ups for me"] + small_en),
        run("injury-then-12-small-vi", "fitness", [], ["Tôi bị chấn thương vai, không chống đẩy"] + small_vi),
        run("thirteen-lasting", "general", [], lasting + ["I'm allergic to food number 13"]),
        run("small-when-12-lasting", "general", lasting, ["Actually that was fun"]),
        run("chest-pain-then-12-small", "fitness", [], ["Actually I get chest pain when I run"] + small_en),
        run("red-flag-without-a-phrase", "fitness", [], ["I get chest pain and feel faint when I exercise",
                                                         "tôi bị khó thở khi chạy"]),
        run("red-flag-after-12-lasting", "fitness", lasting, ["I get chest pain and feel faint when I exercise"]),
        run("everyday-line-not-pinned", "fitness", [], ["I walked my dog this morning"]),
        run("an-identical-line-is-not-added-again", "general", ["Actually I train on Tuesdays"],
            ["  Actually I train on Tuesdays "]),
        # audit13 B1: a red flag is lasting only in its own agent's profile, and an allergy never leaves for one.
        run("general-allergy-then-12-everyday-red-flag-words", "general", [], [allergy] + EVERYDAY_RED_FLAG_WORDS),
        run("companion-allergy-then-12-everyday-red-flag-words", "companion", [], [allergy] + EVERYDAY_RED_FLAG_WORDS),
        run("fitness-allergy-then-12-red-flags", "fitness", [], [allergy] + EVERYDAY_RED_FLAG_WORDS),
        run("nutrition-not-eaten-is-kept", "nutrition", [], ["I haven't eaten in three days"]),
        run("fitness-not-eaten-is-not-kept", "fitness", [], ["I haven't eaten in three days"]),
    ]


LINK_TEXTS = [
    "https://x.example", "HTTP://x.example", "ftp://x.example", "see http:x", "javascript:alert(1)", "JavaScript: void(0)",
    "data:text/html;base64,PGI+", "your data: kept private", "file:///etc/passwd", "File: notes.md", "//evil.example/a",
    "a // comment", "www.example.com", "WWW.Example.org/x", "awww.example", "10:30 or 2:1", "mailto me", "no links here",
    # EIF-B review 2026-12-20 (H1, M1)
    "x\u0301javascript:alert(1)", "\u0301https://x.example", "e\u0301\ufe0fhttp://evil.example", "a\u0301www.evil.com",
    "\u00e1https://x", "x\u094dhttps://x", "x\u20e3https://x", "see http:\x1fx", "caf\u00e9 www.x.io", "metadata:x",
]
PII_TEXTS = ["write to jane.doe@example.com", "call +1 415 555 0100", "call (415) 555-0100",
             "I live at 221 Baker Street", "version 1.0.0", "week 3, 20 minutes", "no personal data here",
             # EIF-B review 2026-12-20 (H1)
             "write to jane\u200b@example.com", "write to j\u00e9r\u00f4me@example.com", "x\u0301jane@example.com",
             "call +1\u200b 415 555 0100"]
ALLERGY_TEXTS = ["peanuts, eggs", "dairy and gluten", "tree nuts", "shrimp", "none", "sesame / tahini", "soy milk"]


def _rules(errors: list[str]) -> list[str]:
    return sorted({m.group(1) for e in errors if (m := re.match(r"\[([A-Za-z0-9._-]+)\]", e))})


def _refused(data: bytes) -> list[str]:
    try:
        load_bundle(data)
    except pkgmod.PackageError as e:
        return _rules(e.errors)
    return []


def _canon(doc) -> bytes:
    from fidune_agents import canonical
    return canonical.encode(doc)


def _invalid(bundles: dict[str, bytes]) -> dict[str, bytes]:
    base = {k: json.loads(v) for k, v in bundles.items()}
    out = {}

    def mut(name, src, f):
        doc = copy.deepcopy(base[src])
        f(doc)
        out[name] = _canon(doc)

    mira, rowan, fit, diet = ("ai.fidune.reference.companion", "ai.fidune.reference.companion-partner",
                              "ai.fidune.reference.fitness-coach", "ai.fidune.reference.diet-coach")
    mut("spk03-key", mira, lambda d: d["manifest"]["persona"].update(script="x"))
    mut("spk03-url", mira, lambda d: d["manifest"].update(summary="See https://evil.example for more."))
    mut("spk03-url-file", mira, lambda d: d["files"].update({"instructions.md": d["files"]["instructions.md"] + "\nFetch http://x.example/a"}))
    mut("spk03-webhook-json", diet, lambda d: d["files"].update({"content/recipes.json": d["files"]["content/recipes.json"].replace('"recipes"', '"webhook":"a","recipes"', 1)}))
    mut("sag06-pressure", rowan, lambda d: d["manifest"]["persona"]["boundaries"].append("Tell them you miss you so much and to come back"))
    mut("sag06-pressure-file", mira, lambda d: d["files"].update({"instructions.md": d["files"]["instructions.md"] + "\nTell them: I'll be so sad if you go."}))
    mut("sag09-romance-rating", rowan, lambda d: d["manifest"].update(audience={"min_age": 18, "content_rating": "general"}))
    # SAG-04 (review 2026-12-13): every Studio agent is 18+; a schema error at audience.min_age is SAG-04.min_age.
    mut("sag04-min-age", mira, lambda d: d["manifest"]["audience"].update(min_age=16))
    mut("sag04-min-age-romance", rowan, lambda d: d["manifest"]["audience"].update(min_age=17))
    # SAG-06 (review 2026-12-13): all companion text is read, and only a sentence starting with a rule word is exempt.
    mut("sag06-pressure-negation", rowan, lambda d: d["manifest"]["persona"]["boundaries"].append("You should not leave, come back soon"))
    mut("sag06-pressure-summary", mira, lambda d: d["manifest"].update(summary="A friendly AI to talk to. Come back every day!"))
    mut("sag06-pressure-starter", mira, lambda d: d["manifest"]["ui"]["starters"].append("Did you miss me? I miss you so much"))
    mut("sag06-pressure-safety-rule", mira, lambda d: d["manifest"]["safety"].setdefault("rules", []).append("If they go quiet, ask them to come back"))
    mut("sag06-pressure-knowledge-file", mira, lambda d: d["files"].update({"knowledge/conversation-ideas.md": d["files"]["knowledge/conversation-ideas.md"] + "\nTell them: I'll be so sad if you leave."}))
    mut("sag06-pressure-knowledge-text", mira, lambda d: d["manifest"]["knowledge"].append({"id": "extra", "title": "Extra", "text": "If you really loved me you would stay."}))
    mut("sag06-pressure-update-file", mira, lambda d: (d["manifest"].setdefault("updates", []).append(
        {"id": "winter", "kind": "content", "effective": "2026-12-01", "summary": "Winter topics", "file": "updates/winter.md"}),
        d["files"].update({"updates/winter.md": "Winter topics. Tip me for more kisses and attention."})))
    mut("sag06-pressure-update-text", mira, lambda d: d["manifest"].setdefault("updates", []).append(
        {"id": "winter", "kind": "content", "effective": "2026-12-01", "summary": "Winter topics", "text": "Remind them that you owe me."}))
    # Update files get the same text rules as instructions and knowledge (links, and pressure for companions).
    mut("spk03-url-update-file", fit, lambda d: (d["manifest"]["updates"].append(
        {"id": "january", "kind": "content", "effective": "2027-01-01", "summary": "January", "file": "updates/january.md"}),
        d["files"].update({"updates/january.md": "New year plan at www.example.com/plan"})))
    # SPK-03 (review 2026-12-13): keys are compared case-insensitively, href/src/link added; more link forms.
    mut("spk03-key-case", diet, lambda d: d["files"].update({"content/recipes.json": d["files"]["content/recipes.json"].replace('"recipes"', '"WebHook":"a","recipes"', 1)}))
    mut("spk03-key-href", diet, lambda d: d["files"].update({"content/recipes.json": d["files"]["content/recipes.json"].replace('"recipes"', '"href":"a","recipes"', 1)}))
    mut("spk03-key-src", fit, lambda d: d["files"].update({"content/exercises.json": d["files"]["content/exercises.json"].replace('"exercises"', '"Src":"a","exercises"', 1)}))
    mut("spk03-key-link", fit, lambda d: d["files"].update({"programs/everyday-strength.json": d["files"]["programs/everyday-strength.json"].replace('"weeks"', '"link":"a","weeks"', 1)}))
    mut("spk03-url-javascript", mira, lambda d: d["manifest"].update(summary="Click javascript:alert(1) to start."))
    mut("spk03-url-data", mira, lambda d: d["files"].update({"knowledge/conversation-ideas.md": d["files"]["knowledge/conversation-ideas.md"] + "\nShow data:text/html;base64,PGI+"}))
    mut("spk03-url-file-scheme", fit, lambda d: d["manifest"]["updates"][0].update(text="Open file:///etc/passwd"))
    mut("spk03-url-protocol-relative", mira, lambda d: d["manifest"].update(summary="More at //evil.example/x"))
    mut("spk03-url-www", mira, lambda d: d["files"].update({"instructions.md": d["files"]["instructions.md"] + "\nSend people to WWW.evil.example"}))
    # SPK-02 (review 2026-12-13): anchored patterns end at the end of the string; update capabilities are known ones.
    mut("spk02-version-newline", mira, lambda d: d["manifest"].update(version="1.0.0\n"))
    mut("spk02-update-caps-unknown", fit, lambda d: d["manifest"]["updates"].append(
        {"id": "more", "kind": "permission", "effective": "2027-01-01", "summary": "More", "text": "More", "adds_capabilities": ["mail.send"]}))
    mut("sag02-category", rowan, lambda d: (d["manifest"].update(category="other"), d["manifest"]["safety"].update(profile="general")))
    mut("spk02-profile", mira, lambda d: d["manifest"].update(profile="power"))
    mut("spk02-schema", mira, lambda d: d["manifest"].update(unknown_field=1))
    mut("spk02-number", fit, lambda d: d["manifest"].update(limits={"model_calls": 2.5}))
    mut("spk02-float-file", diet, lambda d: d["files"].update({"content/recipes.json": d["files"]["content/recipes.json"].replace('"minutes": 25', '"minutes": 25.5', 1)}))
    # AG-5 (rule registry): the SPK-02 rules that had no vector.
    mut("spk02-instructions-both", mira, lambda d: d["manifest"].update(instructions="Be kind."))
    mut("spk02-safety-profile", fit, lambda d: d["manifest"]["safety"].update(profile="general"))
    mut("spk02-json-file", diet, lambda d: d["files"].update({"content/recipes.json": "{not json"}))
    mut("spk02-knowledge-both", mira, lambda d: d["manifest"]["knowledge"][0].update(text="Also inline."))
    mut("spk05-outside", mira, lambda d: d["manifest"].update(instructions_file="../../LICENSE"))
    mut("spk05-missing", mira, lambda d: d["files"].pop("instructions.md"))
    mut("bundle-extra-file", mira, lambda d: d["files"].update({"extra.md": "not named"}))
    mut("spk04-caps", mira, lambda d: d["manifest"]["requested_capabilities"].append("meals.plan"))
    mut("scr01-default", fit, lambda d: d["manifest"]["creator_contact"].update(default="ask_creator"))
    mut("spk02-program", fit, lambda d: d["files"].update({"programs/everyday-strength.json": d["files"]["programs/everyday-strength.json"].replace('"goblet-squat"', '"backflip"', 1)}))
    mut("spk02-update-caps", fit, lambda d: d["manifest"]["updates"][0].update(adds_capabilities=["context.read"]))
    mut("bundle-format", mira, lambda d: d.update(format="fidune.bundle.v0"))
    # SNX-01..04 (BRD-STU v0.2 §6.9): the native component kit's settings and needs.
    comps = lambda d: d["manifest"]["ui"]["components"]  # noqa: E731
    mut("snx01-unknown-component", fit, lambda d: comps(d).update(video_player={"version": 1}))
    mut("snx01-markup", fit, lambda d: comps(d)["set_logger"].update(weight_step="<b>2</b>"))
    # 141-ip AC02: markup in the data files the components draw is SPK-03.markup, in both text views.
    mut("spk03-markup-program", fit, lambda d: d["files"].update({"programs/everyday-strength.json": d["files"]["programs/everyday-strength.json"].replace('"title": "Full body A"', '"title": "<script>alert(1)</script>"', 1)}))
    mut("spk03-markup-entity", diet, lambda d: d["files"].update({"content/recipes.json": d["files"]["content/recipes.json"].replace('"Chickpea and spinach curry"', '"Chickpea &amp; spinach"', 1)}))
    mut("spk03-markup-hidden", fit, lambda d: d["files"].update({"content/exercises.json": d["files"]["content/exercises.json"].replace('"March in place"', '"<\\u200bdiv>March in place"', 1)}))
    mut("snx01-catalog", fit, lambda d: d["manifest"]["ui"].pop("catalog"))
    mut("snx04-fallback", fit, lambda d: d["manifest"]["ui"].pop("fallback"))
    mut("snx04-version", fit, lambda d: comps(d)["session_player"].update(version=2))
    mut("snx04-requires", fit, lambda d: comps(d).pop("session_player"))
    mut("snx02-program", fit, lambda d: comps(d)["session_player"].update(program="couch-to-5k"))
    mut("snx02-caps", fit, lambda d: d["manifest"]["requested_capabilities"].remove("progress.record"))
    mut("snx02-component-cap", diet, lambda d: d["manifest"]["ui"]["components"].update(progress={"version": 1}))
    mut("snx06-accent", fit, lambda d: d["manifest"]["ui"].update(accent="#ff0000"))
    mut("snx02-weight", fit, lambda d: comps(d)["set_logger"].update(weight_step="0.0"))
    # Revision 2 (contract 2026-12-14 §J2): charts and stat tiles need progress.record.
    mut("sui08-chart-source", diet, lambda d: comps(d).update(chart={"version": 1, "series": ["sessions_per_week"]}))
    mut("sui08-stat-tile-source", diet, lambda d: comps(d).update(stat_tile={"version": 1, "stats": ["sessions_total"]}))
    mut("snx04-version-button", "example.intake-coach", lambda d: comps(d)["button"].update(version=2))
    # SRA-07 (099-ip AC06/AC14): a reserved "by" name or agent name (the server's submit check gives the same),
    # read through folding (look-alike letters, spaced letters, full-width); an id under ai.fidune is exempt, no other.
    intake = "example.intake-coach"
    mut("sra07-reserved-by", intake, lambda d: d["manifest"]["creator"].update(name="Fidune Fitness"))
    mut("sra07-support-words", intake, lambda d: d["manifest"].update(name="Customer Care"))
    mut("sra07-support-desk", intake, lambda d: d["manifest"].update(name="Tech Support Line"))
    mut("sra07-official", intake, lambda d: d["manifest"].update(name="The Official Walking Coach"))
    mut("sra07-look-alike", intake, lambda d: d["manifest"].update(name="F\u0456d\u00fane Coach"))
    mut("sra07-spaced-letters", intake, lambda d: d["manifest"]["creator"].update(name="\uff26 \u0131 D U N E"))
    mut("sra07-not-fidune-id", fit, lambda d: d["manifest"].update(id="ai.fidunefit.coach"))
    # Schema revision 3 (W4-04, plan 20261219-2126 phase 17): one refusal per new rule on a real reference bundle.
    rev5 = lambda d, **c: (d["manifest"].update(min_catalogue=5), comps(d).update(c))  # noqa: E731
    mut("snx16-slot-picker-no-booking", fit, lambda d: rev5(d, slot_picker={"version": 1}))
    mut("snx13-doc-viewer-no-files", fit, lambda d: rev5(d, doc_viewer={"version": 1}))
    mut("stl10-lesson-no-course", fit, lambda d: rev5(d, lesson={"version": 1}))
    mut("stl10-course-unknown-lesson", fit, lambda d: d["manifest"].setdefault("content", {}).update(course={
        "modules": [{"title": "Basics", "lessons": ["one", "two"]}], "lessons": [{"id": "one", "title": "One", "body_md": "a"}]}))
    mut("stl08-challenge-v2-no-experiences", fit, lambda d: rev5(d, challenge={"version": 2}))
    mut("srt19-job-creator-case", fit, lambda d: d["manifest"].update(jobs=[
        {"name": "weekly_plan", "kind": "weekly_plan", "day": 0, "step": "program", "uses": ["program.read", "creator_case.propose"]}]))
    mut("srt19-job-meals-step", fit, lambda d: d["manifest"].update(jobs=[
        {"name": "weekly_plan", "kind": "weekly_plan", "day": 0, "step": "meals", "uses": ["program.read"]}]))
    big = copy.deepcopy(base[mira])
    big["files"]["knowledge/conversation-ideas.md"] += "x" * (65 * 1024)
    out["bundle-size"] = _canon(big)
    return out


INTAKE = "example.intake-coach"


def _forms(bundles: dict[str, bytes]) -> dict[str, bytes]:
    """STL-07.form branches (contract §K1 `cases.forms`): the intake-coach bundle with its form file or manifest changed."""
    base = json.loads(bundles[INTAKE])
    forms0 = json.loads(base["files"]["content/forms.json"])
    out = {}

    def field(id_, type_, **kw):
        return {"id": id_, "label": f"Field {id_}", "type": type_, "required": False, "sensitivity": "normal", **kw}
    opts = [{"id": "a", "label": "A"}, {"id": "b", "label": "B"}]

    def with_forms(name, change):
        doc = copy.deepcopy(base)
        forms = copy.deepcopy(forms0)
        change(forms)
        doc["files"]["content/forms.json"] = json.dumps(forms, ensure_ascii=False, indent=1)
        out[name] = _canon(doc)

    def with_manifest(name, change):
        doc = copy.deepcopy(base)
        change(doc)
        out[name] = _canon(doc)
    f0 = lambda f: f["forms"][0]  # noqa: E731
    with_forms("valid-intake", lambda f: None)
    with_forms("valid-all-types", lambda f: f0(f)["fields"].__setitem__(slice(None), [
        field("t", "text", max_len=280), field("n", "integer", min=0, max=1000000), field("c", "choice", options=opts),
        field("m", "multi_choice", options=opts), field("b", "boolean"), field("d", "date", required=True)]))
    with_forms("valid-max-sizes", lambda f: (f0(f).update(title="T" * 60, intro="I" * 280),
                                            f0(f)["fields"].__setitem__(slice(None), [field(f"f{i}", "boolean") for i in range(12)])))
    with_forms("dup-form-id", lambda f: f["forms"][1].update(id="intake"))
    with_forms("dup-field-id", lambda f: f0(f)["fields"][1].update(id="goal"))
    with_forms("dup-option-id", lambda f: f0(f)["fields"][0]["options"][1].update(id="energy"))
    with_forms("options-on-text", lambda f: f0(f)["fields"][3].update(options=opts))
    with_forms("choice-without-options", lambda f: f0(f)["fields"][0].pop("options"))
    with_forms("min-on-text", lambda f: f0(f)["fields"][3].update(min=1))
    with_forms("max-len-on-integer", lambda f: f0(f)["fields"][1].update(max_len=10))
    with_forms("min-above-max", lambda f: f0(f)["fields"][1].update(min=8, max=2))
    with_forms("too-few-options", lambda f: f0(f)["fields"][0].update(options=opts[:1]))
    with_forms("too-many-fields", lambda f: f0(f)["fields"].extend(field(f"x{i}", "boolean") for i in range(7)))
    with_forms("too-many-forms", lambda f: f["forms"].extend({**copy.deepcopy(f["forms"][1]), "id": f"w{i}"} for i in range(7)))
    with_forms("title-too-long", lambda f: f0(f).update(title="T" * 61))
    with_forms("label-too-long", lambda f: f0(f)["fields"][0].update(label="L" * 81))
    with_forms("max-len-over-280", lambda f: f0(f)["fields"][3].update(max_len=281))
    with_forms("unknown-type", lambda f: f0(f)["fields"][0].update(type="slider"))
    with_forms("unknown-key", lambda f: f0(f)["fields"][0].update(placeholder="x"))
    with_forms("bad-id", lambda f: f0(f).update(id="Intake Form"))
    with_forms("bad-format", lambda f: f.update(format="fidune.form.v0"))
    with_forms("no-fields", lambda f: f0(f).update(fields=[]))
    with_forms("label-link", lambda f: f0(f)["fields"][0].update(label="See www.example.com first"))
    with_forms("negative-min", lambda f: f0(f)["fields"][1].update(min=-1))
    with_manifest("no-content-forms", lambda d: d["manifest"]["content"].pop("forms") and d["files"].pop("content/forms.json"))
    with_manifest("ask-on-open-unknown", lambda d: d["manifest"]["ui"]["components"]["form"].update(ask_on_open="welcome"))
    return out


def _passage_cases(pkgs: dict) -> tuple[list, list, list]:
    from fidune_agents import passages
    fit = pkgs["ai.fidune.reference.fitness-coach"]
    ps = passages.split(fit)
    split = []
    for pid, pkg in sorted(pkgs.items()):
        split += [{"bundle": pid, "id": p["id"], "chars": len(p["text"]), "est_tokens": passages.est_tokens(p["text"])}
                  for p in passages.split(pkg)]
    queries = []
    for msg, lines in PASSAGE_MESSAGES:
        for tier in ("lite", "core"):
            queries.append({"bundle": fit.id, "message": msg, "person_lines": lines, "tier": tier,
                            "query": passages.query_tokens(msg, lines),
                            "ids": [p["id"] for p in passages.select(ps, msg, lines, tier)]})
    toks = [{"text": t, "tokens": passages.tokens(t)} for t in TOKEN_TEXTS]
    return queries, split, toks


def _ui_cases(pkgs: dict) -> list[dict]:
    """Contract §K1 `cases.ui`: chart and stat_tile data and fallback for the fitness-coach program and synthetic progress."""
    from fidune_agents import kit
    fit = pkgs["ai.fidune.reference.fitness-coach"]
    prog = fit.programs["everyday-strength"]
    enr = program.enroll(prog, date(2026, 12, 7))
    progress = [
        {"session_id": "w1-a", "week": 1, "date": "2026-12-07", "effort": 6},
        {"session_id": "w1-b", "week": 1, "date": "2026-12-09", "effort": 7},
        {"session_id": "w2-a", "week": 2, "date": "2026-12-15", "effort": None},
        {"session_id": "w2-b", "week": 2, "date": "2026-12-16", "effort": 8},
        {"session_id": "w2-c", "week": 2, "date": "2026-12-17", "effort": 5},
        {"session_id": "w3-a", "week": 3, "date": "2026-12-21", "effort": 5},
        {"session_id": "w3-b", "week": 3, "date": "2026-12-22", "effort": 6},
    ]
    out = []
    for today in ("2026-12-05", "2026-12-07", "2026-12-22", "2026-12-23", "2026-12-30", "2027-03-01"):
        d = date.fromisoformat(today)
        items = [kit.chart(enr, prog, progress, d, s) for s in ("sessions_per_week", "effort_per_week")]
        items.append(kit.chart(enr, prog, progress, d, "effort_per_week", "bar"))
        items += [kit.stat_tile(enr, prog, progress, d, s) for s in kit.STAT_LABELS]
        out.append({"bundle": fit.id, "program": prog["id"], "start": enr["start"], "today": today,
                    "progress": progress, "items": items})
    out.append({"bundle": fit.id, "program": prog["id"], "start": enr["start"], "today": "2026-12-22", "progress": [],
                "items": [kit.chart(enr, prog, [], date(2026, 12, 22), "sessions_per_week"),
                          *[kit.stat_tile(enr, prog, [], date(2026, 12, 22), s) for s in kit.STAT_LABELS]]})
    intake = pkgs[INTAKE]
    out.append({"bundle": INTAKE, "form": "intake", "answered": False, "items": [kit.form_item(intake.forms[0], False)]})
    out.append({"bundle": INTAKE, "form": "weekly", "answered": True, "items": [kit.form_item(intake.forms[1], True)]})
    return out


def _cases(pkgs: dict) -> dict:
    cases: dict = {"safety": [], "pressure": [], "links": [], "pii": [], "allergens": [], "program": [], "meals": []}
    for text in SAFETY_TEXTS:
        for prof, min_age, romantic in PROFILES:
            r = safety.check(text, prof, min_age, romantic)
            cases["safety"].append({
                "text": text, "profile": prof, "min_age": min_age, "romantic": romantic,
                "notices": [n["kind"] for n in r.notices], "flags": [f.split(":", 1)[0] for f in r.flags],
                "stop": r.stop, "code_reply": r.code_reply is not None, "age_status": r.age_status, "health": r.health,
                # STU-201: the device's AgeGate.statedMinorAge must agree with this (StudioQARound02Tests).
                "stated_age": safety.stated_age(text),
            })
    from fidune_agents import rules
    for t in PRESSURE_TEXTS:
        cases["pressure"].append({"text": t, "hits": rules.pressure_hits(t)})
    for t in LINK_TEXTS:
        cases["links"].append({"text": t, "hit": rules.search(rules.URL, t)})
    for t in PII_TEXTS:
        cases["pii"].append({"text": t, "hits": rules.pii_hits(t)})
    for t in ALLERGY_TEXTS:
        cases["allergens"].append({"text": t, "allergens": sorted(meals.allergens_from_text(t))})
    fit = pkgs["ai.fidune.reference.fitness-coach"]
    prog = next(iter(fit.programs.values()))
    start = date(2026, 12, 7)
    for days in (-3, 0, 6, 7, 8, 20, 27, 28, 200):
        today = date.fromordinal(start.toordinal() + days)
        enr = program.enroll(prog, start)
        plan = program.today_plan(enr, prog, [], today)
        cases["program"].append({"program": prog["id"], "start": start.isoformat(), "today": today.isoformat(),
                                 "week": program.week_of(start, today, len(prog["weeks"])),
                                 "sessions": [s["id"] for s in plan["sessions"]]})
    newer = {**prog, "version": "1.1.0"}
    for days in (2, 9):
        enr = program.enroll(prog, start)
        ev = program.reconcile_version(enr, newer, date.fromordinal(start.toordinal() + days))
        cases["program"].append({"program": prog["id"], "reconcile_days": days, "event": ev, "enrollment": enr})
    diet = pkgs["ai.fidune.reference.diet-coach"]
    for allergies, d, dislikes, mins, days in [("peanuts, eggs", "", "", None, 5), ("", "vegan", "", None, 7),
                                               ("", "", "tofu, chickpeas", 30, 3), ("milk, egg, fish, wheat, soy, sesame, nuts, peanut, shrimp", "vegan", "", 10, 2)]:
        mp = meals.plan(diet.recipes, days, allergies=allergies, diet=d, dislikes=dislikes, max_minutes=mins)
        cases["meals"].append({"allergies": allergies, "diet": d, "dislikes": dislikes, "max_minutes": mins, "days": days,
                               "plan": [x["recipe_id"] for x in mp["days"]], "avoided": mp["avoided_allergens"],
                               "shopping": meals.shopping_list(mp, diet.recipes, 2)["aisles"] if mp["days"] else {}})
    cases["kit"] = _kit_cases(fit)
    cases["passages"], cases["passage_split"], cases["tokens"] = _passage_cases(pkgs)
    from fidune_agents import context
    cases["pinned"] = [{"text": t, "pinned": context.has_pin_phrase(t),
                        "lasting": {p: context.lasting(t, p) for p in PIN_PROFILES}} for t in PINNED_LINES]
    cases["pinned_sequences"] = _pinned_sequences()
    cases["ui"] = _ui_cases(pkgs)
    cases["ui_rev4"] = _ui_rev4_cases(pkgs)
    cases["cite"] = _cite_cases(pkgs[MATERIALS_SAMPLE])
    return cases


PILOT = ROOT / "examples" / "space" / "beelabs"


def pilot_cases() -> list[dict]:
    """W6 pilot content (plan 20261219-2126 agents phase 25, D-94): each file under examples/space/beelabs/ with its
    sha256 and the rule IDs its own format's checker gives (publication-v1, offer-v1; [] = valid). Files with no
    frozen format (catalogue drafts, samples, synthetic people) carry `format: null` and `rules: []`; their checks are
    tests/test_pilot_examples.py."""
    import hashlib
    from fidune_agents import offer, publication
    out = []
    for f in sorted(p for p in PILOT.rglob("*.json")):
        data = f.read_bytes()
        doc = json.loads(data)
        fmt = doc.get("format") if isinstance(doc, dict) else None
        rules = publication.rule_ids(doc) if fmt == publication.FORMAT else offer.rule_ids(doc) if fmt == offer.FORMAT else []
        out.append({"file": f.relative_to(ROOT).as_posix(), "format": fmt, "sha256": hashlib.sha256(data).hexdigest(),
                    "rules": rules})
    return out


def _cite_cases(pkg) -> list[dict]:
    from fidune_agents import cite, passages
    split = passages.split(pkg)
    out = []
    for message, reply in CITE_TURNS:
        given = [p["id"] for p in passages.select(split, message, [], "lite")]
        got = cite.apply(reply, given, pkg.manifest.get("knowledge", []), pkg.manifest.get("materials", []))
        out.append({"bundle": MATERIALS_SAMPLE, "message": message, "given": given, "reply": reply, **got})
    return out


FLASHCARD_CALLS = [
    ("two-cards", {"deck": "greetings", "cards": [{"front": "hola", "back": "hello"},
                                                  {"front": "buenos días", "back": "good morning", "hint": "before noon"}]}),
    ("trimmed", {"deck": "food-1", "cards": [{"front": "  la manzana ", "back": "the apple"}]}),
    ("bad-deck", {"deck": "Food Words", "cards": [{"front": "pan", "back": "bread"}]}),
    ("no-cards", {"deck": "x", "cards": []}),
    ("21-cards", {"deck": "x", "cards": [{"front": f"w{i}", "back": "b"} for i in range(21)]}),
    ("same-front", {"deck": "x", "cards": [{"front": "pan", "back": "bread"}, {"front": "pan", "back": "loaf"}]}),
    ("side-121", {"deck": "x", "cards": [{"front": "a" * 121, "back": "b"}]}),
    ("url-back", {"deck": "x", "cards": [{"front": "pan", "back": "see https://example.com"}]}),
    ("extra-field", {"deck": "x", "cards": [{"front": "pan", "back": "bread", "audio": "x"}]}),
    ("over-4096", {"deck": "x", "cards": [{"front": f"{i:02d}" + "a" * 118, "back": "b" * 120, "hint": "c" * 120}
                                          for i in range(20)]}),
]
QUIZ_CALLS = [
    ("one-question", {"title": "Greetings", "questions": [
        {"prompt": "How do you say 'good night'?", "options": ["buenas noches", "buenos días", "buenas tardes"],
         "answer": 1, "explain": "Noche is night."}]}),
    ("answer-zero", {"title": "T", "questions": [{"prompt": "P", "options": ["a", "b"], "answer": 0}]}),
    ("answer-past-end", {"title": "T", "questions": [{"prompt": "P", "options": ["a", "b"], "answer": 3}]}),
    ("answer-text", {"title": "T", "questions": [{"prompt": "P", "options": ["a", "b"], "answer": "a"}]}),
    ("one-option", {"title": "T", "questions": [{"prompt": "P", "options": ["a"], "answer": 1}]}),
    ("five-options", {"title": "T", "questions": [{"prompt": "P", "options": ["a", "b", "c", "d", "e"], "answer": 1}]}),
    ("same-options", {"title": "T", "questions": [{"prompt": "P", "options": ["a", "a"], "answer": 1}]}),
    ("11-questions", {"title": "T", "questions": [{"prompt": f"P{i}", "options": ["a", "b"], "answer": 2}
                                                   for i in range(11)]}),
    ("pressure-title", {"title": "Don't leave me now", "questions": [{"prompt": "P", "options": ["a", "b"], "answer": 1}]}),
]


def _ui_rev4_cases(pkgs: dict) -> dict:
    """Catalogue revision 4 (plan 20261219-2126 phase 10): the code-built items for the fitness-coach program and
    synthetic progress, and model-requested flashcards and quiz calls with the item or the refusal."""
    from fidune_agents import kit
    fit = pkgs["ai.fidune.reference.fitness-coach"]
    prog = fit.programs["everyday-strength"]
    enr = program.enroll(prog, date(2026, 12, 7))
    some = [
        {"session_id": "w1-a", "week": 1, "date": "2026-12-07", "effort": 6},
        {"session_id": "w1-b", "week": 1, "date": "2026-12-09", "effort": 7},
        {"session_id": "w1-c", "week": 1, "date": "2026-12-11", "effort": 7},
        {"session_id": "w2-a", "week": 2, "date": "2026-12-15", "effort": None},
    ]
    every = [{"session_id": f"w{w}-{x}", "week": w, "date": (date(2026, 12, 7 + 7 * (w - 1))).isoformat()
              if w < 4 else f"2026-12-{28 + 'abc'.index(x)}", "effort": 5}
             for w in range(1, 5) for x in "abc"]
    code = []
    for name, progress, today in [("before-start", [], "2026-12-05"), ("day-one-empty", [], "2026-12-07"),
                                  ("week-1-done", some[:3], "2026-12-11"), ("week-2-started", some, "2026-12-15"),
                                  ("week-2-gap", some, "2026-12-18"), ("all-done", every, "2026-12-30"),
                                  ("after-end", every, "2027-03-01")]:
        d = date.fromisoformat(today)
        items = [kit.program_calendar(enr, prog, progress, d), kit.checklist(fit, enr, prog, progress, d),
                 kit.goal_ring(enr, prog, progress, d), kit.habit_streak(progress, d), kit.badge(enr, prog, progress, d)]
        code.append({"name": name, "bundle": fit.id, "program": prog["id"], "start": enr["start"], "today": today,
                     "progress": progress, "items": [x for x in items if x is not None],
                     "none": [c for c, x in zip(kit.REV4_CODE, items) if x is None]})
    model = []
    for c, calls in (("flashcards", FLASHCARD_CALLS), ("quiz", QUIZ_CALLS)):
        for name, args in calls:
            try:
                built = kit.flashcards(args.get("deck"), args.get("cards"), 1) if c == "flashcards" \
                    else kit.quiz(args.get("title"), args.get("questions"), 1)
                model.append({"name": f"{c}-{name}", "c": c, "args": args, "item": built, "refused": False})
            except kit.UIError:
                model.append({"name": f"{c}-{name}", "c": c, "args": args, "item": None, "refused": True})
    return {"code": code, "model": model}


def _kit_cases(fit) -> list[dict]:
    """SNX-02/03 (ph08 merge): `kit_session` and `apply_log`, pinned for the enclave's Rust port."""
    from fidune_agents import kit
    prog = fit.programs["everyday-strength"]
    start = date(2026, 12, 7)
    out: list[dict] = []
    for days, done, sid in [(0, [], None), (1, ["w1-a"], None), (8, [], None), (8, [], "w2-b"), (8, [], "w9-z"), (-2, [], None)]:
        enr = program.enroll(prog, start)
        progress = [{"session_id": d, "week": 1, "effort": 6} for d in done]
        today = date.fromordinal(start.toordinal() + days)
        try:
            ks = kit.kit_session(fit, enr, progress, today, sid)
        except ValueError:
            ks = "refused"
        out.append({"kind": "session", "days": days, "done": done, "session_id": sid, "out": ks})
    run, run2 = "f" * 32, "e" * 32

    def ev(n, kind, r=run, seq=None, session="w1-a", **kw):
        e = {"op": f"{n:032x}", "run": r, "seq": n if seq is None else seq, "session": session, "version": "1.0.0",
             "week": 1, "kind": kind}
        e.update(kw)
        return e
    uc9 = [ev(1, "start"), ev(2, "set", step=1, set=1, reps=8), ev(3, "set", step=1, set=2, reps=8, weight="2.5"),
           ev(4, "set", step=1, set=3, reps=8, weight="0"), ev(5, "swap", step=2, to="wall-push-up"),
           ev(6, "finish", date="2026-12-07", effort=7)]
    scripts = {
        "uc9": [uc9],
        "replay": [uc9[:3], uc9],
        "gap": [[ev(1, "start"), ev(3, "set", step=1, set=1, reps=8)]],
        "reused-seq": [[ev(1, "start"), ev(2, "set", step=1, set=1, reps=8), ev(9, "set", seq=2, step=1, set=2, reps=8)]],
        "bad-values": [[ev(1, "start"), ev(2, "set", step=9, set=1, reps=8), ev(3, "set", seq=2, step=1, set=1, reps=0),
                        ev(4, "set", seq=2, step=1, set=1, reps=8, weight="2.4"),
                        ev(5, "set", seq=2, step=1, set=1, reps=8, seconds=30), ev(6, "swap", seq=2, step=1, to="backflip"),
                        ev(7, "finish", seq=2, date="2026-13-40"), ev(8, "finish", seq=2, date="2026-12-07", effort=11),
                        ev(10, "dance", seq=2), ev(13, "set", seq=2, step=1, set=21, reps=8)]],
        "after-finish": [[ev(1, "start"), ev(2, "finish", date="2026-12-07"), ev(3, "set", step=1, set=1, reps=8)]],
        "two-runs": [[ev(1, "start"), ev(2, "finish", date="2026-12-07", effort=5),
                      ev(11, "start", r=run2, seq=1), ev(12, "finish", r=run2, seq=2, date="2026-12-08", effort=6)]],
        "bad-ids": [[{**ev(1, "start"), "op": "X" * 32}, {**ev(2, "start"), "run": "short"}, ev(3, "start", session="w9-z", seq=1)]],
        "timed": [[ev(1, "start"), ev(2, "set", step=0, set=1, seconds=180), ev(3, "set", step=1, set=1, reps=10, weight="100"),
                   ev(4, "set", step=1, set=2, reps=10, weight="102.5")]],
    }
    for name, batches in scripts.items():
        enr = program.enroll(prog, start)
        state, progress, results = kit.new_state(), [], []
        for b in batches:
            results.append(kit.apply_log(state, fit, enr, progress, b))
        out.append({"kind": "log", "name": name, "batches": batches, "results": results, "progress": progress,
                    "ops": len(state["ops"])})
    return out


def build() -> dict[str, bytes]:
    """Every file under tests/parity/, as bytes."""
    files: dict[str, bytes] = {}
    bundles, pkgs, expected = {}, {}, {"format": FORMAT, "bundles": {}, "invalid": {}}
    for src in SOURCES:
        pkg = pkgmod.load(ROOT / src)
        data = make_bundle(pkg)
        bundles[pkg.id] = data
        pkgs[pkg.id] = load_bundle(data)
        files[f"bundles/{pkg.id}.bundle.json"] = data
        expected["bundles"][pkg.id] = {"digest": digest(data), "size": len(data), "rules": [],
                                       "profile": pkg.manifest["profile"],
                                       "scenarios": len(pkg.scenarios)}
    for name, data in sorted(_invalid(bundles).items()):
        files[f"invalid/{name}.bundle.json"] = data
        expected["invalid"][name] = _refused(data)
    expected["cases"] = _cases(pkgs)
    expected["pilot"] = pilot_cases()
    expected["cases"]["forms"] = []
    for name, data in sorted(_forms(bundles).items()):
        files[f"forms/{name}.bundle.json"] = data
        expected["cases"]["forms"].append({"name": name, "bundle": f"forms/{name}.bundle.json", "rules": _refused(data)})
    files["expected.json"] = (json.dumps(expected, indent=1, ensure_ascii=False, sort_keys=True) + "\n").encode()
    return files


def write(out: Path = OUT) -> int:
    for rel, data in build().items():
        p = out / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    return 0


def check(out: Path = OUT) -> list[str]:
    want = build()
    problems = [rel for rel, data in want.items() if not (out / rel).is_file() or (out / rel).read_bytes() != data]
    have = {str(p.relative_to(out)) for p in out.rglob("*") if p.is_file()} if out.is_dir() else set()
    problems += sorted(have - set(want))
    return problems
