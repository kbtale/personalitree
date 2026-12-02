import json
from unittest.mock import AsyncMock

from django.test import Client
import pytest

from core import self_analysis
from core.exceptions import MissingCredentialError
from core.models import DiscoveredAccount, ProfileResult

pytestmark = pytest.mark.django_db


def test_reports_list_and_detail_return_real_target_data(instrument, target):
    DiscoveredAccount.objects.create(
        target=target,
        platform_name="github",
        username="seed_user",
        url="https://github.com/seed_user",
        confidence=0.4,
        signals=["existence_proven", "handle_matches_seed"],
    )
    ProfileResult.objects.create(
        target=target,
        framework=instrument,
        score_data={
            "openness": {
                "name": "Openness",
                "average": 4.5,
                "answers": 2,
                "total_items": 2,
                "coverage": 1.0,
            }
        },
    )
    client = Client()

    list_res = client.get("/api/reports/")
    assert list_res.status_code == 200
    rows = list_res.json()["targets"]
    assert len(rows) == 1
    assert rows[0]["username"] == "seed_user"
    assert rows[0]["accounts_count"] == 1
    assert rows[0]["instruments_count"] == 1

    detail_res = client.get(f"/api/reports/{target.pk}/")
    assert detail_res.status_code == 200
    payload = detail_res.json()
    assert payload["target"]["username"] == "seed_user"
    assert len(payload["account_tree"]) == 1

    missing = client.get("/api/reports/99999/")
    assert missing.status_code == 404


def test_banks_and_html_export_endpoints(instrument, target):
    client = Client()

    banks_res = client.get("/api/self/banks/")
    assert banks_res.status_code == 200
    assert len(banks_res.json()["banks"]) == 10

    detail_res = client.get("/api/self/banks/mini-ipip6-24/")
    assert detail_res.status_code == 200
    assert len(detail_res.json()["items"]) == 24

    missing_res = client.get("/api/self/banks/does-not-exist/")
    assert missing_res.status_code == 404

    report = client.get(f"/api/reports/{target.pk}/").json()
    export_res = client.post(
        "/api/self/export-html/",
        data=json.dumps(report),
        content_type="application/json",
    )
    assert export_res.status_code == 200
    assert "text/html" in export_res["Content-Type"]
    assert "<!DOCTYPE html>" in export_res.content.decode("utf-8")


def test_analyze_text_enforces_consent_and_handles_missing_api_key(monkeypatch):
    client = Client()

    no_consent = client.post(
        "/api/self/analyze-text/",
        data=json.dumps(
            {"text": "Hello world", "slugs": ["disc-24"], "consent": False}
        ),
        content_type="application/json",
    )
    assert no_consent.status_code == 400

    monkeypatch.setattr(
        self_analysis,
        "generate_llm_response",
        AsyncMock(
            side_effect=MissingCredentialError("GOOGLE_API_KEY is not configured")
        ),
    )
    no_key = client.post(
        "/api/self/analyze-text/",
        data=json.dumps({"text": "Hello world", "slugs": ["disc-24"], "consent": True}),
        content_type="application/json",
    )
    assert no_key.status_code == 503
    assert no_key.json()["code"] == "provider_unconfigured"


def test_studio_root_returns_html():
    client = Client()
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response["Content-Type"]


def test_api_sanitizes_local_paths_and_playwright_banners_from_errors(target):
    target.status = target.Status.FAILED
    target.last_error = (
        r"BrowserType.launch: Executable doesn't exist at "
        r"C:\Users\Alice\AppData\Local\ms-playwright\chrome.exe"
    )
    target.save(update_fields=["status", "last_error"])

    client = Client()
    list_row = client.get("/api/reports/").json()["targets"][0]
    detail = client.get(f"/api/reports/{target.pk}/").json()

    for error_text in (list_row["last_error"], detail["target"]["last_error"]):
        assert "C:\\Users" not in error_text
        assert "Alice" not in error_text
        assert "ms-playwright" not in error_text
        assert "Headless browser failed" in error_text

    target.last_error = "Failed reading /home/bob/secret/file.txt"
    target.save(update_fields=["last_error"])
    detail_posix = client.get(f"/api/reports/{target.pk}/").json()
    assert "/home/bob" not in detail_posix["target"]["last_error"]
