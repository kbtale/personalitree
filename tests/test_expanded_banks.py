from pathlib import Path

from django.core.management import call_command
import pytest

from core.models import Framework
from core.scoring.type_code import profile_summary

pytestmark = pytest.mark.django_db

BANKS_DIR = Path(__file__).resolve().parent.parent / "banks"


@pytest.mark.parametrize(
    ("filename", "slug", "trait_count", "item_count"),
    [
        ("hexaco-60.json", "hexaco-60", 6, 60),
        ("sd3-27.json", "sd3-27", 3, 27),
        ("mfq-2-36.json", "mfq-2-36", 6, 36),
        ("riasec-48.json", "riasec-48", 6, 48),
        ("enneagram-36.json", "enneagram-36", 9, 36),
        ("disc-24.json", "disc-24", 4, 24),
        ("four-temperaments-24.json", "four-temperaments-24", 4, 24),
    ],
)
def test_new_banks_load_cleanly_with_expected_structure(
    filename, slug, trait_count, item_count
):
    path = BANKS_DIR / filename
    assert "\u2014" not in path.read_text(encoding="utf-8")

    call_command("load_questionnaire", str(path))

    framework = Framework.objects.get(slug=slug)
    assert framework.traits.count() == trait_count
    assert framework.questions.count() == item_count
    assert framework.citation
    assert framework.source_url


def test_riasec_profile_summary_returns_three_letter_code():
    call_command("load_questionnaire", str(BANKS_DIR / "riasec-48.json"))
    framework = Framework.objects.get(slug="riasec-48")
    scores = {
        "realistic": {"average": 4.2},
        "investigative": {"average": 4.8},
        "artistic": {"average": 3.1},
        "social": {"average": 2.4},
        "enterprising": {"average": 2.9},
        "conventional": {"average": 3.9},
    }

    assert profile_summary(framework, scores) == "IRC"


def test_enneagram_profile_summary_computes_primary_and_circular_wing():
    call_command("load_questionnaire", str(BANKS_DIR / "enneagram-36.json"))
    framework = Framework.objects.get(slug="enneagram-36")

    scores_five = {f"type-{n}": {"average": 2.0} for n in range(1, 10)}
    scores_five["type-5"]["average"] = 4.7
    scores_five["type-4"]["average"] = 4.1
    scores_five["type-6"]["average"] = 3.2
    assert profile_summary(framework, scores_five) == "5w4"

    scores_one = {f"type-{n}": {"average": 2.0} for n in range(1, 10)}
    scores_one["type-1"]["average"] = 4.9
    scores_one["type-9"]["average"] = 4.3
    scores_one["type-2"]["average"] = 3.0
    assert profile_summary(framework, scores_one) == "1w9"


def test_disc_and_temperaments_profile_summaries():
    call_command("load_questionnaire", str(BANKS_DIR / "disc-24.json"))
    disc = Framework.objects.get(slug="disc-24")
    assert (
        profile_summary(
            disc,
            {
                "dominance": {"average": 4.6},
                "influence": {"average": 2.5},
                "steadiness": {"average": 2.1},
                "conscientiousness": {"average": 4.2},
            },
        )
        == "DC"
    )

    call_command("load_questionnaire", str(BANKS_DIR / "four-temperaments-24.json"))
    temps = Framework.objects.get(slug="four-temperaments-24")
    assert (
        profile_summary(
            temps,
            {
                "sanguine": {"average": 2.3},
                "choleric": {"average": 4.1},
                "melancholic": {"average": 4.5},
                "phlegmatic": {"average": 3.0},
            },
        )
        == "Melancholic-Choleric"
    )
