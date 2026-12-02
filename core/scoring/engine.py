"""
Aggregates questionnaire answers into per-trait instrument scores.
"""

import logging
from typing import Any

from core.exceptions import QuestionnaireError
from core.models import (
    Framework,
    ProfileResult,
    ProfileSnapshot,
    Question,
    QuestionnaireResponse,
    Target,
)

logger = logging.getLogger(__name__)


def calculate_framework_scores(target: Target, framework: Framework) -> None:
    """Average answers into per-trait scores with coverage and evidence quotes."""
    traits = list(framework.traits.all())
    if not traits:
        raise QuestionnaireError(f"{framework.slug} declares no traits to score")

    item_counts: dict[int, int] = {}
    for trait_id in framework.questions.values_list("trait_id", flat=True):
        item_counts[trait_id] = item_counts.get(trait_id, 0) + 1

    totals: dict[int, int] = {}
    counts: dict[int, int] = {}
    abstained: dict[int, int] = {}
    evidence_by_trait: dict[int, list[dict[str, Any]]] = {}

    responses = QuestionnaireResponse.objects.filter(
        target=target,
        question__framework=framework,
    ).select_related("question")

    for response in responses:
        trait_id = response.question.trait_id
        if response.score is None:
            abstained[trait_id] = abstained.get(trait_id, 0) + 1
            continue
        totals[trait_id] = totals.get(trait_id, 0) + _scored(
            response.question,
            response.score,
        )
        counts[trait_id] = counts.get(trait_id, 0) + 1
        if response.evidence_quote:
            evidence_by_trait.setdefault(trait_id, []).append(
                {
                    "question_id": response.question.question_id,
                    "quote": response.evidence_quote,
                    "platform": response.evidence_platform,
                    "verified": response.evidence_verified,
                }
            )

    score_data: dict[str, Any] = {}
    for trait in traits:
        answered_count = counts.get(trait.id, 0)
        total_items = item_counts.get(trait.id, 0)
        coverage = round(answered_count / total_items, 2) if total_items else 0.0
        score_data[trait.slug] = {
            "name": trait.name,
            "average": totals[trait.id] / answered_count if answered_count else None,
            "answers": answered_count,
            "total_items": total_items,
            "abstained": abstained.get(trait.id, 0),
            "coverage": coverage,
            "evidence": evidence_by_trait.get(trait.id, []),
        }

    ProfileResult.objects.update_or_create(
        target=target,
        framework=framework,
        defaults={"score_data": score_data},
    )
    ProfileSnapshot.objects.create(
        target=target,
        framework=framework,
        score_data=score_data,
    )
    logger.info(
        "Scored %s for %s from %d answers",
        framework.slug,
        target.seed_username,
        sum(counts.values()),
    )


def _scored(question: Question, score: int) -> int:
    """Return the answer, flipping it when the item is reverse scored."""
    if not question.reverse_scored:
        return score
    return question.min_score + question.max_score - score
