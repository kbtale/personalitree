import asyncio

import pytest

from core.models import DiscoveredAccount, RawScrape, Target
from core.scraper import resolver
from core.scraper.extractor import scrape_profile_content
from core.scraper.platforms import match_platform_url
from core.scraper.tasks import _save_raw_scrape
from core.scraper.throttle import HostPacer
from core.scraper.truncation import prepare_llm_payload


@pytest.mark.parametrize(
    ("url", "expected_platform", "expected_handle"),
    [
        ("https://github.com/octocat", "github", "octocat"),
        ("https://www.github.com/octocat/", "github", "octocat"),
        ("https://x.com/builder_dev?s=20", "twitter", "builder_dev"),
        ("https://news.ycombinator.com/user?id=pg", "hackernews", "pg"),
        ("https://linktr.ee/creator_one", "linktree", "creator_one"),
        ("https://alice.substack.com", "substack", "alice"),
    ],
)
def test_match_platform_url_extracts_platform_and_handle(
    url, expected_platform, expected_handle
):
    matched = match_platform_url(url)
    assert matched is not None
    platform, username = matched
    assert platform["name"] == expected_platform
    assert username == expected_handle


def test_match_platform_url_ignores_unknown_domains():
    assert match_platform_url("https://example.org/about") is None


@pytest.mark.django_db(transaction=True)
def test_discovery_tree_follows_bio_urls_and_records_parent_child_links(monkeypatch):
    target = Target.objects.create(seed_username="seed_user")

    async def _resolve_username(context, username, platforms=None):
        if username == "seed_user":
            return [
                {
                    "platform": "github",
                    "url": "https://github.com/seed_user",
                    "username": "seed_user",
                    "display_name": "Seed User",
                    "confidence": 0.4,
                    "signals": ["existence_proven", "handle_matches_seed"],
                    "bio_selector": ".bio",
                    "links": {
                        "urls": ["https://x.com/alt_handle"],
                        "handles": [],
                    },
                }
            ]
        if username == "alt_handle":
            return [
                {
                    "platform": "twitter",
                    "url": "https://x.com/alt_handle",
                    "username": "alt_handle",
                    "display_name": "Seed User",
                    "confidence": 0.4,
                    "signals": ["existence_proven", "probed_from_confirmed_bio"],
                    "bio_selector": None,
                    "links": {"urls": [], "handles": []},
                }
            ]
        return []

    class _DummyBrowser:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

    monkeypatch.setattr(resolver, "resolve_username", _resolve_username)
    pacer = HostPacer(delay=0.0, concurrency=1, budget=50, retries=0)

    asyncio.run(
        resolver.build_discovery_tree(
            target.pk,
            pacer,
            browser=_DummyBrowser(),
        )
    )

    root = DiscoveredAccount.objects.get(target=target, platform_name="github")
    child = DiscoveredAccount.objects.get(target=target, platform_name="twitter")
    assert root.depth == 0
    assert root.parent_account is None
    assert root.discovered_via == DiscoveredAccount.DiscoverySource.SEED

    assert child.depth == 1
    assert child.parent_account_id == root.pk
    assert child.discovered_via == DiscoveredAccount.DiscoverySource.BIO_URL

    tree = resolver.build_account_tree(target.discovered_accounts.all())
    assert len(tree) == 1
    assert tree[0]["platform"] == "github"
    assert len(tree[0]["children"]) == 1
    assert tree[0]["children"][0]["platform"] == "twitter"
    assert tree[0]["children"][0]["discovered_via"] == "bio_url"


@pytest.mark.django_db
def test_multiple_handles_on_same_platform_do_not_overwrite_scrapes(target):
    acc1 = DiscoveredAccount.objects.create(
        target=target,
        platform_name="github",
        username="handle_one",
        url="https://github.com/handle_one",
    )
    acc2 = DiscoveredAccount.objects.create(
        target=target,
        platform_name="github",
        username="handle_two",
        url="https://github.com/handle_two",
    )

    _save_raw_scrape(target.pk, acc1, "first bio", {"platform": "github"})
    _save_raw_scrape(target.pk, acc2, "second bio", {"platform": "github"})

    assert RawScrape.objects.filter(target=target, platform_name="github").count() == 2


@pytest.mark.django_db
def test_balanced_truncation_prevents_one_platform_from_starving_others(
    monkeypatch, target
):
    from core.scraper import truncation

    monkeypatch.setattr(
        truncation,
        "get_config",
        lambda key, default: "30" if key == "MAX_LLM_TOKENS" else default,
    )
    RawScrape.objects.create(
        target=target,
        platform_name="github",
        username="alice",
        raw_text_dump="A" * 500,
    )
    RawScrape.objects.create(
        target=target,
        platform_name="reddit",
        username="alice",
        raw_text_dump="B" * 40,
    )

    payload = prepare_llm_payload(target.pk)

    assert "[github/alice]" in payload
    assert "[reddit/alice]" in payload
    assert "B" * 20 in payload
    assert len(payload) <= 120


def test_structured_extractor_prefers_evaluated_clean_text():
    class _StructuredPage:
        url = "https://github.com/octocat"

        async def evaluate(self, script, selectors):
            return "Line one\n\n\n\nLine two"

        async def inner_text(self, selector):
            return "noisy navbar footer"

        async def title(self):
            return "octocat"

    class _DummyBrowser:
        async def human_scroll(self, page, steps=6):
            return None

        async def random_delay(self, min_s=0.1, max_s=0.2):
            return None

    result = asyncio.run(
        scrape_profile_content(_DummyBrowser(), _StructuredPage(), "github")
    )

    assert result["raw_text"] == "Line one\n\nLine two"
