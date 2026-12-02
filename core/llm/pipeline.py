"""
Orchestrates the flow from truncated text to LLM evaluation and final scoring.
"""

import asyncio
from collections.abc import Sequence
import json
import logging
import re
from typing import NotRequired, TypedDict

from core.constants import LLM_EVALUATION_BATCH_SIZE
from core.exceptions import (
    EmptyPayloadError,
    LLMError,
    LLMResponseError,
    QuestionnaireError,
)
from core.llm.prompts import build_evaluation_prompt
from core.llm.router import generate_llm_response
from core.models import Framework, Question, QuestionnaireResponse, Target
from core.scoring.engine import calculate_framework_scores
from core.scraper.truncation import prepare_llm_payload

logger = logging.getLogger(__name__)


class ScoreItem(TypedDict):
    """A single questionnaire answer returned by the LLM."""

    id: str
    score: int | None
    quote: NotRequired[str]
    platform: NotRequired[str]


class Answer(TypedDict):
    """An answer matched to a stored question and ready to persist."""

    question: Question
    score: int | None
    quote: NotRequired[str]
    platform: NotRequired[str]
    evidence_verified: NotRequired[bool]


FENCED_BLOCK_PATTERN = re.compile(
    r"```(?:json)?\s*(.*?)\s*```",
    re.DOTALL | re.IGNORECASE,
)

WHITESPACE_PATTERN = re.compile(r"\s+")
MIN_QUOTE_LENGTH = 4


def _extract_json_text(raw_response: str) -> str:
    """Strip markdown code fences if the model wrapped its JSON output."""
    text = raw_response.strip()
    match = FENCED_BLOCK_PATTERN.search(text)
    if match:
        return match.group(1).strip()
    return text


def verify_quote_in_payload(quote: str, payload: str) -> bool:
    """Return True when a non-empty quote appears verbatim in the input text."""
    cleaned_quote = WHITESPACE_PATTERN.sub(" ", quote.strip()).lower()
    if len(cleaned_quote) < MIN_QUOTE_LENGTH:
        return False
    cleaned_payload = WHITESPACE_PATTERN.sub(" ", payload).lower()
    return cleaned_quote in cleaned_payload


def _parse_optional_str(value: object, field: str) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise LLMResponseError(f"score entry {field} must be a string")
    return value.strip()


def parse_score_items(raw_response: str) -> list[ScoreItem]:
    """Parse the JSON array returned by the LLM into validated score items."""
    try:
        payload = json.loads(_extract_json_text(raw_response))
    except json.JSONDecodeError as exc:
        raise LLMResponseError("response is not valid JSON") from exc

    if not isinstance(payload, list):
        raise LLMResponseError("response is not a JSON array")

    items: list[ScoreItem] = []
    for entry in payload:
        if not isinstance(entry, dict):
            raise LLMResponseError("score entry is not an object")
        question_id = entry.get("id")
        if not isinstance(question_id, str) or "score" not in entry:
            raise LLMResponseError(
                "score entry needs a string id and integer or null score"
            )
        score = entry.get("score")
        if score is not None and (
            isinstance(score, bool) or not isinstance(score, int)
        ):
            raise LLMResponseError(
                "score entry needs a string id and integer or null score"
            )
        item: ScoreItem = {"id": question_id, "score": score}
        quote = _parse_optional_str(entry.get("quote"), "quote")
        platform = _parse_optional_str(entry.get("platform"), "platform")
        if quote:
            item["quote"] = quote
        if platform:
            item["platform"] = platform
        items.append(item)
    return items


def validate_score_items(
    items: list[ScoreItem],
    questions: Sequence[Question],
    *,
    payload: str = "",
) -> list[Answer]:
    """Match score items to the bank, rejecting unknown or incomplete answers."""
    bank = {question.question_id: question for question in questions}
    answers: list[Answer] = []
    answered: set[str] = set()

    for item in items:
        question_id = item["id"]
        if question_id in answered:
            raise LLMResponseError(f"duplicate answer for {question_id}")
        question = bank.get(question_id)
        if question is None:
            raise LLMResponseError(f"unknown question id {question_id}")
        score = item["score"]
        if score is not None and not question.min_score <= score <= question.max_score:
            raise LLMResponseError(
                f"score for {question_id} is outside {question.min_score}"
                f"-{question.max_score}"
            )
        answered.add(question_id)
        answer: Answer = {"question": question, "score": score}
        quote = item.get("quote", "")
        platform = item.get("platform", "")
        if quote:
            answer["quote"] = quote
            answer["evidence_verified"] = (
                verify_quote_in_payload(quote, payload) if payload else False
            )
        if platform:
            answer["platform"] = platform
        answers.append(answer)

    missing = sorted(set(bank) - answered)
    if missing:
        raise LLMResponseError(f"missing answers for {', '.join(missing)}")
    return answers


def load_frameworks(slugs: Sequence[str] | None = None) -> list[Framework]:
    """Return active instruments (or specific slugs), failing when none match."""
    if slugs:
        requested = [slug.strip() for slug in slugs if slug.strip()]
        frameworks = list(Framework.objects.filter(slug__in=requested).order_by("slug"))
        found = {framework.slug for framework in frameworks}
        missing = sorted(set(requested) - found)
        if missing:
            raise QuestionnaireError(f"unknown instrument(s): {', '.join(missing)}")
        return frameworks

    frameworks = list(Framework.objects.filter(is_active=True).order_by("slug"))
    if not frameworks:
        raise QuestionnaireError("no active instrument; run load_questionnaire first")
    return frameworks


def load_questions(framework: Framework) -> list[Question]:
    """Return the ordered items of one instrument, failing when it has none."""
    questions = list(framework.questions.order_by("question_id"))
    if not questions:
        raise QuestionnaireError(f"{framework.slug} has no items loaded")
    return questions


def _chunk_questions(
    questions: Sequence[Question],
    batch_size: int = LLM_EVALUATION_BATCH_SIZE,
) -> list[list[Question]]:
    return [
        list(questions[index : index + batch_size])
        for index in range(0, len(questions), batch_size)
    ]


async def run_evaluation_pipeline(
    target_id: int,
    *,
    framework_slugs: Sequence[str] | None = None,
) -> None:
    target = await asyncio.to_thread(Target.objects.fetch, target_id)

    payload = await asyncio.to_thread(prepare_llm_payload, target_id)
    if not payload:
        raise EmptyPayloadError(f"no scraped content available for target {target_id}")

    frameworks = await asyncio.to_thread(load_frameworks, framework_slugs)
    await asyncio.to_thread(_mark_evaluating, target)

    try:
        for framework in frameworks:
            await evaluate_framework(target, framework, payload)
        await asyncio.to_thread(_mark_completed, target)
        logger.info("Evaluation pipeline complete for %s", target.seed_username)
    except LLMError:
        logger.exception("Evaluation failed for target %d", target_id)
        raise


async def evaluate_framework(
    target: Target,
    framework: Framework,
    payload: str,
) -> None:
    """Ask the provider about one instrument, then store its answers and scores."""
    questions = await asyncio.to_thread(load_questions, framework)
    batches = _chunk_questions(questions)
    all_answers: list[Answer] = []

    try:
        for batch in batches:
            prompt = build_evaluation_prompt(framework, batch)
            response_text = await generate_llm_response(prompt, payload)
            items = parse_score_items(response_text)
            all_answers.extend(validate_score_items(items, batch, payload=payload))
    except LLMError as exc:
        raise _named(exc, framework) from exc

    await asyncio.to_thread(_store_scores, target, all_answers)
    await asyncio.to_thread(calculate_framework_scores, target, framework)


def _named(error: LLMError, framework: Framework) -> LLMError:
    """Prefix an error with the instrument it came from."""
    return type(error)(f"{framework.slug}: {error}")


def _store_scores(target: Target, answers: list[Answer]) -> None:
    for answer in answers:
        QuestionnaireResponse.objects.update_or_create(
            target=target,
            question=answer["question"],
            defaults={
                "score": answer["score"],
                "evidence_quote": answer.get("quote", ""),
                "evidence_platform": answer.get("platform", ""),
                "evidence_verified": answer.get("evidence_verified", False),
            },
        )


def _mark_evaluating(target: Target) -> None:
    target.status = Target.Status.EVALUATING
    target.save(update_fields=["status"])


def _mark_completed(target: Target) -> None:
    target.status = Target.Status.COMPLETED
    target.save(update_fields=["status"])
