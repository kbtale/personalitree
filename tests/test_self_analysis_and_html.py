import asyncio
from io import StringIO
import json
from unittest.mock import AsyncMock

from django.core.management import call_command
import pytest

from core import self_analysis
from core.exceptions import QuestionnaireError
from core.models import ProfileResult, RawScrape, Target
from core.reporting.html_report import render_html_report


def test_list_available_banks_finds_all_ten_instruments():
    banks = self_analysis.list_available_banks()
    slugs = {bank["slug"] for bank in banks}
    assert len(banks) == 10
    assert {
        "ipip-big-five-50",
        "mini-ipip6-24",
        "oejts-1.2",
        "hexaco-60",
        "sd3-27",
        "mfq-2-36",
        "riasec-48",
        "enneagram-36",
        "disc-24",
        "four-temperaments-24",
    }.issubset(slugs)


def test_score_quiz_submission_handles_reverse_scoring_and_rejects_booleans():
    result = self_analysis.score_quiz_submission(
        "mini-ipip6-24",
        {
            "M1": 5,
            "M2": 5,
            "M3": 1,
            "M4": 1,
        },
    )
    instrument = result["instruments"][0]
    assert instrument["traits"]["extraversion"]["average"] == 5.0
    assert instrument["traits"]["extraversion"]["coverage"] == 1.0

    with pytest.raises(QuestionnaireError):
        self_analysis.score_quiz_submission("mini-ipip6-24", {"M1": True})


def test_score_quiz_submission_derives_oejts_type_and_riasec_code():
    oejts_bank = self_analysis.load_bank("oejts-1.2")
    answers = {
        item["id"]: (1 if item.get("reverse_scored") else 5)
        for item in oejts_bank["items"]
    }
    report = self_analysis.score_quiz_submission("oejts-1.2", answers)
    assert report["instruments"][0]["type"] == "ENTP"

    riasec_answers = {"R1": 4, "I1": 5, "A1": 2, "S1": 1, "E1": 2, "C1": 3}
    riasec_report = self_analysis.score_quiz_submission("riasec-48", riasec_answers)
    assert riasec_report["instruments"][0]["summary_code"] == "IRC"


@pytest.mark.django_db
def test_evaluate_own_writing_requires_consent_and_is_ephemeral(monkeypatch):
    with pytest.raises(QuestionnaireError):
        asyncio.run(
            self_analysis.evaluate_own_writing(
                "Some writing.",
                slugs=["disc-24"],
                consent=False,
            )
        )

    async def _respond(prompt: str, payload: str) -> str:
        ids = [line.split()[1] for line in prompt.splitlines() if line.startswith("- ")]
        return json.dumps(
            [
                {
                    "id": item_id,
                    "score": 5 if item_id == "D1" else None,
                    "quote": "focus on bottom-line results" if item_id == "D1" else "",
                    "platform": "self-text",
                }
                for item_id in ids
            ]
        )

    monkeypatch.setattr(
        self_analysis, "generate_llm_response", AsyncMock(side_effect=_respond)
    )

    report = asyncio.run(
        self_analysis.evaluate_own_writing(
            "I always focus on bottom-line results and ship fast.",
            slugs=["disc-24"],
            consent=True,
        )
    )

    assert report["ephemeral"] is True
    assert Target.objects.count() == 0
    assert RawScrape.objects.count() == 0
    dominance = report["instruments"][0]["traits"]["dominance"]
    assert dominance["average"] == 5.0
    assert dominance["evidence"][0]["verified"] is True


def test_html_report_renders_svg_radar_tree_and_escapes_html():
    sample = self_analysis.build_sample_report()
    sample["target"]["username"] = "<script>alert(1)</script>"

    html = render_html_report(sample)

    assert "<svg" in html
    assert "Identity Discovery Tree" in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "<script>alert(1)</script>" not in html
    assert "http://cdn" not in html and "https://cdn" not in html


@pytest.mark.django_db
def test_report_target_html_flag_renders_standalone_html(instrument, target):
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
            },
            "caution": {
                "name": "Caution",
                "average": 3.0,
                "answers": 1,
                "total_items": 1,
                "coverage": 1.0,
            },
        },
    )
    stdout = StringIO()
    call_command("report_target", target.pk, "--html", stdout=stdout)
    output = stdout.getvalue()
    assert "<!DOCTYPE html>" in output
    assert "Sample Instrument" in output
