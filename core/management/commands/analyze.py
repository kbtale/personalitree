"""Single-command end-to-end username discovery, scraping, AI testing, and report."""

from collections.abc import Iterator
from contextlib import contextmanager
import json
import os
from pathlib import Path
from typing import Any

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError, CommandParser

from core.constants import MAX_DISCOVERY_DEPTH, ConfigKey, LLMProvider
from core.management.commands.report_target import build_payload, render_text
from core.models import Framework, Target
from core.reporting.html_report import render_html_report
from core.scraper.platforms import select_platforms
from core.scraper.resolver import DiscoveryOptions
from core.scraper.tasks import run_target_inline
from core.utils.config import get_config

BANKS_DIR = Path(__file__).resolve().parent.parent.parent.parent / "banks"

DEFAULT_STARTER_BANKS = (
    "mini-ipip6-24",
    "oejts-1.2",
    "riasec-48",
    "enneagram-36",
    "disc-24",
)

PROVIDER_MODEL_KEYS: dict[str, str] = {
    LLMProvider.OPENAI.value: ConfigKey.OPENAI_MODEL.value,
    LLMProvider.ANTHROPIC.value: ConfigKey.ANTHROPIC_MODEL.value,
    LLMProvider.GOOGLE.value: ConfigKey.GOOGLE_MODEL.value,
    LLMProvider.OPENROUTER.value: ConfigKey.OPENROUTER_MODEL.value,
    LLMProvider.OLLAMA.value: ConfigKey.OLLAMA_MODEL.value,
}


def _split_csv(value: str | None) -> list[str] | None:
    if not value:
        return None
    parts = [part.strip() for part in value.split(",") if part.strip()]
    return parts or None


def _bank_paths_by_slug() -> dict[str, Path]:
    mapping: dict[str, Path] = {}
    for path in sorted(BANKS_DIR.glob("*.json")):
        document = json.loads(path.read_text(encoding="utf-8"))
        slug = (document.get("framework") or {}).get("slug")
        if slug:
            mapping[slug] = path
    return mapping


def _resolve_requested_slugs(
    tests_csv: str | None,
    *,
    all_tests: bool,
    available: dict[str, Path],
) -> list[str]:
    if all_tests:
        return sorted(available)
    if tests_csv:
        slugs = _split_csv(tests_csv) or []
        unknown = sorted(set(slugs) - set(available))
        if unknown:
            raise CommandError(
                f"unknown test bank(s): {', '.join(unknown)}. "
                f"Available: {', '.join(sorted(available))}"
            )
        return slugs

    active = list(
        Framework.objects.filter(is_active=True)
        .order_by("slug")
        .values_list("slug", flat=True)
    )
    if active:
        return active
    return [slug for slug in DEFAULT_STARTER_BANKS if slug in available]


def _ensure_banks_loaded(slugs: list[str], available: dict[str, Path]) -> None:
    existing = set(
        Framework.objects.filter(slug__in=slugs).values_list("slug", flat=True)
    )
    for slug in slugs:
        if slug not in existing and slug in available:
            call_command("load_questionnaire", str(available[slug]), stdout=None)


@contextmanager
def _override_llm_env(
    provider: str | None,
    model: str | None,
) -> Iterator[None]:
    overrides: dict[str, str] = {}
    if provider:
        overrides[ConfigKey.LLM_PROVIDER.value] = provider.strip().lower()
    if model:
        active_provider = (
            provider or get_config(ConfigKey.LLM_PROVIDER, LLMProvider.OPENAI)
        ).lower()
        model_key = PROVIDER_MODEL_KEYS.get(active_provider)
        if not model_key:
            raise CommandError(f"unsupported provider '{active_provider}'")
        overrides[model_key] = model.strip()

    previous = {key: os.environ.get(key) for key in overrides}
    os.environ.update(overrides)
    try:
        yield
    finally:
        for key, old_value in previous.items():
            if old_value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = old_value


class Command(BaseCommand):
    help = "Run discovery, scraping, AI personality testing, and report in one command."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("username", help="Seed username to investigate.")
        parser.add_argument(
            "--tests",
            default=None,
            help="Comma-separated test slugs (e.g. mini-ipip6-24,oejts-1.2,riasec-48).",
        )
        parser.add_argument(
            "--all-tests",
            action="store_true",
            help="Auto-load and evaluate all 10 psychometric banks.",
        )
        parser.add_argument(
            "--platforms",
            default=None,
            help="Comma-separated platform names (e.g. github,dev.to,reddit).",
        )
        parser.add_argument(
            "--categories",
            default=None,
            help="Comma-separated platform categories (e.g. developer,social).",
        )
        parser.add_argument(
            "--max-depth",
            type=int,
            default=MAX_DISCOVERY_DEPTH,
            help="Maximum bio/URL discovery hop depth.",
        )
        parser.add_argument(
            "--provider",
            default=None,
            help="Override LLM provider for this run.",
        )
        parser.add_argument(
            "--model",
            default=None,
            help="Override LLM model for this run (e.g. gemini-4-neon).",
        )
        parser.add_argument(
            "--html",
            type=Path,
            default=None,
            help="Write a standalone HTML/PDF-printable report to this path.",
        )
        parser.add_argument(
            "--json",
            dest="json_out",
            type=Path,
            default=None,
            help="Write the full JSON report payload to this path.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Show planned platforms and tests without launching a browser.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        username = options["username"].strip()
        if not username:
            raise CommandError("a username is required")

        available = _bank_paths_by_slug()
        slugs = _resolve_requested_slugs(
            options["tests"],
            all_tests=options["all_tests"],
            available=available,
        )
        platform_names = _split_csv(options["platforms"])
        platform_categories = _split_csv(options["categories"])
        max_depth = options["max_depth"]

        if options["dry_run"]:
            selected = select_platforms(
                names=platform_names,
                categories=platform_categories,
            )
            self.stdout.write(
                f"Dry run for '{username}': {len(selected)} platform(s), "
                f"max_depth={max_depth}, {len(slugs)} test(s)"
            )
            self.stdout.write(f"Tests: {', '.join(slugs)}")
            self.stdout.write(
                f"Platforms: {', '.join(p['name'] for p in selected) or 'none'}"
            )
            return

        _ensure_banks_loaded(slugs, available)
        target = Target.objects.create(seed_username=username)
        discovery_options = DiscoveryOptions(
            max_depth=max_depth,
            platform_names=platform_names,
            platform_categories=platform_categories,
        )

        self.stdout.write(
            f"Analyzing '{username}' (target #{target.pk}) "
            f"across {len(slugs)} test(s)..."
        )
        with _override_llm_env(options["provider"], options["model"]):
            run_target_inline(
                target.pk,
                discovery_options=discovery_options,
                framework_slugs=slugs,
            )

        target.refresh_from_db()
        payload = build_payload(target)
        self.stdout.write(render_text(payload))

        if options["html"]:
            Path(options["html"]).write_text(
                render_html_report(payload), encoding="utf-8"
            )
            self.stdout.write(f"HTML report written to {options['html']}")
        if options["json_out"]:
            Path(options["json_out"]).write_text(
                json.dumps(payload, indent=2) + "\n", encoding="utf-8"
            )
            self.stdout.write(f"JSON report written to {options['json_out']}")
