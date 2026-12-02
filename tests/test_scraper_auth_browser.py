import asyncio

from playwright.async_api import Error as PlaywrightError
import pytest

from core.scraper import browser as browser_mod
from core.scraper.auth import detect_login_wall
from core.scraper.browser import StealthBrowser, _get_proxy_url
from core.scraper.extractor import scrape_profile_content
from core.scraper.platforms import PLATFORMS, select_platforms


class _FakeElement:
    def __init__(self, visible: bool = True):
        self._visible = visible

    async def is_visible(self) -> bool:
        return self._visible


class _FakePage:
    def __init__(
        self,
        url: str = "https://github.com/octocat",
        selectors: dict[str, _FakeElement] | None = None,
        body_text: str = "Octocat bio and repositories",
        title: str = "octocat",
    ):
        self.url = url
        self._selectors = selectors or {}
        self._body_text = body_text
        self._title = title

    async def query_selector(self, selector: str):
        return self._selectors.get(selector)

    async def inner_text(self, selector: str) -> str:
        return self._body_text

    async def title(self) -> str:
        return self._title


class _FakeBrowser:
    async def human_scroll(self, page, steps: int = 5) -> None:
        return None

    async def random_delay(self, min_s: float = 0.1, max_s: float = 0.2) -> None:
        return None


def test_public_profile_with_navbar_login_link_is_not_a_login_wall():
    page = _FakePage(
        url="https://github.com/octocat",
        selectors={"[href*='/login']": _FakeElement(visible=True)},
    )

    assert asyncio.run(detect_login_wall(page)) is False


def test_redirect_to_login_url_is_detected_as_login_wall():
    page = _FakePage(url="https://www.instagram.com/accounts/login/?next=/octocat")

    assert asyncio.run(detect_login_wall(page)) is True


def test_visible_password_input_is_detected_as_login_wall():
    page = _FakePage(
        url="https://x.com/octocat",
        selectors={"input[type='password']": _FakeElement(visible=True)},
    )

    assert asyncio.run(detect_login_wall(page)) is True


@pytest.mark.django_db
def test_proxy_url_reads_from_environment(monkeypatch):
    monkeypatch.setenv("PROXY_URL", "http://proxy.internal:8080")

    assert _get_proxy_url() == "http://proxy.internal:8080"


def test_platforms_have_no_jquery_selectors_or_dead_angel_domain():
    names = {platform["name"] for platform in PLATFORMS}
    assert "angel.co" not in names
    assert "wellfound" in names
    for platform in PLATFORMS:
        selector = platform.get("bio_selector") or ""
        assert ":contains(" not in selector
        assert platform.get("category")


def test_select_platforms_filters_by_name_and_category():
    by_name = select_platforms(names={"github", "reddit"})
    assert {platform["name"] for platform in by_name} == {"github", "reddit"}

    by_category = select_platforms(categories={"developer"})
    assert any(platform["name"] == "github" for platform in by_category)
    assert all(platform["category"] == "developer" for platform in by_category)


def test_scrape_profile_content_returns_text_and_metadata():
    page = _FakePage(body_text="  Hello world  ", title="Octocat Profile")

    result = asyncio.run(scrape_profile_content(_FakeBrowser(), page, "github"))

    assert result["raw_text"] == "Hello world"
    assert result["metadata"]["platform"] == "github"
    assert result["metadata"]["title"] == "Octocat Profile"


def test_stealth_browser_auto_installs_missing_chromium_and_retries(monkeypatch):
    calls = {"launch": 0, "installed": 0}

    class _FakeBrowserInstance:
        async def close(self):
            return None

    class _FakeChromium:
        async def launch(self, **kwargs):
            calls["launch"] += 1
            if calls["launch"] == 1:
                raise PlaywrightError("Executable doesn't exist at /tmp/chrome")
            return _FakeBrowserInstance()

    class _FakePlaywright:
        chromium = _FakeChromium()

        async def stop(self):
            return None

    class _FakeStarter:
        async def start(self):
            return _FakePlaywright()

    def _fake_install():
        calls["installed"] += 1

    monkeypatch.setattr(browser_mod, "async_playwright", lambda: _FakeStarter())
    monkeypatch.setattr(browser_mod, "_install_chromium", _fake_install)

    async def _run():
        async with StealthBrowser():
            pass

    asyncio.run(_run())

    assert calls["installed"] == 1
    assert calls["launch"] == 2
