"""
Platform definitions for identity resolution.

Each entry maps a platform name to its URL template, category, optional CSS selector
for bio text, and platform-specific not-found markers when available. Platforms without
custom markers fall back to GENERIC_NOT_FOUND_MARKERS together with status and URL
checks in the resolver.
"""

from collections.abc import Iterable
import re
from typing import NotRequired, TypedDict
from urllib.parse import urlsplit

GENERIC_NOT_FOUND_MARKERS = (
    "page not found",
    "page no longer exists",
    "user not found",
    "profile not found",
    "account not found",
    "doesn't exist",
    "does not exist",
    "no longer available",
    "couldn't find that user",
)

BOT_CHALLENGE_MARKERS = (
    "performing security verification",
    "just a moment...",
    "checking your browser",
    "verify you are human",
    "access denied, old chrome version",
    "a required part of this site couldn't load",
    "a required part of this site couldn\u2019t load",
    "enable javascript and cookies to continue",
)


class PlatformSpec(TypedDict):
    """URL template, category, bio/link selectors, and optional not-found markers."""

    name: str
    url: str
    bio_selector: str | None
    link_selectors: NotRequired[tuple[str, ...]]
    category: NotRequired[str]
    not_found_markers: NotRequired[tuple[str, ...]]


PLATFORMS: list[PlatformSpec] = [
    {
        "name": "github",
        "category": "developer",
        "url": "https://github.com/{username}",
        "bio_selector": ".p-note .js-user-profile-bio",
        "link_selectors": (
            ".p-note .js-user-profile-bio",
            ".vcard-details",
            ".markdown-body",
        ),
        "not_found_markers": ("this is not the web page you are looking for",),
    },
    {
        "name": "gitlab",
        "category": "developer",
        "url": "https://gitlab.com/{username}",
        "bio_selector": ".profile-user-bio",
        "link_selectors": (".profile-user-bio", ".user-info"),
        "not_found_markers": ("page not found", "the page could not be found"),
    },
    {
        "name": "bitbucket",
        "category": "developer",
        "url": "https://bitbucket.org/{username}",
        "bio_selector": None,
        "not_found_markers": ("resource not found", "page not found"),
    },
    {
        "name": "codeberg",
        "category": "developer",
        "url": "https://codeberg.org/{username}",
        "bio_selector": ".user-bio",
        "link_selectors": (".user-bio", ".user-profile"),
        "not_found_markers": ("page not found",),
    },
    {
        "name": "dev.to",
        "category": "developer",
        "url": "https://dev.to/{username}",
        "bio_selector": ".profile-header__bio",
        "link_selectors": (".profile-header__bio", ".profile-header__meta"),
        "not_found_markers": (
            "this page does not exist",
            "page not found",
            "404 bio not found",
        ),
    },
    {
        "name": "hashnode",
        "category": "developer",
        "url": "https://hashnode.com/@{username}",
        "bio_selector": None,
        "not_found_markers": ("we couldn't find the page you were looking for",),
    },
    {
        "name": "hackernews",
        "category": "developer",
        "url": "https://news.ycombinator.com/user?id={username}",
        "bio_selector": None,
        "not_found_markers": ("no such user.",),
    },
    {
        "name": "replit",
        "category": "developer",
        "url": "https://replit.com/@{username}",
        "bio_selector": None,
        "not_found_markers": ("page not found", "user not found"),
    },
    {
        "name": "npm",
        "category": "developer",
        "url": "https://www.npmjs.com/~{username}",
        "bio_selector": None,
        "not_found_markers": ("not found", "cannot find"),
    },
    {
        "name": "pypi",
        "category": "developer",
        "url": "https://pypi.org/user/{username}",
        "bio_selector": None,
        "not_found_markers": ("we looked everywhere but couldn't find this page",),
    },
    {
        "name": "twitter",
        "category": "social",
        "url": "https://x.com/{username}",
        "bio_selector": "[data-testid='UserDescription']",
        "not_found_markers": ("this account doesn't exist", "account suspended"),
    },
    {
        "name": "instagram",
        "category": "social",
        "url": "https://www.instagram.com/{username}",
        "bio_selector": "meta[property='og:description']",
        "not_found_markers": ("sorry, this page isn't available",),
    },
    {
        "name": "facebook",
        "category": "social",
        "url": "https://www.facebook.com/{username}",
        "bio_selector": None,
        "not_found_markers": ("this content isn't available right now",),
    },
    {
        "name": "tiktok",
        "category": "social",
        "url": "https://www.tiktok.com/@{username}",
        "bio_selector": "[data-e2e='user-bio']",
        "not_found_markers": ("couldn't find this account",),
    },
    {
        "name": "snapchat",
        "category": "social",
        "url": "https://www.snapchat.com/add/{username}",
        "bio_selector": None,
        "not_found_markers": ("sorry! we couldn't find",),
    },
    {
        "name": "threads",
        "category": "social",
        "url": "https://www.threads.com/@{username}",
        "bio_selector": None,
        "not_found_markers": ("sorry, this page isn't available",),
    },
    {
        "name": "bluesky",
        "category": "social",
        "url": "https://bsky.app/profile/{username}.bsky.social",
        "bio_selector": None,
        "not_found_markers": ("unable to resolve handle", "profile not found"),
    },
    {
        "name": "mastodon.social",
        "category": "social",
        "url": "https://mastodon.social/@{username}",
        "bio_selector": ".account__header__content",
        "not_found_markers": ("the page you are looking for isn't here",),
    },
    {
        "name": "youtube",
        "category": "video",
        "url": "https://www.youtube.com/@{username}",
        "bio_selector": "#description-container",
        "not_found_markers": ("this page isn't available",),
    },
    {
        "name": "twitch",
        "category": "video",
        "url": "https://www.twitch.tv/{username}",
        "bio_selector": "[data-a-target='profile-panel-description']",
        "not_found_markers": ("unless you've got a time machine",),
    },
    {
        "name": "dailymotion",
        "category": "video",
        "url": "https://www.dailymotion.com/{username}",
        "bio_selector": None,
    },
    {
        "name": "vimeo",
        "category": "video",
        "url": "https://vimeo.com/{username}",
        "bio_selector": ".bio_info",
        "not_found_markers": ("sorry, we couldn't find that page",),
    },
    {
        "name": "rumble",
        "category": "video",
        "url": "https://rumble.com/user/{username}",
        "bio_selector": None,
    },
    {
        "name": "kick",
        "category": "video",
        "url": "https://kick.com/{username}",
        "bio_selector": None,
    },
    {
        "name": "reddit",
        "category": "forum",
        "url": "https://www.reddit.com/user/{username}",
        "bio_selector": None,
        "not_found_markers": (
            "sorry, nobody on reddit goes by that name",
            "this account has been suspended",
        ),
    },
    {
        "name": "quora",
        "category": "forum",
        "url": "https://www.quora.com/profile/{username}",
        "bio_selector": ".profile_description",
    },
    {
        "name": "discourse",
        "category": "forum",
        "url": "https://meta.discourse.org/u/{username}",
        "bio_selector": ".bio",
        "not_found_markers": ("oops! that page doesn't exist or is private",),
    },
    {
        "name": "indeed",
        "category": "professional",
        "url": "https://my.indeed.com/p/{username}",
        "bio_selector": None,
    },
    {
        "name": "wellfound",
        "category": "professional",
        "url": "https://wellfound.com/u/{username}",
        "bio_selector": None,
        "not_found_markers": ("we couldn't find what you were looking for",),
    },
    {
        "name": "crunchbase",
        "category": "professional",
        "url": "https://www.crunchbase.com/person/{username}",
        "bio_selector": None,
    },
    {
        "name": "behance",
        "category": "creative",
        "url": "https://www.behance.net/{username}",
        "bio_selector": ".UserInfo-bio",
        "not_found_markers": ("oops! we can't find that page",),
    },
    {
        "name": "dribbble",
        "category": "creative",
        "url": "https://dribbble.com/{username}",
        "bio_selector": ".bio",
        "not_found_markers": ("whoops, that page is gone",),
    },
    {
        "name": "deviantart",
        "category": "creative",
        "url": "https://www.deviantart.com/{username}",
        "bio_selector": None,
        "not_found_markers": ("llama not found", "page not found"),
    },
    {
        "name": "artstation",
        "category": "creative",
        "url": "https://www.artstation.com/{username}",
        "bio_selector": None,
    },
    {
        "name": "500px",
        "category": "creative",
        "url": "https://500px.com/p/{username}",
        "bio_selector": None,
    },
    {
        "name": "flickr",
        "category": "creative",
        "url": "https://www.flickr.com/people/{username}",
        "bio_selector": ".profile-bio",
        "not_found_markers": ("this is not the page you're looking for",),
    },
    {
        "name": "unsplash",
        "category": "creative",
        "url": "https://unsplash.com/@{username}",
        "bio_selector": None,
        "not_found_markers": ("page not found",),
    },
    {
        "name": "soundcloud",
        "category": "music",
        "url": "https://soundcloud.com/{username}",
        "bio_selector": ".truncatedUserDescription",
        "not_found_markers": ("we can't find that user",),
    },
    {
        "name": "spotify",
        "category": "music",
        "url": "https://open.spotify.com/user/{username}",
        "bio_selector": None,
        "not_found_markers": ("page not found",),
    },
    {
        "name": "bandcamp",
        "category": "music",
        "url": "https://{username}.bandcamp.com",
        "bio_selector": None,
        "not_found_markers": ("sorry, that something isn't here",),
    },
    {
        "name": "last.fm",
        "category": "music",
        "url": "https://www.last.fm/user/{username}",
        "bio_selector": ".header-bio",
        "not_found_markers": ("page not found",),
    },
    {
        "name": "steam",
        "category": "gaming",
        "url": "https://steamcommunity.com/id/{username}",
        "bio_selector": ".profile_summary",
        "not_found_markers": ("the specified profile could not be found",),
    },
    {
        "name": "xbox",
        "category": "gaming",
        "url": "https://account.xbox.com/en-us/profile?gamertag={username}",
        "bio_selector": None,
    },
    {
        "name": "chess.com",
        "category": "gaming",
        "url": "https://www.chess.com/member/{username}",
        "bio_selector": None,
        "not_found_markers": ("the page you are looking for doesn't exist",),
    },
    {
        "name": "lichess",
        "category": "gaming",
        "url": "https://lichess.org/@/{username}",
        "bio_selector": ".profile .bio",
        "not_found_markers": ("page not found",),
    },
    {
        "name": "medium",
        "category": "blogging",
        "url": "https://medium.com/@{username}",
        "bio_selector": None,
        "not_found_markers": ("out of nothing, something.", "page not found"),
    },
    {
        "name": "substack",
        "category": "blogging",
        "url": "https://{username}.substack.com",
        "bio_selector": None,
    },
    {
        "name": "wordpress",
        "category": "blogging",
        "url": "https://{username}.wordpress.com",
        "bio_selector": None,
        "not_found_markers": ("doesn't exist",),
    },
    {
        "name": "tumblr",
        "category": "blogging",
        "url": "https://{username}.tumblr.com",
        "bio_selector": None,
        "not_found_markers": ("there's nothing here.",),
    },
    {
        "name": "blogger",
        "category": "blogging",
        "url": "https://{username}.blogspot.com",
        "bio_selector": None,
        "not_found_markers": ("blog not found",),
    },
    {
        "name": "linktree",
        "category": "link_hub",
        "url": "https://linktr.ee/{username}",
        "bio_selector": None,
        "not_found_markers": ("the page you're looking for doesn't exist",),
    },
    {
        "name": "beacons",
        "category": "link_hub",
        "url": "https://beacons.ai/{username}",
        "bio_selector": None,
    },
    {
        "name": "bio.link",
        "category": "link_hub",
        "url": "https://bio.link/{username}",
        "bio_selector": None,
    },
    {
        "name": "carrd",
        "category": "link_hub",
        "url": "https://{username}.carrd.co",
        "bio_selector": None,
    },
    {
        "name": "telegram",
        "category": "messaging",
        "url": "https://t.me/{username}",
        "bio_selector": ".tgme_page_description",
        "not_found_markers": ("if you have telegram, you can contact",),
    },
    {
        "name": "cashapp",
        "category": "creator",
        "url": "https://cash.app/${username}",
        "bio_selector": None,
    },
    {
        "name": "patreon",
        "category": "creator",
        "url": "https://www.patreon.com/{username}",
        "bio_selector": None,
        "not_found_markers": ("this page could not be found",),
    },
    {
        "name": "buymeacoffee",
        "category": "creator",
        "url": "https://buymeacoffee.com/{username}",
        "bio_selector": None,
        "not_found_markers": ("page not found",),
    },
    {
        "name": "ko-fi",
        "category": "creator",
        "url": "https://ko-fi.com/{username}",
        "bio_selector": None,
        "not_found_markers": ("sorry, we couldn't find that page",),
    },
    {
        "name": "pinterest",
        "category": "other",
        "url": "https://www.pinterest.com/{username}",
        "bio_selector": None,
        "not_found_markers": ("user not found",),
    },
    {
        "name": "goodreads",
        "category": "other",
        "url": "https://www.goodreads.com/{username}",
        "bio_selector": None,
        "not_found_markers": ("page not found",),
    },
    {
        "name": "slideshare",
        "category": "other",
        "url": "https://www.slideshare.net/{username}",
        "bio_selector": None,
    },
    {
        "name": "gravatar",
        "category": "other",
        "url": "https://gravatar.com/{username}",
        "bio_selector": None,
        "not_found_markers": ("not found",),
    },
    {
        "name": "about.me",
        "category": "link_hub",
        "url": "https://about.me/{username}",
        "bio_selector": ".bio",
    },
    {
        "name": "keybase",
        "category": "developer",
        "url": "https://keybase.io/{username}",
        "bio_selector": None,
        "not_found_markers": ("not found",),
    },
]


def select_platforms(
    *,
    names: Iterable[str] | None = None,
    categories: Iterable[str] | None = None,
    platforms: Iterable[PlatformSpec] | None = None,
) -> list[PlatformSpec]:
    """Filter platforms by exact names and/or categories."""
    source = list(PLATFORMS if platforms is None else platforms)
    normalized_names = {name.strip().lower() for name in names} if names else None
    normalized_categories = (
        {cat.strip().lower() for cat in categories} if categories else None
    )

    selected: list[PlatformSpec] = []
    for platform in source:
        if normalized_names and platform["name"].lower() not in normalized_names:
            continue
        if (
            normalized_categories
            and platform.get("category", "").lower() not in normalized_categories
        ):
            continue
        selected.append(platform)
    return selected


def _template_regex(template: str) -> re.Pattern[str]:
    """Compile a platform URL template into a case-insensitive matcher."""
    parts = urlsplit(template)
    host_pattern = re.escape(parts.netloc.lower()).replace(
        r"\{username\}", r"(?P<username>[A-Za-z0-9._-]{1,64})"
    )
    if host_pattern.startswith(r"www\."):
        host_pattern = f"(?:www\\.)?{host_pattern[4:]}"
    else:
        host_pattern = f"(?:www\\.)?{host_pattern}"

    path_pattern = re.escape(parts.path.rstrip("/")).replace(
        r"\{username\}", r"(?P<username>[A-Za-z0-9._-]{1,64})"
    )
    query_pattern = ""
    if parts.query:
        escaped_query = re.escape(parts.query).replace(
            r"\{username\}", r"(?P<username>[A-Za-z0-9._-]{1,64})"
        )
        query_pattern = rf"\?(?:.*&)?{escaped_query}(?:&.*)?$"
    else:
        query_pattern = r"/?(?:\?.*)?$"

    return re.compile(
        rf"^https?://{host_pattern}{path_pattern}{query_pattern}",
        re.IGNORECASE,
    )


def match_platform_url(
    url: str,
    platforms: Iterable[PlatformSpec] | None = None,
) -> tuple[PlatformSpec, str] | None:
    """Match an external URL back to a known platform and extracted username."""
    cleaned = url.strip().rstrip(".,;:)")
    source = PLATFORMS if platforms is None else platforms
    for platform in source:
        match = _template_regex(platform["url"]).match(cleaned)
        if match:
            username = match.group("username").strip("@/")
            if username:
                return platform, username
    return None
