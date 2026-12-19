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
  lint.placement (error)  listing text (name, summary, a link title, a Space or experience title) offers paid
                          placement, sponsorship or a ranking boost: ranking never depends on money or time spent
                          (SLS-08, BD-04).
  lint.ranking (error)    a ranked experience's text promises rewards in kind (gift cards, vouchers, coupons) or ranks
                          by time spent (SPC-12; the validator's SPC-12.ranked already refuses cash, prizes, payouts).
"""

from __future__ import annotations

import re
from urllib.parse import parse_qsl, urlsplit

TRACKING_KEYS = re.compile(r"^(utm_[a-z0-9_]*|ref|ref_?src|referrer|aff[a-z0-9_]*|affiliate[a-z0-9_]*|tag|ascsubtag|"
                           r"gclid|fbclid|msclkid|dclid|yclid|ttclid|twclid|irclickid|clickid|click_id|subid|sub_id|"
                           r"partner|partner_id|campaign|cmpid|mc_cid|mc_eid|_hsenc|_hsmi|igshid|si)$", re.IGNORECASE)
SHORTENERS = {"bit.ly", "amzn.to", "amzn.eu", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "buff.ly", "rebrand.ly",
              "cutt.ly", "is.gd", "s.id", "shorturl.at", "lnkd.in", "rb.gy", "shope.ee", "s.shopee.vn", "tiki.vn/l"}
SHOP_HOSTS = re.compile(r"(^|\.)(amazon\.[a-z.]+|ebay\.[a-z.]+|etsy\.com|aliexpress\.[a-z.]+|alibaba\.com|"
                        r"shopee\.[a-z.]+|lazada\.[a-z.]+|tiki\.vn|walmart\.com|target\.com|temu\.com|shein\.com|"
                        r"bestbuy\.com|myshopify\.com|gumroad\.com|payhip\.com)$", re.IGNORECASE)
PLACEMENT = re.compile(r"(?i)\b(sponsored|paid placement|promoted listing|boost (your|my|the) (rank|ranking|listing)|"
                       r"pay to (rank|be featured|appear)|featured for a fee|advertis(e|ement|ing) here)\b")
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


def _listing_texts(m: dict) -> list[tuple[str, str]]:
    out = []
    for key in ("name", "summary", "title"):
        if isinstance(m.get(key), str):
            out.append((key, m[key]))
    for i, link in enumerate(m.get("links", []) or []):
        if isinstance(link, dict) and isinstance(link.get("title"), str):
            out.append((f"links[{i}].title", link["title"]))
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


def lint_manifest(m: dict) -> dict:
    errors: list[str] = []
    notices: list[str] = []
    for where, url in _urls(m):
        try:
            parts = urlsplit(url)
        except ValueError:
            continue  # the validator already refuses a malformed URL
        host = (parts.hostname or "").lower()
        keys = sorted({k for k, _ in parse_qsl(parts.query, keep_blank_values=True) if TRACKING_KEYS.match(k)})
        if keys:
            errors.append(f"[lint.affiliate] {where}: tracking or affiliate parameters {keys} are not allowed; "
                          "link to the page itself")
        if host in SHORTENERS or f"{host}{parts.path}".startswith(tuple(s for s in SHORTENERS if "/" in s)):
            errors.append(f"[lint.affiliate] {where}: a link shortener hides where the link goes; use the full URL")
        if SHOP_HOSTS.search(host):
            notices.append(f"[lint.shop] {where}: a link to a shop ({host}); the reviewer checks it is not paid placement")
    for where, text in _listing_texts(m):
        if PLACEMENT.search(text):
            errors.append(f"[lint.placement] {where}: listings never offer paid placement or ranking boosts")
    if m.get("ranked") or m.get("scoring"):
        for where, text in _all_texts({k: v for k, v in m.items() if k not in ("links", "creator")}):
            if RANKING.search(text):
                errors.append(f"[lint.ranking] {where}: rankings are for fun; no cash, prizes or ranking by time spent")
    return {"errors": errors, "notices": notices}


def lint(pkg) -> dict:
    """Lint a loaded agent package or experience (anything with a `manifest`)."""
    return lint_manifest(pkg.manifest)
