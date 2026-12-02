import asyncio
from collections.abc import Iterable
from dataclasses import dataclass
import logging
import re
from typing import Any, TypedDict

from lxml import html as lxml_html
from lxml.etree import ParserError
from playwright.async_api import Error as PlaywrightError, Page

from core.constants import (
    HTTP_OK,
    MAX_DISCOVERY_CANDIDATES,
    MAX_DISCOVERY_DEPTH,
)
from core.models import DiscoveredAccount, Target
from core.scraper.browser import StealthBrowser, browser_options
from core.scraper.identity import (
    KnownProfiles,
    canonical_url,
    confidence_for,
    normalize_display_name,
    profile_exists,
    signals_for,
)
from core.scraper.platforms import (
    PLATFORMS,
    PlatformSpec,
    match_platform_url,
    select_platforms,
)
from core.scraper.throttle import HostPacer, fetch

logger = logging.getLogger(__name__)

CONCURRENCY_LIMIT = 5

URL_PATTERN = re.compile(r"https?://[^\s\"'<>)\]},]+", re.IGNORECASE)

HANDLE_PATTERN = re.compile(r"(?<!\w)@([A-Za-z0-9_.]{2,30})(?!\w)")


class BioLinks(TypedDict):
    """The URLs and handles a profile bio points at."""

    urls: list[str]
    handles: list[str]


class PlatformCandidate(TypedDict):
    """A profile the platform proved exists, with its links and evidence."""

    platform: str
    url: str
    username: str
    display_name: str
    confidence: float
    signals: list[str]
    bio_selector: str | None
    links: BioLinks


@dataclass
class ProbeContext:
    """Everything one probe shares with the rest of the run."""

    browser: StealthBrowser
    pacer: HostPacer
    known: KnownProfiles
    from_bio: bool


@dataclass(frozen=True)
class DiscoveryOptions:
    """Configuration for a discovery tree traversal."""

    max_depth: int = MAX_DISCOVERY_DEPTH
    platform_names: Iterable[str] | None = None
    platform_categories: Iterable[str] | None = None


@dataclass(frozen=True)
class DiscoveryItem:
    """One node queued for cross-platform or targeted platform discovery."""

    username: str
    depth: int
    from_bio: bool
    parent_account_id: int | None = None
    discovered_via: str = DiscoveredAccount.DiscoverySource.SEED
    target_platform: str | None = None


async def _read_display_name(page: Page) -> str:
    """Read the profile's own name, preferring og:title over the document title."""
    meta = await page.query_selector("meta[property='og:title']")
    if meta:
        content = await meta.get_attribute("content")
        if content and content.strip():
            return content.strip()
    title = await page.title()
    return title.strip()


async def _check_platform(
    context: ProbeContext,
    platform: PlatformSpec,
    username: str,
    semaphore: asyncio.Semaphore,
) -> PlatformCandidate | None:
    """Check one platform, prove the profile exists, and always close the page."""
    url = platform["url"].format(username=username)
    async with semaphore:
        page = await context.browser.new_page()
        try:
            response = await fetch(page, url, context.pacer)
            if response is None or response.status != HTTP_OK:
                return None

            content = await page.content()
            if not profile_exists(url, page.url, content, platform):
                logger.debug("%s did not prove a profile exists", url)
                return None

            candidate: PlatformCandidate = {
                "platform": platform["name"],
                "url": url,
                "username": username,
                "display_name": await _read_display_name(page),
                "confidence": 0.0,
                "signals": [],
                "bio_selector": platform.get("bio_selector"),
                "links": {"urls": [], "handles": []},
            }
            candidate["links"] = await extract_bio_links(page, candidate)
            candidate["signals"] = signals_for(
                {
                    "username": username,
                    "display_name": candidate["display_name"],
                    "bio_urls": candidate["links"]["urls"],
                    "from_bio": context.from_bio,
                },
                context.known,
            )
            candidate["confidence"] = confidence_for(candidate["signals"])
            return candidate
        except PlaywrightError as exc:
            logger.debug("Failed to check %s: %s", url, exc)
            return None
        finally:
            await StealthBrowser.close_page(page)


async def resolve_username(
    context: ProbeContext,
    username: str,
    platforms: Iterable[PlatformSpec] | None = None,
) -> list[PlatformCandidate]:
    """Resolve a username across the selected platforms."""
    semaphore = asyncio.Semaphore(CONCURRENCY_LIMIT)
    selected = list(PLATFORMS if platforms is None else platforms)

    tasks = [
        _check_platform(context, platform, username, semaphore) for platform in selected
    ]

    results = await asyncio.gather(*tasks, return_exceptions=True)

    confirmed: list[PlatformCandidate] = []
    for result in results:
        if isinstance(result, Exception):
            logger.warning("Platform check raised: %s", result)
        elif result is not None:
            confirmed.append(result)

    logger.info(
        "Resolved '%s': %d/%d platforms confirmed",
        username,
        len(confirmed),
        len(selected),
    )
    return confirmed


async def _read_selector_text(page: Page, selector: str) -> str:
    """Read text or meta content attribute from a CSS selector."""
    element = await page.query_selector(selector)
    if not element:
        return ""
    if selector.lstrip().lower().startswith("meta"):
        return await element.get_attribute("content") or ""
    return await element.inner_text()


def _extract_hrefs(
    content: str,
    *,
    include_all_links: bool,
    self_url: str = "",
) -> list[str]:
    """Pull outbound http(s) hrefs from rel='me' links or link-hub pages."""
    if not content:
        return []
    try:
        tree = lxml_html.fromstring(content)
    except ParserError:
        return []
    xpath = (
        "//a[@href]/@href" if include_all_links else "//a[contains(@rel, 'me')]/@href"
    )
    self_canon = canonical_url(self_url) if self_url else ""
    hrefs: list[str] = []
    for href in tree.xpath(xpath):
        if not isinstance(href, str) or not href.startswith(("http://", "https://")):
            continue
        if self_canon and canonical_url(href) == self_canon:
            continue
        if href not in hrefs:
            hrefs.append(href)
    return hrefs


def _platform_spec(platform_name: str) -> PlatformSpec | None:
    for platform in PLATFORMS:
        if platform["name"] == platform_name:
            return platform
    return None


def _is_link_hub(platform_name: str) -> bool:
    spec = _platform_spec(platform_name)
    return bool(spec and spec.get("category") == "link_hub")


async def _extract_selector_hrefs(
    page: Page,
    selectors: tuple[str, ...],
    self_url: str,
) -> list[str]:
    """Read outbound anchor hrefs inside platform-configured profile link areas."""
    evaluate = getattr(page, "evaluate", None)
    if not callable(evaluate) or not selectors:
        return []
    raw_links = await evaluate(
        """(sels) => {
          const out = [];
          for (const sel of sels) {
            document.querySelectorAll(sel + " a[href]").forEach((a) => {
              if (a.href && /^https?:\\/\\//i.test(a.href)) out.push(a.href);
            });
          }
          return out;
        }""",
        list(selectors),
    )
    if not isinstance(raw_links, list):
        return []
    self_canon = canonical_url(self_url) if self_url else ""
    result: list[str] = []
    for href in raw_links:
        if not isinstance(href, str):
            continue
        if self_canon and canonical_url(href) == self_canon:
            continue
        if href not in result:
            result.append(href)
    return result


async def _read_bio_text(page: Page, bio_selector: str | None) -> str:
    """Read bio text from a platform selector or fallback meta description tags."""
    if bio_selector:
        return await _read_selector_text(page, bio_selector)

    for meta_selector in (
        "meta[property='og:description']",
        "meta[name='description']",
    ):
        text = await _read_selector_text(page, meta_selector)
        if text:
            return text
    return ""


async def extract_bio_links(page: Page, platform_result: PlatformCandidate) -> BioLinks:
    """Extract the URLs and handles a bio and profile sidebar point at."""
    urls: list[str] = []
    handles: list[str] = []

    platform_name = platform_result["platform"]
    spec = _platform_spec(platform_name)
    is_hub = bool(spec and spec.get("category") == "link_hub")
    link_selectors = spec.get("link_selectors", ()) if spec else ()

    try:
        bio_text = await _read_bio_text(page, platform_result.get("bio_selector"))
        content = await page.content()

        if not bio_text and content:
            tree = lxml_html.fromstring(content)
            desc_nodes = tree.xpath("//meta[@name='description']/@content")
            if desc_nodes:
                bio_text = desc_nodes[0]

        urls = list(dict.fromkeys(URL_PATTERN.findall(bio_text)))
        for href in await _extract_selector_hrefs(
            page, link_selectors, platform_result["url"]
        ):
            if href not in urls:
                urls.append(href)
        for href in _extract_hrefs(
            content, include_all_links=is_hub, self_url=platform_result["url"]
        ):
            if href not in urls:
                urls.append(href)
        handles = list(dict.fromkeys(HANDLE_PATTERN.findall(bio_text)))

    except (PlaywrightError, ParserError) as exc:
        logger.warning(
            "Bio extraction failed for %s: %s",
            platform_name,
            exc,
        )

    return {"urls": urls, "handles": handles}


def _enqueue_discovery_item(
    queue: list[DiscoveryItem],
    seen_usernames: set[str],
    item: DiscoveryItem,
) -> bool:
    """Queue an unseen handle and report whether the candidate cap was reached."""
    candidate = item.username.lower().strip("@").strip("/")
    if not candidate or candidate in seen_usernames:
        return False
    if len(seen_usernames) >= MAX_DISCOVERY_CANDIDATES:
        return True
    seen_usernames.add(candidate)
    queue.append(
        DiscoveryItem(
            username=candidate,
            depth=item.depth,
            from_bio=item.from_bio,
            parent_account_id=item.parent_account_id,
            discovered_via=item.discovered_via,
            target_platform=item.target_platform,
        )
    )
    return False


def _extend_queue_from_result(
    queue: list[DiscoveryItem],
    seen_usernames: set[str],
    result: PlatformCandidate,
    *,
    parent_account_id: int,
    depth: int,
) -> bool:
    """Enqueue bio handles and platform-matched bio URLs from a confirmed account."""
    is_hub = _is_link_hub(result["platform"])
    url_source = (
        DiscoveredAccount.DiscoverySource.LINK_HUB
        if is_hub
        else DiscoveredAccount.DiscoverySource.BIO_URL
    )
    for url in result["links"]["urls"]:
        matched = match_platform_url(url)
        if not matched:
            continue
        matched_platform, matched_handle = matched
        if _enqueue_discovery_item(
            queue,
            seen_usernames,
            DiscoveryItem(
                username=matched_handle,
                depth=depth + 1,
                from_bio=True,
                parent_account_id=parent_account_id,
                discovered_via=url_source,
                target_platform=matched_platform["name"],
            ),
        ):
            return True

    for handle in result["links"]["handles"]:
        if _enqueue_discovery_item(
            queue,
            seen_usernames,
            DiscoveryItem(
                username=handle,
                depth=depth + 1,
                from_bio=True,
                parent_account_id=parent_account_id,
                discovered_via=DiscoveredAccount.DiscoverySource.BIO_HANDLE,
            ),
        ):
            return True
    return False


def _known_profiles(target: Target) -> KnownProfiles:
    """Collect what the target's confirmed rows already prove."""
    accounts = list(target.discovered_accounts.all())
    names: set[str] = set()
    for account in accounts:
        if account.display_name:
            normalized = normalize_display_name(account.display_name, account.username)
            if normalized:
                names.add(normalized)
            names.add(account.display_name.lower().strip())
    return {
        "handles": {account.username.lower() for account in accounts},
        "names": names,
        "urls": {canonical_url(account.url) for account in accounts},
    }


def _remember(known: KnownProfiles, result: PlatformCandidate) -> None:
    """Add a freshly confirmed profile to what is known, for later probes."""
    known["handles"].add(result["username"].lower())
    if result["display_name"]:
        normalized = normalize_display_name(result["display_name"], result["username"])
        if normalized:
            known["names"].add(normalized)
        known["names"].add(result["display_name"].lower().strip())
    known["urls"].add(canonical_url(result["url"]))


def _corroborate_batch(
    confirmed: list[PlatformCandidate],
    known: KnownProfiles,
    *,
    from_bio: bool,
) -> None:
    """Cross-corroborate display names and bio URLs across peers in the same batch."""
    for idx, result in enumerate(confirmed):
        peer_names = set(known["names"])
        peer_urls = set(known["urls"])
        for peer_idx, peer in enumerate(confirmed):
            if peer_idx == idx:
                continue
            if peer["display_name"]:
                norm = normalize_display_name(peer["display_name"], peer["username"])
                if norm:
                    peer_names.add(norm)
                peer_names.add(peer["display_name"].lower().strip())
            peer_urls.add(canonical_url(peer["url"]))

        peer_known: KnownProfiles = {
            "handles": known["handles"],
            "names": peer_names,
            "urls": peer_urls,
        }
        result["signals"] = signals_for(
            {
                "username": result["username"],
                "display_name": result["display_name"],
                "bio_urls": result["links"]["urls"],
                "from_bio": from_bio,
            },
            peer_known,
        )
        result["confidence"] = confidence_for(result["signals"])


async def _explore_queue(
    target: Target,
    browser: StealthBrowser,
    pacer: HostPacer,
    known: KnownProfiles,
    *,
    options: DiscoveryOptions,
) -> set[str]:
    """Walk the handle and bio-URL discovery queue using an active browser session."""
    seed = target.seed_username
    seen_usernames: set[str] = {seed.lower()}
    queue: list[DiscoveryItem] = [
        DiscoveryItem(
            username=seed,
            depth=0,
            from_bio=False,
            parent_account_id=None,
            discovered_via=DiscoveredAccount.DiscoverySource.SEED,
        )
    ]
    capped = False

    platforms: list[PlatformSpec] | None = None
    if options.platform_names is not None or options.platform_categories is not None:
        platforms = select_platforms(
            names=options.platform_names,
            categories=options.platform_categories,
            platforms=PLATFORMS,
        )

    while queue and not capped:
        item = queue.pop(0)
        if item.depth > options.max_depth:
            continue

        logger.info(
            "Resolving '%s' (depth %d/%d)",
            item.username,
            item.depth,
            options.max_depth,
        )

        context = ProbeContext(
            browser=browser,
            pacer=pacer,
            known=known,
            from_bio=item.from_bio,
        )
        confirmed = (
            await resolve_username(context, item.username)
            if platforms is None
            else await resolve_username(context, item.username, platforms)
        )
        _corroborate_batch(confirmed, known, from_bio=item.from_bio)

        for result in confirmed:
            account = await asyncio.to_thread(
                _save_discovered_account,
                target,
                result,
                parent_account_id=item.parent_account_id,
                depth=item.depth,
                discovered_via=item.discovered_via,
            )
            _remember(known, result)

            if _extend_queue_from_result(
                queue,
                seen_usernames,
                result,
                parent_account_id=account.pk,
                depth=item.depth,
            ):
                logger.warning(
                    "Discovery cap of %d candidates reached for '%s'",
                    MAX_DISCOVERY_CANDIDATES,
                    seed,
                )
                capped = True

    return seen_usernames


async def build_discovery_tree(
    target_id: int,
    pacer: HostPacer,
    max_depth: int = MAX_DISCOVERY_DEPTH,
    *,
    browser: StealthBrowser | None = None,
    options: DiscoveryOptions | None = None,
) -> None:
    """
    Main entry point for identity discovery.
    Resolves usernames across platforms, reads the handles and platform URLs
    their bios point at, and builds a parent-child discovery tree up to max_depth.
    """
    target = await asyncio.to_thread(Target.objects.fetch, target_id)
    seed = target.seed_username
    known = await asyncio.to_thread(_known_profiles, target)
    known["handles"].add(seed.lower())
    run_options = options or DiscoveryOptions(max_depth=max_depth)

    if browser is not None:
        seen_usernames = await _explore_queue(
            target,
            browser,
            pacer,
            known,
            options=run_options,
        )
    else:
        launch_options = await browser_options()
        async with StealthBrowser(**launch_options) as managed_browser:
            seen_usernames = await _explore_queue(
                target,
                managed_browser,
                pacer,
                known,
                options=run_options,
            )

    logger.info(
        "Discovery tree complete for '%s': %d unique handles explored",
        seed,
        len(seen_usernames),
    )


def _save_discovered_account(
    target: Target,
    result: PlatformCandidate,
    *,
    parent_account_id: int | None = None,
    depth: int = 0,
    discovered_via: str = DiscoveredAccount.DiscoverySource.SEED,
) -> DiscoveredAccount:
    """Save or update a DiscoveredAccount row with tree provenance."""
    account, _ = DiscoveredAccount.objects.update_or_create(
        target=target,
        platform_name=result["platform"],
        username=result["username"],
        defaults={
            "url": result["url"],
            "display_name": result["display_name"],
            "confidence": result["confidence"],
            "signals": result["signals"],
            "parent_account_id": parent_account_id,
            "depth": depth,
            "discovered_via": discovered_via,
        },
    )
    return account


def build_account_tree(accounts: Iterable[DiscoveredAccount]) -> list[dict[str, Any]]:
    """Serialize flat DiscoveredAccount rows into nested parent-child tree nodes."""
    nodes: dict[int, dict[str, Any]] = {}
    for account in accounts:
        nodes[account.pk] = {
            "id": account.pk,
            "platform": account.platform_name,
            "username": account.username,
            "display_name": account.display_name,
            "url": account.url,
            "depth": account.depth,
            "discovered_via": account.discovered_via,
            "parent_id": account.parent_account_id,
            "confidence": account.confidence,
            "signals": list(account.signals),
            "children": [],
        }

    roots: list[dict[str, Any]] = []
    for account in accounts:
        node = nodes[account.pk]
        parent_id = account.parent_account_id
        if parent_id is not None and parent_id in nodes and parent_id != account.pk:
            nodes[parent_id]["children"].append(node)
        else:
            roots.append(node)
    return roots
