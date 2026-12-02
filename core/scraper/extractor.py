import logging
import re
from typing import Any, TypedDict

from playwright.async_api import Error as PlaywrightError, Page

from core.scraper.browser import StealthBrowser
from core.scraper.platforms import BOT_CHALLENGE_MARKERS

logger = logging.getLogger(__name__)

DEFAULT_SCROLL_STEPS = 6
SPA_HYDRATE_TIMEOUT_MS = 2500

LOW_SIGNAL_SHELL_MARKERS = (
    "log in\nsign up\nmeta",
    "404 bio not found",
)

PLATFORM_CONTENT_SELECTORS: dict[str, tuple[str, ...]] = {
    "github": (
        ".p-note .js-user-profile-bio",
        ".pinned-item-list-item",
        ".markdown-body",
    ),
    "reddit": ("main", "[data-testid='post-container']", "shreddit-post"),
    "dev.to": (".profile-header__bio", "article"),
    "hackernews": ("table#hnmain",),
    "mastodon.social": (".account__header__content", ".status__content"),
}

CLEAN_BODY_SCRIPT = """
(selectors) => {
  const clone = document.body ? document.body.cloneNode(true) : null;
  if (!clone) return "";
  for (const tag of ["nav", "footer", "aside", "script", "style", "noscript"]) {
    clone.querySelectorAll(tag).forEach((el) => el.remove());
  }
  const chunks = [];
  for (const sel of selectors || []) {
    clone.querySelectorAll(sel).forEach((el) => {
      const text = (el.innerText || el.textContent || "").trim();
      if (text) chunks.push(text);
    });
  }
  if (chunks.length > 0) return chunks.join("\\n\\n");
  const primary = clone.querySelector("main, article") || clone;
  return (primary.innerText || primary.textContent || "").trim();
}
"""

WHITESPACE_RUN = re.compile(r"\n{3,}")


class ScrapeContent(TypedDict):
    """Text and metadata extracted from a loaded profile page."""

    raw_text: str
    metadata: dict[str, Any]


def _normalize_text(text: str) -> str:
    """Collapse excessive blank lines while preserving paragraph breaks."""
    lines = [line.strip() for line in text.splitlines()]
    joined = "\n".join(lines).strip()
    return WHITESPACE_RUN.sub("\n\n", joined)


async def _extract_clean_text(page: Page, platform_name: str) -> str:
    """Extract main content stripped of page chrome, falling back to body text."""
    evaluate = getattr(page, "evaluate", None)
    if callable(evaluate):
        selectors = list(PLATFORM_CONTENT_SELECTORS.get(platform_name, ()))
        extracted = await evaluate(CLEAN_BODY_SCRIPT, selectors)
        if isinstance(extracted, str) and extracted.strip():
            return _normalize_text(extracted)
    return _normalize_text(await page.inner_text("body"))


def _is_noise_dump(text: str) -> bool:
    lowered = text.lower()
    return any(marker in lowered for marker in BOT_CHALLENGE_MARKERS) or any(
        marker in lowered for marker in LOW_SIGNAL_SHELL_MARKERS
    )


async def scrape_profile_content(
    browser: StealthBrowser,
    page: Page,
    platform_name: str,
) -> ScrapeContent:
    """
    Extract cleaned visible text content and metadata from an already-loaded profile.
    Returns a dict with 'raw_text' and 'metadata'.
    """
    raw_text = ""
    metadata: dict[str, Any] = {}

    try:
        wait_for_load_state = getattr(page, "wait_for_load_state", None)
        if callable(wait_for_load_state):
            try:
                await wait_for_load_state("networkidle", timeout=SPA_HYDRATE_TIMEOUT_MS)
            except PlaywrightError:
                pass
        await browser.human_scroll(page, steps=DEFAULT_SCROLL_STEPS)
        await browser.random_delay(0.5, 1.5)

        extracted = await _extract_clean_text(page, platform_name)
        raw_text = "" if _is_noise_dump(extracted) else extracted

        title = await page.title()
        url = page.url

        metadata = {
            "title": title,
            "url": url,
            "platform": platform_name,
        }

    except PlaywrightError as exc:
        logger.warning("Content extraction failed for '%s': %s", platform_name, exc)

    return {"raw_text": raw_text.strip(), "metadata": metadata}
