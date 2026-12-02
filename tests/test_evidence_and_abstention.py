import asyncio
from io import StringIO
import json
from unittest.mock import AsyncMock

from django.core.management import call_command
import pytest

from core.llm import pipeline
from core.models import (
    Framework,
    ProfileResult,
    ProfileSnapshot,
    Question,
    QuestionnaireResponse,
    RawScrape,
    Trait,
)

pytestmark = pytest.mark.django_db(transaction=True)


def test_abstention_null_scores_and_verified_evidence_quotes(
    instrument, monkeypatch, target
):
    RawScrape.objects.create(
        target=target,
        platform_name="github",
        username="seed_user",
        raw_text_dump="I love building experimental prototypes every weekend.",
    )
    response_json = json.dumps(
        [
            {
                "id": "Q1",
                "score": 5,
                "quote": "building experimental prototypes every weekend",
                "platform": "github",
            },
            {
                "id": "Q2",
                "score": None,
                "quote": "",
                "platform": "",
            },
            {
                "id": "Q3",
                "score": 4,
                "quote": "fabricated quote not present in source",
                "platform": "github",
            },
        ]
    )
    monkeypatch.setattr(
        pipeline,
        "generate_llm_response",
        AsyncMock(return_value=response_json),
    )

    asyncio.run(pipeline.run_evaluation_pipeline(target.pk))

    q1 = QuestionnaireResponse.objects.get(target=target, question__question_id="Q1")
    q2 = QuestionnaireResponse.objects.get(target=target, question__question_id="Q2")
    q3 = QuestionnaireResponse.objects.get(target=target, question__question_id="Q3")
    assert q1.score == 5
    assert q1.evidence_verified is True
    assert q1.evidence_platform == "github"
    assert q2.score is None
    assert q3.score == 4
    assert q3.evidence_verified is False

    result = ProfileResult.objects.get(target=target, framework=instrument)
    openness = result.score_data["openness"]
    assert openness["average"] == 5.0
    assert openness["answers"] == 1
    assert openness["total_items"] == 2
    assert openness["abstained"] == 1
    assert openness["coverage"] == 0.5
    assert openness["evidence"][0]["verified"] is True

    assert (
        ProfileSnapshot.objects.filter(target=target, framework=instrument).count() == 1
    )

    stdout = StringIO()
    call_command("report_target", target.pk, stdout=stdout)
    rendered = stdout.getvalue()
    assert "50% coverage" in rendered
    assert "building experimental prototypes every weekend" in rendered


def test_large_instrument_is_evaluated_in_batches(monkeypatch, target):
    framework = Framework.objects.create(slug="large-bank", name="Large Bank")
    trait = Trait.objects.create(framework=framework, slug="focus", name="Focus")
    for idx in range(1, 26):
        Question.objects.create(
            framework=framework,
            trait=trait,
            question_id=f"L{idx:02d}",
            text=f"Item {idx}.",
        )
    RawScrape.objects.create(
        target=target,
        platform_name="github",
        raw_text_dump="Consistent focused engineer.",
    )

    calls: list[str] = []

    async def _respond(prompt: str, payload: str) -> str:
        calls.append(prompt)
        ids = [
            line.split()[1] for line in prompt.splitlines() if line.startswith("- L")
        ]
        return json.dumps([{"id": item_id, "score": 4} for item_id in ids])

    monkeypatch.setattr(pipeline, "generate_llm_response", _respond)

    asyncio.run(pipeline.run_evaluation_pipeline(target.pk))

    assert len(calls) == 2
    result = ProfileResult.objects.get(target=target, framework=framework)
    assert result.score_data["focus"]["answers"] == 25
    assert result.score_data["focus"]["coverage"] == 1.0
