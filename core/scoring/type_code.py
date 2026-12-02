"""Reads type letters and top-N profile codes from an instrument's trait scores."""

from typing import Any

from core.models import Framework, Trait

RIASEC_LETTERS: dict[str, str] = {
    "realistic": "R",
    "investigative": "I",
    "artistic": "A",
    "social": "S",
    "enterprising": "E",
    "conventional": "C",
}

DISC_LETTERS: dict[str, str] = {
    "dominance": "D",
    "influence": "I",
    "steadiness": "S",
    "conscientiousness": "C",
}

ENNEAGRAM_NUMBERS: dict[str, int] = {f"type-{n}": n for n in range(1, 10)}
ENNEAGRAM_TYPE_COUNT = 9


def scale_midpoint(framework: Framework) -> float | None:
    """The middle of the scale the framework's items declare, or None without items."""
    ranges = list(framework.questions.values_list("min_score", "max_score"))
    if not ranges:
        return None
    return (min(low for low, _ in ranges) + max(high for _, high in ranges)) / 2


def letter(trait: Trait, average: float | None, midpoint: float) -> str | None:
    """The side a trait's average lands on, or None when the trait cannot be read."""
    if average is None or not trait.high_label or not trait.low_label:
        return None
    return trait.high_label if average > midpoint else trait.low_label


def type_code(framework: Framework, score_data: dict[str, Any]) -> str | None:
    """Every trait's letter joined in order, or None when any trait is unreadable."""
    traits = list(framework.traits.all())
    midpoint = scale_midpoint(framework)
    if not traits or midpoint is None:
        return None

    letters = [
        letter(trait, (score_data.get(trait.slug) or {}).get("average"), midpoint)
        for trait in traits
    ]
    if any(value is None for value in letters):
        return None
    return "".join(value for value in letters if value is not None)


def _ranked_traits(
    traits: list[Trait],
    score_data: dict[str, Any],
) -> list[tuple[Trait, float]]:
    scored: list[tuple[Trait, float]] = []
    for trait in traits:
        average = (score_data.get(trait.slug) or {}).get("average")
        if isinstance(average, int | float):
            scored.append((trait, float(average)))
    scored.sort(key=lambda pair: (-pair[1], pair[0].position, pair[0].slug))
    return scored


def _enneagram_code(ranked: list[tuple[Trait, float]]) -> str | None:
    scores_by_num = {
        ENNEAGRAM_NUMBERS[trait.slug]: avg
        for trait, avg in ranked
        if trait.slug in ENNEAGRAM_NUMBERS
    }
    if not scores_by_num:
        return None
    primary = max(scores_by_num, key=lambda num: (scores_by_num[num], -num))
    left_wing = ENNEAGRAM_TYPE_COUNT if primary == 1 else primary - 1
    right_wing = 1 if primary == ENNEAGRAM_TYPE_COUNT else primary + 1
    wing_candidates = [
        (wing, scores_by_num[wing])
        for wing in (left_wing, right_wing)
        if wing in scores_by_num
    ]
    if not wing_candidates:
        return str(primary)
    best_wing = max(wing_candidates, key=lambda pair: (pair[1], -pair[0]))[0]
    return f"{primary}w{best_wing}"


def _riasec_code(ranked: list[tuple[Trait, float]]) -> str | None:
    letters = [
        RIASEC_LETTERS[trait.slug]
        for trait, _ in ranked[:3]
        if trait.slug in RIASEC_LETTERS
    ]
    return "".join(letters) if letters else None


def _disc_code(ranked: list[tuple[Trait, float]]) -> str | None:
    letters = [
        DISC_LETTERS[trait.slug]
        for trait, _ in ranked[:2]
        if trait.slug in DISC_LETTERS
    ]
    return "".join(letters) if letters else None


def _temperaments_code(ranked: list[tuple[Trait, float]]) -> str | None:
    return "-".join(trait.name for trait, _ in ranked[:2]) or None


_SUMMARY_HANDLERS = {
    "riasec-48": _riasec_code,
    "enneagram-36": _enneagram_code,
    "disc-24": _disc_code,
    "four-temperaments-24": _temperaments_code,
}


def profile_summary(framework: Framework, score_data: dict[str, Any]) -> str | None:
    """Derive a concise summary code for dichotomous or ranked instruments."""
    dichotomy = type_code(framework, score_data)
    if dichotomy:
        return dichotomy

    handler = _SUMMARY_HANDLERS.get(framework.slug)
    if handler is None:
        return None

    ranked = _ranked_traits(list(framework.traits.all()), score_data)
    return handler(ranked) if ranked else None
