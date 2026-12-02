from datetime import timedelta
import logging

from django.utils import timezone

from core.constants import CHARS_PER_TOKEN_ESTIMATE, ConfigKey
from core.models import RawScrape
from core.utils.config import get_config

logger = logging.getLogger(__name__)

SEPARATOR = "\n\n---\n\n"


def _format_chunk(scrape: RawScrape) -> str:
    label = (
        f"{scrape.platform_name}/{scrape.username}"
        if scrape.username
        else scrape.platform_name
    )
    return f"[{label}]\n{scrape.raw_text_dump.strip()}"


def _fit_balanced(chunks: list[str], char_limit: int) -> str:
    """Allocate char_limit across chunks so no single platform starves others."""
    full = SEPARATOR.join(chunks)
    if len(full) <= char_limit:
        return full
    if len(chunks) == 1:
        return full[:char_limit]

    available = max(char_limit - len(SEPARATOR) * (len(chunks) - 1), 0)
    if available <= 0:
        return full[:char_limit]

    budgets = [len(chunk) for chunk in chunks]
    remaining = available
    active = set(range(len(chunks)))
    allocated = [0] * len(chunks)

    while active and remaining > 0:
        share = max(remaining // len(active), 1)
        next_active: set[int] = set()
        spent = 0
        for index in sorted(active):
            need = budgets[index] - allocated[index]
            take = min(need, share, remaining - spent)
            allocated[index] += take
            spent += take
            if allocated[index] < budgets[index]:
                next_active.add(index)
        if spent == 0:
            break
        remaining -= spent
        active = next_active

    trimmed = [chunk[: allocated[index]] for index, chunk in enumerate(chunks)]
    return SEPARATOR.join(trimmed)[:char_limit]


def prepare_llm_payload(target_id: int) -> str:
    """
    Aggregate, filter, and balance-truncate all RawScrape text for a target.
    Returns a single string ready for the LLM prompt.
    """
    max_posts = int(get_config(ConfigKey.MAX_SCRAPE_POSTS, "100"))
    timeframe_months = int(get_config(ConfigKey.SCRAPE_TIMEFRAME_MONTHS, "12"))
    max_tokens = int(get_config(ConfigKey.MAX_LLM_TOKENS, "8000"))

    cutoff = timezone.now() - timedelta(days=timeframe_months * 30)

    scrapes = list(
        RawScrape.objects.filter(target_id=target_id, scraped_at__gte=cutoff)
        .select_related("account")
        .order_by("-scraped_at")[:max_posts]
    )
    scrapes.sort(
        key=lambda item: (
            -(item.account.confidence if item.account else 0.0),
            -item.scraped_at.timestamp(),
        )
    )

    chunks = [
        _format_chunk(scrape) for scrape in scrapes if scrape.raw_text_dump.strip()
    ]
    char_limit = max_tokens * CHARS_PER_TOKEN_ESTIMATE
    raw_len = len(SEPARATOR.join(chunks))
    payload = _fit_balanced(chunks, char_limit)

    estimated_tokens = raw_len // CHARS_PER_TOKEN_ESTIMATE
    if estimated_tokens > max_tokens:
        logger.info(
            "Payload balanced from ~%d to ~%d tokens across %d scrape(s) "
            "for target_id=%d",
            estimated_tokens,
            max_tokens,
            len(chunks),
            target_id,
        )

    logger.info(
        "Payload prepared for target_id=%d: %d scrapes, ~%d tokens",
        target_id,
        len(chunks),
        len(payload) // CHARS_PER_TOKEN_ESTIMATE,
    )

    return payload
