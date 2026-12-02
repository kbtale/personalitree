import json
from unittest.mock import AsyncMock

from django.test import Client
import pytest

from core import self_analysis
from core.exceptions import MissingCredentialError

pytestmark = pytest.mark.django_db


def test_self_analysis_banks_and_sample_endpoints():
    client = Client()

    banks_res = client.get("/api/self/banks/")
    assert banks_res.status_code == 200
    banks = banks_res.json()["banks"]
    assert len(banks) == 10

    detail_res = client.get("/api/self/banks/mini-ipip6-24/")
    assert detail_res.status_code == 200
    assert len(detail_res.json()["items"]) == 24

    missing_res = client.get("/api/self/banks/does-not-exist/")
    assert missing_res.status_code == 404

    sample_res = client.get("/api/self/sample/")
    assert sample_res.status_code == 200
    assert sample_res.json()["mode"] == "sample"


def test_self_analysis_quiz_and_html_export_endpoints():
    client = Client()

    quiz_res = client.post(
        "/api/self/quiz/",
        data=json.dumps(
            {
                "slug": "mini-ipip6-24",
                "answers": {"M1": 5, "M2": 4, "M3": 1, "M4": 2},
            }
        ),
        content_type="application/json",
    )
    assert quiz_res.status_code == 200
    report = quiz_res.json()
    assert report["instruments"][0]["traits"]["extraversion"]["average"] == 4.5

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
            side_effect=MissingCredentialError("OPENAI_API_KEY is not configured")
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
