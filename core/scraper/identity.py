"""
Identity signals: what actually proves a profile belongs to the same person.

Nothing here guesses. A row is written only when the platform proved the profile
exists, and its confidence is the sum of the weights of the signals that were
observed - see SIGNAL_WEIGHTS in core.constants for the numbers and the README for
what each one means.
"""

from collections.abc import Iterable
import re
from typing import TypedDict
from urllib.parse import parse_qsl, urlencode, urlsplit

from core.constants import SIGNAL_WEIGHTS, Signal
from core.scraper.platforms import (
    BOT_CHALLENGE_MARKERS,
    GENERIC_NOT_FOUND_MARKERS,
    PlatformSpec,
)

IDENTITY_QUERY_KEYS = frozenset({"id", "gamertag", "user", "username", "u"})

TITLE_SEPARATOR_PATTERN = re.compile(r"\s*(?:\u00b7|\||::| - | \u2013 )\s*")
PAREN_NAME_PATTERN = re.compile(r"\(([^()]{2,80})\)")


class KnownProfiles(TypedDict):
    """What the target's confirmed rows already prove about the person."""

    handles: set[str]
    names: set[str]
    urls: set[str]


class CandidateFacts(TypedDict):
    """What one probe observed about a candidate."""

    username: str
    display_name: str
    bio_urls: Iterable[str]
    from_bio: bool


def normalize_display_name(raw_name: str, username: str = "") -> str:
    """Strip platform suffixes and handle wrappers so names match across sites."""
    cleaned = raw_name.strip()
    if not cleaned:
        return ""

    primary = TITLE_SEPARATOR_PATTERN.split(cleaned)[0].strip()
    handle_lower = username.lower().strip("@")
    if handle_lower:
        paren_match = PAREN_NAME_PATTERN.search(primary)
        if paren_match:
            inner = paren_match.group(1).strip()
            outer = PAREN_NAME_PATTERN.sub("", primary).strip()
            if inner.lower().strip("@") == handle_lower and outer:
                primary = outer
            elif outer.lower().strip("@") == handle_lower and inner:
                primary = inner

    normalized = " ".join(primary.lower().split())
    if handle_lower and normalized.strip("@") == handle_lower:
        return ""
    return normalized


def canonical_url(url: str) -> str:
    """Host, path, and identity query parameters, lowercased for comparisons."""
    parts = urlsplit(url)
    base = f"{parts.netloc.lower()}{parts.path.rstrip('/').lower()}"
    if not parts.query:
        return base
    kept = sorted(
        (key.lower(), value.lower())
        for key, value in parse_qsl(parts.query, keep_blank_values=False)
        if key.lower() in IDENTITY_QUERY_KEYS
    )
    if not kept:
        return base
    return f"{base}?{urlencode(kept)}"


def profile_exists(
    requested_url: str,
    final_url: str,
    content: str,
    platform: PlatformSpec,
) -> bool:
    """Whether the platform proved a profile exists at the requested URL."""
    if canonical_url(requested_url) != canonical_url(final_url):
        return False

    lowered = content.lower()
    if any(marker in lowered for marker in BOT_CHALLENGE_MARKERS):
        return False

    markers = platform.get("not_found_markers") or GENERIC_NOT_FOUND_MARKERS
    return not any(marker in lowered for marker in markers)


def signals_for(facts: CandidateFacts, known: KnownProfiles) -> list[str]:
    """List the signals that fired for a confirmed candidate, in a stable order."""
    fired = [Signal.EXISTENCE_PROVEN]

    if facts["username"].lower() in known["handles"]:
        fired.append(Signal.HANDLE_MATCHES_SEED)

    display_name = normalize_display_name(facts["display_name"], facts["username"])
    raw_lower = facts["display_name"].lower().strip()
    if (display_name and display_name in known["names"]) or (
        raw_lower and raw_lower in known["names"]
    ):
        fired.append(Signal.DISPLAY_NAME_MATCHES_KNOWN)

    linked = {canonical_url(url) for url in facts["bio_urls"]}
    if known["urls"] & linked:
        fired.append(Signal.BIO_LINKS_TO_CONFIRMED)

    if facts["from_bio"]:
        fired.append(Signal.PROBED_FROM_CONFIRMED_BIO)

    return fired


def confidence_for(signals: Iterable[str]) -> float:
    """Sum the documented weights of the signals that fired."""
    total = sum(SIGNAL_WEIGHTS.get(signal, 0.0) for signal in signals)
    return round(total, 2)
