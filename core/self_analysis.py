"""
Consented self-analysis engine: in-memory quiz scoring, ephemeral own-writing
LLM evaluation, bank catalog loading, and deterministic sample report fixture.
"""

from collections.abc import Sequence
from datetime import UTC, datetime
import json
from pathlib import Path
from typing import Any

from core.constants import LLM_EVALUATION_BATCH_SIZE, SCORE_MAX, SCORE_MIN
from core.exceptions import QuestionnaireError
from core.llm.pipeline import parse_score_items, verify_quote_in_payload
from core.llm.prompts import INSTRUCTION
from core.llm.router import generate_llm_response
from core.scoring.type_code import DISC_LETTERS, ENNEAGRAM_NUMBERS, RIASEC_LETTERS

BANKS_DIR = Path(__file__).resolve().parent.parent / "banks"
ENNEAGRAM_TYPE_COUNT = 9


def _bank_files() -> list[Path]:
    return sorted(BANKS_DIR.glob("*.json"))


def load_bank(slug: str) -> dict[str, Any]:
    """Load one instrument JSON document directly from banks/ by framework slug."""
    cleaned = slug.strip()
    for path in _bank_files():
        document = json.loads(path.read_text(encoding="utf-8"))
        framework = document.get("framework") or {}
        if framework.get("slug") == cleaned:
            return document
    raise QuestionnaireError(f"unknown instrument bank '{slug}'")


def list_available_banks() -> list[dict[str, Any]]:
    """Return catalog metadata for every instrument bank shipped in banks/."""
    catalog: list[dict[str, Any]] = []
    for path in _bank_files():
        document = json.loads(path.read_text(encoding="utf-8"))
        framework = document["framework"]
        traits = document["traits"]
        items = document["items"]
        catalog.append(
            {
                "slug": framework["slug"],
                "name": framework["name"],
                "description": framework.get("description", ""),
                "citation": framework.get("citation", ""),
                "source_url": framework.get("source_url", ""),
                "trait_count": len(traits),
                "item_count": len(items),
                "traits": traits,
            }
        )
    return catalog


def _score_value(item: dict[str, Any], raw_score: int) -> int:
    low = int(item.get("min_score", SCORE_MIN))
    high = int(item.get("max_score", SCORE_MAX))
    if item.get("reverse_scored", False):
        return low + high - raw_score
    return raw_score


def _dichotomy_type(
    traits: list[dict[str, Any]],
    items: list[dict[str, Any]],
    trait_scores: dict[str, dict[str, Any]],
) -> tuple[str | None, bool, dict[str, str | None]]:
    declared = bool(traits) and all(
        trait.get("high_label") and trait.get("low_label") for trait in traits
    )
    if not declared or not items:
        return None, False, {}

    low = min(int(item.get("min_score", SCORE_MIN)) for item in items)
    high = max(int(item.get("max_score", SCORE_MAX)) for item in items)
    midpoint = (low + high) / 2

    labels: dict[str, str | None] = {}
    letters: list[str | None] = []
    for trait in traits:
        avg = trait_scores[trait["slug"]]["average"]
        if avg is None:
            labels[trait["slug"]] = None
            letters.append(None)
        else:
            side = trait["high_label"] if avg > midpoint else trait["low_label"]
            labels[trait["slug"]] = side
            letters.append(side)

    if any(letter is None for letter in letters):
        return None, True, labels
    return "".join(letter for letter in letters if letter), True, labels


def _enneagram_summary(ranked: list[tuple[dict[str, Any], float]]) -> str | None:
    by_num = {
        ENNEAGRAM_NUMBERS[t["slug"]]: avg
        for t, avg in ranked
        if t["slug"] in ENNEAGRAM_NUMBERS
    }
    if not by_num:
        return None
    primary = max(by_num, key=lambda n: (by_num[n], -n))
    left = ENNEAGRAM_TYPE_COUNT if primary == 1 else primary - 1
    right = 1 if primary == ENNEAGRAM_TYPE_COUNT else primary + 1
    wings = [(w, by_num[w]) for w in (left, right) if w in by_num]
    if not wings:
        return str(primary)
    best_wing = max(wings, key=lambda pair: (pair[1], -pair[0]))[0]
    return f"{primary}w{best_wing}"


_BANK_SUMMARY_HANDLERS = {
    "riasec-48": lambda r: (
        "".join(
            RIASEC_LETTERS[t["slug"]] for t, _ in r[:3] if t["slug"] in RIASEC_LETTERS
        )
        or None
    ),
    "disc-24": lambda r: (
        "".join(DISC_LETTERS[t["slug"]] for t, _ in r[:2] if t["slug"] in DISC_LETTERS)
        or None
    ),
    "four-temperaments-24": lambda r: "-".join(t["name"] for t, _ in r[:2]) or None,
    "enneagram-36": _enneagram_summary,
}


def _ranked_summary(
    slug: str,
    traits: list[dict[str, Any]],
    trait_scores: dict[str, dict[str, Any]],
) -> str | None:
    handler = _BANK_SUMMARY_HANDLERS.get(slug)
    if handler is None:
        return None
    ranked: list[tuple[dict[str, Any], float]] = []
    for trait in traits:
        avg = trait_scores[trait["slug"]]["average"]
        if isinstance(avg, int | float):
            ranked.append((trait, float(avg)))
    ranked.sort(key=lambda pair: (-pair[1], traits.index(pair[0])))
    return handler(ranked) if ranked else None


def _aggregate_bank_scores(
    document: dict[str, Any],
    answers: dict[str, int | None],
    evidence_map: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    framework = document["framework"]
    traits = document["traits"]
    items = document["items"]
    evidence_lookup = evidence_map or {}

    totals: dict[str, int] = {}
    counts: dict[str, int] = {}
    abstained: dict[str, int] = {}
    total_items: dict[str, int] = {}
    evidence_by_trait: dict[str, list[dict[str, Any]]] = {}

    for item in items:
        trait_slug = item["trait"]
        total_items[trait_slug] = total_items.get(trait_slug, 0) + 1
        item_id = item["id"]
        if item_id not in answers:
            continue
        raw_score = answers[item_id]
        if raw_score is None:
            abstained[trait_slug] = abstained.get(trait_slug, 0) + 1
            continue
        totals[trait_slug] = totals.get(trait_slug, 0) + _score_value(item, raw_score)
        counts[trait_slug] = counts.get(trait_slug, 0) + 1
        ev = evidence_lookup.get(item_id)
        if ev and ev.get("quote"):
            evidence_by_trait.setdefault(trait_slug, []).append(ev)

    trait_scores: dict[str, dict[str, Any]] = {}
    for trait in traits:
        slug = trait["slug"]
        answered = counts.get(slug, 0)
        declared_count = total_items.get(slug, 0)
        trait_scores[slug] = {
            "name": trait["name"],
            "description": trait.get("description", ""),
            "average": round(totals[slug] / answered, 2) if answered else None,
            "answers": answered,
            "total_items": declared_count,
            "abstained": abstained.get(slug, 0),
            "coverage": round(answered / declared_count, 2) if declared_count else 0.0,
            "evidence": evidence_by_trait.get(slug, []),
        }

    code, type_declared, labels = _dichotomy_type(traits, items, trait_scores)
    for slug, side in labels.items():
        if side:
            trait_scores[slug]["label"] = side

    summary_code = code or _ranked_summary(framework["slug"], traits, trait_scores)
    return {
        "slug": framework["slug"],
        "name": framework["name"],
        "description": framework.get("description", ""),
        "citation": framework.get("citation", ""),
        "source_url": framework.get("source_url", ""),
        "is_active": True,
        "evaluated": True,
        "type": code,
        "summary_code": summary_code,
        "type_declared": type_declared,
        "traits": trait_scores,
    }


def score_quiz_submission(
    slug: str,
    answers: dict[str, int],
) -> dict[str, Any]:
    """Score a consented in-memory self-report quiz submission with zero API calls."""
    document = load_bank(slug)
    items_by_id = {item["id"]: item for item in document["items"]}
    validated: dict[str, int | None] = {}

    for item_id, raw_score in answers.items():
        if item_id not in items_by_id:
            raise QuestionnaireError(f"unknown item id '{item_id}' for {slug}")
        if isinstance(raw_score, bool) or not isinstance(raw_score, int):
            raise QuestionnaireError(f"score for {item_id} must be an integer")
        item = items_by_id[item_id]
        low = int(item.get("min_score", SCORE_MIN))
        high = int(item.get("max_score", SCORE_MAX))
        if not low <= raw_score <= high:
            raise QuestionnaireError(
                f"score for {item_id} must be between {low} and {high}"
            )
        validated[item_id] = raw_score

    if not validated:
        raise QuestionnaireError("at least one item answer is required")

    instrument = _aggregate_bank_scores(document, validated)
    return {
        "mode": "self_quiz",
        "generated_at": datetime.now(UTC).isoformat(),
        "disclaimer": (
            "Self-report questionnaire scores reflect your own responses on "
            "published psychometric items. They are for personal reflection and "
            "research, not clinical diagnosis."
        ),
        "target": {
            "id": 0,
            "username": "Self-Assessment",
            "status": "completed",
            "attempts": 1,
            "last_error": "",
            "created_at": datetime.now(UTC).isoformat(),
        },
        "instruments": [instrument],
        "accounts": [],
        "account_tree": [],
    }


def _build_bank_prompt(
    framework_name: str,
    batch: Sequence[dict[str, Any]],
) -> str:
    lines = [
        f"- {item['id']} ({item.get('min_score', SCORE_MIN)}-"
        f"{item.get('max_score', SCORE_MAX)}): {item['text']}"
        for item in batch
    ]
    return "\n".join(
        [INSTRUCTION, "", f"Instrument: {framework_name}", "Items:", *lines]
    )


async def evaluate_own_writing(
    text: str,
    *,
    slugs: Sequence[str],
    consent: bool,
) -> dict[str, Any]:
    """Ephemerally evaluate consented user-provided writing in memory."""
    if not consent:
        raise QuestionnaireError(
            "explicit consent is required before sending text to an LLM provider"
        )
    cleaned_text = text.strip()
    if not cleaned_text:
        raise QuestionnaireError("writing sample cannot be empty")
    if not slugs:
        raise QuestionnaireError("at least one instrument slug is required")

    instruments: list[dict[str, Any]] = []
    for slug in slugs:
        document = load_bank(slug)
        items = document["items"]
        framework_name = document["framework"]["name"]
        answers: dict[str, int | None] = {}
        evidence_map: dict[str, dict[str, Any]] = {}

        for start in range(0, len(items), LLM_EVALUATION_BATCH_SIZE):
            batch = items[start : start + LLM_EVALUATION_BATCH_SIZE]
            prompt = _build_bank_prompt(framework_name, batch)
            raw = await generate_llm_response(prompt, cleaned_text)
            parsed = parse_score_items(raw)
            batch_ids = {item["id"] for item in batch}
            for entry in parsed:
                item_id = entry["id"]
                if item_id not in batch_ids:
                    continue
                answers[item_id] = entry["score"]
                quote = entry.get("quote", "")
                if quote:
                    evidence_map[item_id] = {
                        "question_id": item_id,
                        "quote": quote,
                        "platform": entry.get("platform", "self-text") or "self-text",
                        "verified": verify_quote_in_payload(quote, cleaned_text),
                    }

        instruments.append(_aggregate_bank_scores(document, answers, evidence_map))

    now = datetime.now(UTC).isoformat()
    return {
        "mode": "ephemeral_writing",
        "ephemeral": True,
        "generated_at": now,
        "disclaimer": (
            "Text-inferred personality scores are exploratory approximations from "
            "writing style and content, not clinical diagnoses. Your text was "
            "evaluated in memory and was not stored."
        ),
        "target": {
            "id": 0,
            "username": "Own-Writing Analysis (Ephemeral)",
            "status": "completed",
            "attempts": 1,
            "last_error": "",
            "created_at": now,
        },
        "instruments": instruments,
        "accounts": [],
        "account_tree": [],
    }


def build_sample_report() -> dict[str, Any]:
    """Return a rich, deterministic demonstration report for zero-setup exploration."""
    now = "2026-12-01T12:00:00+00:00"
    sample_accounts = [
        {
            "id": 1,
            "platform": "github",
            "username": "elena_systems",
            "display_name": "Elena Rostova",
            "url": "https://github.com/elena_systems",
            "depth": 0,
            "discovered_via": "seed",
            "parent_id": None,
            "confidence": 0.9,
            "signals": [
                "existence_proven",
                "handle_matches_seed",
                "display_name_matches_known",
                "bio_links_to_confirmed",
            ],
        },
        {
            "id": 2,
            "platform": "dev.to",
            "username": "elena_systems",
            "display_name": "Elena Rostova",
            "url": "https://dev.to/elena_systems",
            "depth": 0,
            "discovered_via": "seed",
            "parent_id": None,
            "confidence": 0.7,
            "signals": [
                "existence_proven",
                "handle_matches_seed",
                "display_name_matches_known",
            ],
        },
        {
            "id": 3,
            "platform": "substack",
            "username": "fieldnotes_elena",
            "display_name": "Elena Rostova",
            "url": "https://fieldnotes_elena.substack.com",
            "depth": 1,
            "discovered_via": "bio_url",
            "parent_id": 1,
            "confidence": 0.6,
            "signals": [
                "existence_proven",
                "display_name_matches_known",
                "bio_links_to_confirmed",
                "probed_from_confirmed_bio",
            ],
        },
    ]
    tree = [
        {
            **sample_accounts[0],
            "children": [{**sample_accounts[2], "children": []}],
        },
        {
            **sample_accounts[1],
            "children": [],
        },
    ]

    return {
        "mode": "sample",
        "generated_at": now,
        "disclaimer": (
            "Sample demonstration report illustrating PersonaliTree's multi-instrument "
            "scoring, coverage metrics, verbatim evidence quotes, and parent-child "
            "identity discovery tree."
        ),
        "target": {
            "id": 0,
            "username": "elena_systems (Sample Profile)",
            "status": "completed",
            "attempts": 1,
            "last_error": "",
            "created_at": now,
            "snapshots_count": 3,
        },
        "instruments": [
            {
                "slug": "mini-ipip6-24",
                "name": "Mini-IPIP6 Big Six Markers (24 items)",
                "citation": (
                    "Milojev et al. (2013). Journal of Research in Personality."
                ),
                "source_url": "https://ipip.ori.org/MiniIPIP6Key.htm",
                "is_active": True,
                "evaluated": True,
                "type": None,
                "summary_code": None,
                "type_declared": False,
                "traits": {
                    "extraversion": {
                        "name": "Extraversion",
                        "average": 2.4,
                        "answers": 4,
                        "total_items": 4,
                        "abstained": 0,
                        "coverage": 1.0,
                        "evidence": [
                            {
                                "question_id": "M4",
                                "quote": (
                                    "I do my best architecture work in quiet "
                                    "four-hour blocks."
                                ),
                                "platform": "substack",
                                "verified": True,
                            }
                        ],
                    },
                    "agreeableness": {
                        "name": "Agreeableness",
                        "average": 3.85,
                        "answers": 4,
                        "total_items": 4,
                        "abstained": 0,
                        "coverage": 1.0,
                        "evidence": [
                            {
                                "question_id": "M5",
                                "quote": (
                                    "Good code reviews protect the contributor's "
                                    "curiosity, not just the diff."
                                ),
                                "platform": "dev.to",
                                "verified": True,
                            }
                        ],
                    },
                    "conscientiousness": {
                        "name": "Conscientiousness",
                        "average": 4.5,
                        "answers": 4,
                        "total_items": 4,
                        "abstained": 0,
                        "coverage": 1.0,
                        "evidence": [
                            {
                                "question_id": "M10",
                                "quote": (
                                    "Every release has a reproducible checklist "
                                    "and rollback drill."
                                ),
                                "platform": "github",
                                "verified": True,
                            }
                        ],
                    },
                    "neuroticism": {
                        "name": "Neuroticism",
                        "average": 2.15,
                        "answers": 3,
                        "total_items": 4,
                        "abstained": 1,
                        "coverage": 0.75,
                        "evidence": [],
                    },
                    "openness": {
                        "name": "Openness to Experience",
                        "average": 4.75,
                        "answers": 4,
                        "total_items": 4,
                        "abstained": 0,
                        "coverage": 1.0,
                        "evidence": [
                            {
                                "question_id": "M17",
                                "quote": (
                                    "Comparing distributed consensus protocols "
                                    "to botanical root networks."
                                ),
                                "platform": "substack",
                                "verified": True,
                            }
                        ],
                    },
                    "honesty-humility": {
                        "name": "Honesty-Humility",
                        "average": 4.3,
                        "answers": 3,
                        "total_items": 4,
                        "abstained": 1,
                        "coverage": 0.75,
                        "evidence": [
                            {
                                "question_id": "M21",
                                "quote": (
                                    "Credit belongs to the maintainers who kept "
                                    "the docs alive for six years."
                                ),
                                "platform": "github",
                                "verified": True,
                            }
                        ],
                    },
                },
            },
            {
                "slug": "oejts-1.2",
                "name": "Open Extended Jungian Type Scales 1.2",
                "citation": "Jorgenson, E. (2015). openpsychometrics.org/tests/OEJTS/",
                "source_url": "https://openpsychometrics.org/tests/OEJTS/development/OEJTS1.2.pdf",
                "is_active": True,
                "evaluated": True,
                "type": "INTJ",
                "summary_code": "INTJ",
                "type_declared": True,
                "traits": {
                    "ie": {
                        "name": "Extroversion",
                        "average": 2.1,
                        "answers": 7,
                        "total_items": 8,
                        "abstained": 1,
                        "coverage": 0.88,
                        "label": "I",
                        "evidence": [],
                    },
                    "sn": {
                        "name": "Intuition",
                        "average": 4.4,
                        "answers": 8,
                        "total_items": 8,
                        "abstained": 0,
                        "coverage": 1.0,
                        "label": "N",
                        "evidence": [],
                    },
                    "ft": {
                        "name": "Thinking",
                        "average": 4.1,
                        "answers": 7,
                        "total_items": 8,
                        "abstained": 1,
                        "coverage": 0.88,
                        "label": "T",
                        "evidence": [],
                    },
                    "jp": {
                        "name": "Perceiving",
                        "average": 2.0,
                        "answers": 8,
                        "total_items": 8,
                        "abstained": 0,
                        "coverage": 1.0,
                        "label": "J",
                        "evidence": [],
                    },
                },
            },
            {
                "slug": "riasec-48",
                "name": "Holland Codes RIASEC Interest Markers (48 items)",
                "citation": (
                    "Armstrong, Allison, & Rounds (2008). "
                    "Journal of Vocational Behavior."
                ),
                "source_url": "https://openpsychometrics.org/tests/RIASEC/",
                "is_active": True,
                "evaluated": True,
                "type": None,
                "summary_code": "IRC",
                "type_declared": False,
                "traits": {
                    "realistic": {
                        "name": "Realistic",
                        "average": 4.1,
                        "answers": 7,
                        "total_items": 8,
                        "abstained": 1,
                        "coverage": 0.88,
                        "evidence": [],
                    },
                    "investigative": {
                        "name": "Investigative",
                        "average": 4.8,
                        "answers": 8,
                        "total_items": 8,
                        "abstained": 0,
                        "coverage": 1.0,
                        "evidence": [],
                    },
                    "artistic": {
                        "name": "Artistic",
                        "average": 3.5,
                        "answers": 6,
                        "total_items": 8,
                        "abstained": 2,
                        "coverage": 0.75,
                        "evidence": [],
                    },
                    "social": {
                        "name": "Social",
                        "average": 2.9,
                        "answers": 6,
                        "total_items": 8,
                        "abstained": 2,
                        "coverage": 0.75,
                        "evidence": [],
                    },
                    "enterprising": {
                        "name": "Enterprising",
                        "average": 2.4,
                        "answers": 5,
                        "total_items": 8,
                        "abstained": 3,
                        "coverage": 0.63,
                        "evidence": [],
                    },
                    "conventional": {
                        "name": "Conventional",
                        "average": 3.9,
                        "answers": 7,
                        "total_items": 8,
                        "abstained": 1,
                        "coverage": 0.88,
                        "evidence": [],
                    },
                },
            },
        ],
        "accounts": sample_accounts,
        "account_tree": tree,
    }
