"""Prompts sent to the configured LLM provider."""

from collections.abc import Sequence

from core.models import Framework, Question

INSTRUCTION = (
    "Answer the following personality test items as the person described by the "
    "profile text. Score each item on its given scale only when the text provides "
    "relevant evidence; otherwise return null for score instead of guessing. "
    "Answer with ONLY a JSON array of objects shaped like "
    '{"id": "<item id>", "score": <integer or null>, '
    '"quote": "<short verbatim quote from the text or empty string>", '
    '"platform": "<source platform label or empty string>"}.'
)


def build_evaluation_prompt(
    framework: Framework,
    questions: Sequence[Question],
) -> str:
    """Render one instrument into an evaluation prompt."""
    items = [
        f"- {question.question_id} ({question.min_score}-{question.max_score}): "
        f"{question.text}"
        for question in questions
    ]
    return "\n".join(
        [INSTRUCTION, "", f"Instrument: {framework.name}", "Items:", *items]
    )
