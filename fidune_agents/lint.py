"""Lints that keep money out of listings, rankings and links (plan 20261219-2126 phase 06; BRD-STU SLS-08, BRD-PLN
FPD-8 and PNL-13, BRD-STU SPC-12).

    lint(pkg) -> {"errors": [...], "notices": [...]}      each line starts with its rule ID in brackets

These run in `validate --strict` and in the staff `submit` pre-check only. They are deliberately NOT part of
`package.load` / `load_bundle` / `PackageError`: those rule IDs are shared with the cloud enclave's Rust port
(`parity`), and a lint is a review aid that can change without a new EIF.

  lint.affiliate (error)  a URL (`creator.url`, an experience's or Space's `links[].url`) carries a tracking or
                          affiliate query key (utm_*, ref, aff*, tag, click ids, ...) or uses a link shortener that
                          hides where it goes. Fidune earns nothing from links and links carry no person context
                          (FPD-8, PNL-13 until STQ-26 is answered; SPY-11 spirit).
  lint.shop (notice)      a link to a shop: allowed, flagged for the reviewer (a creator's own recommendation must not
                          become paid placement).
  lint.placement (error)  any package text (manifest, instructions, knowledge, content; never tests/) offers paid
                          placement, sponsorship, affiliate links, promo codes ("use my code"), "#ad" or a ranking boost:
                          ranking never depends on money or time spent (SLS-08, BD-04). Sponsorship for a charity
                          ("a sponsored walk for charity") is a notice for the reviewer.
                          URLs inside the text get the lint.affiliate checks too; shorteners match by host suffix,
                          and markers in the path or fragment ("/ref=", "#aff=") count. YouTube and Spotify share
                          ids (`si`, ...) are notices.
  SPK-12.unused (notice)  a declared material (schema revision 4) that no knowledge entry cites (phase 19).
  STD-43.no_members_only (error)  an agent package's `content.*` holds an item marked members-only: a key
                          `members_only` (any value but false), or `access` / `visibility` set to members, members_only
                          or members-only. Members-only items live in the Space table behind an entitlement, so nothing
                          secret sits in a basic package (lead D-91, #672 item 11; phase 23). Experiences are Space
                          records and are not checked.
  lint.ranking (error)    a ranked experience's text promises rewards in kind (gift cards, vouchers, coupons) or ranks
                          by time spent (SPC-12; the validator's SPC-12.ranked already refuses cash, prizes, payouts).
"""

from __future__ import annotations

import re
from urllib.parse import parse_qsl, urlsplit

TRACKING_KEYS = re.compile(r"^(utm_[a-z0-9_]*|ref|ref_?src|referrer|aff[a-z0-9_]*|affiliate[a-z0-9_]*|tag|ascsubtag|"
                           r"gclid|fbclid|msclkid|dclid|yclid|ttclid|twclid|irclickid|clickid|click_id|subid|sub_id|"
                           r"partner|partner_id|campaign|cmpid|mc_cid|mc_eid|_hsenc|_hsmi|igshid|si)$", re.IGNORECASE)
# Share ids that YouTube and Spotify add to every copied link (`si`, and Spotify's `tag`-like ones): a notice, not an
# error, since the creator usually just pasted a share link.
SHARE_HOSTS = ("youtube.com", "youtu.be", "spotify.com", "music.youtube.com")
SHARE_KEYS = {"si", "tag", "feature", "pp"}
# Tracking markers outside the query: Amazon-style path segments ("/ref=sr_1_1") and fragments ("#aff=7").
PATH_MARKER = re.compile(r"(?i)(?:^|[/;&?#])(ref|tag|aff[a-z0-9_]*|affiliate[a-z0-9_]*|utm_[a-z0-9_]*|clickid|subid)=")
SHORTENERS = {"bit.ly", "amzn.to", "amzn.eu", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "buff.ly", "rebrand.ly",
              "cutt.ly", "is.gd", "s.id", "shorturl.at", "lnkd.in", "rb.gy", "shope.ee", "s.shopee.vn", "bitly.com",
              "tiny.cc", "t.ly", "linktr.ee/s", "tiki.vn/l"}
SHOP_HOSTS = re.compile(r"(^|\.)(amazon\.[a-z.]+|ebay\.[a-z.]+|etsy\.com|aliexpress\.[a-z.]+|alibaba\.com|"
                        r"shopee\.[a-z.]+|lazada\.[a-z.]+|tiki\.vn|walmart\.com|target\.com|temu\.com|shein\.com|"
                        r"bestbuy\.com|myshopify\.com|gumroad\.com|payhip\.com)$", re.IGNORECASE)
URL_IN_TEXT = re.compile(r"https?://[^\s)\]>\"'`]+")
PLACEMENT = re.compile(r"(?i)(\b(paid placement|promoted listing|boost (your|my|the) (rank|ranking|listing)|"
                       r"pay (to|for) (rank|be featured|appear|the top spot|a top spot|top spot)|featured for a fee|"
                       r"advertis(e|ement|ing) here|our sponsors?|sponsored by|affiliate links?|"
                       r"(use|with) (my|our|the) (promo |discount )?code|promo code)\b|(?<![\w&])#(ad|ads|sponsored)\b)")
SPONSORED = re.compile(r"(?i)\bsponsor(ed|ship)?\b")
CHARITY = re.compile(r"(?i)\b(charit\w*|fundrais\w*|donat\w*)\b")
# Cash, prizes and payouts are already refused by the validator (experience.MONEY, SPC-12.ranked); these add the
# rest: rewards in kind and ranking by time spent.
RANKING = re.compile(r"(?i)\b(gift cards?|vouchers?|coupons?|discount codes?|rewards? worth|"
                     r"most (time|minutes|hours) (spent|played|in the app)|time spent)\b")


def _urls(m: dict) -> list[tuple[str, str]]:
    out = []
    creator = m.get("creator")
    if isinstance(creator, dict) and isinstance(creator.get("url"), str):
        out.append(("creator.url", creator["url"]))
    for i, link in enumerate(m.get("links", []) or []):
        if isinstance(link, dict) and isinstance(link.get("url"), str):
            out.append((f"links[{i}].url", link["url"]))
    return out


def _all_texts(value, path: str = ""):
    if isinstance(value, dict):
        for k in sorted(value):
            yield from _all_texts(value[k], f"{path}.{k}" if path else k)
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from _all_texts(v, f"{path}[{i}]")
    elif isinstance(value, str):
        yield path, value


def _host_is(host: str, name: str) -> bool:
    return host == name or host.endswith("." + name)


def lint_url(where: str, url: str, errors: list[str], notices: list[str]) -> None:
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
    except ValueError:
        return  # the validator already refuses a malformed URL
    host = host[4:] if host.startswith("www.") else host
    share = any(_host_is(host, h) for h in SHARE_HOSTS)
    keys = {k for k, _ in parse_qsl(parts.query, keep_blank_values=True) if TRACKING_KEYS.match(k)}
    keys |= {k for k, _ in parse_qsl(parts.fragment, keep_blank_values=True) if TRACKING_KEYS.match(k)}
    soft = sorted(k for k in keys if share and k.lower() in SHARE_KEYS)
    hard = sorted(k for k in keys if k not in soft)
    if hard:
        errors.append(f"[lint.affiliate] {where}: tracking or affiliate parameters {hard} are not allowed; "
                      "link to the page itself")
    if soft:
        notices.append(f"[lint.affiliate] {where}: share parameters {soft} on a {host} link; drop them if you can")
    if PATH_MARKER.search(parts.path) and not hard:
        errors.append(f"[lint.affiliate] {where}: a tracking or affiliate marker in the link's path; link to the page itself")
    if any(_host_is(host, s) for s in SHORTENERS if "/" not in s) or any(
            _host_is(host, s.split("/", 1)[0]) and parts.path.startswith("/" + s.split("/", 1)[1])
            for s in SHORTENERS if "/" in s):
        errors.append(f"[lint.affiliate] {where}: a link shortener hides where the link goes; use the full URL")
    if SHOP_HOSTS.search(host):
        notices.append(f"[lint.shop] {where}: a link to a shop ({host}); the reviewer checks it is not paid placement")


def lint_text(where: str, text: str, errors: list[str], notices: list[str]) -> None:
    """Placement wording anywhere in the package text (SLS-08)."""
    if PLACEMENT.search(text):
        errors.append(f"[lint.placement] {where}: no sponsorship, affiliate links, promo codes or paid placement")
    elif SPONSORED.search(text):
        if CHARITY.search(text):
            notices.append(f"[lint.placement] {where}: mentions sponsorship for a charity; the reviewer checks it")
        else:
            errors.append(f"[lint.placement] {where}: no sponsorship or paid placement")


def lint_manifest(m: dict, files: dict | None = None) -> dict:
    """`files`: the package's other text files (rel path -> text); tests/ (scenarios) are never scanned."""
    errors: list[str] = []
    notices: list[str] = []
    for where, url in _urls(m):
        lint_url(where, url, errors, notices)
    seen = {u for _, u in _urls(m)}
    texts = [(where, text) for where, text in _all_texts(m) if not where.endswith(".url")]
    for rel in sorted(files or {}):
        if rel.startswith("tests/") or rel == "agent.json":
            continue
        texts.append((rel, files[rel]))
    for where, text in texts:
        lint_text(where, text, errors, notices)
        for url in URL_IN_TEXT.findall(text):
            if url not in seen:
                seen.add(url)
                lint_url(f"{where} ({url})", url.rstrip(".,;:"), errors, notices)
    if m.get("materials"):
        # SPK-12.unused (schema revision 4, phase 19): a declared material no knowledge entry cites; a review aid, not
        # a package rule (the crate does not implement it).
        from .package import unused_materials
        for mid in unused_materials(m):
            notices.append(f"[SPK-12.unused] materials '{mid}': no knowledge entry cites it; remove it or add entries")
    if m.get("format") == "fidune.agent.v1":
        for where in members_only(m.get("content")):
            errors.append(f"[STD-43.no_members_only] {where}: members-only items live in the Space table behind an "
                          "entitlement, never in a package")
    if m.get("ranked") or m.get("scoring"):
        for where, text in _all_texts({k: v for k, v in m.items() if k not in ("links", "creator")}):
            if RANKING.search(text):
                errors.append(f"[lint.ranking] {where}: rankings are for fun; no cash, prizes or ranking by time spent")
    return {"errors": errors, "notices": notices}


MEMBERS_VALUES = ("members", "members_only", "members-only")


def members_only(value, path: str = "content") -> list[str]:
    """STD-43.no_members_only: the paths under `content` of every object marked members-only, in document order."""
    out: list[str] = []
    if isinstance(value, dict):
        marked = ("members_only" in value and value["members_only"] is not False) or any(
            isinstance(value.get(k), str) and value[k].strip().lower() in MEMBERS_VALUES for k in ("access", "visibility"))
        if marked:
            out.append(path)
        for k, v in value.items():
            out += members_only(v, f"{path}.{k}")
    elif isinstance(value, list):
        for i, v in enumerate(value):
            out += members_only(v, f"{path}[{i}]")
    return out


def lint(pkg) -> dict:
    """Lint a loaded agent package or experience (anything with a `manifest`): every text file but tests/."""
    return lint_manifest(pkg.manifest, getattr(pkg, "files", None) or {})
