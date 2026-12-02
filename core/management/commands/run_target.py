"""Run one scrape attempt in the foreground, without the queue."""

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from core.constants import MAX_DISCOVERY_DEPTH
from core.exceptions import PersonaliTreeError
from core.models import Target
from core.scraper.platforms import select_platforms
from core.scraper.resolver import DiscoveryOptions
from core.scraper.tasks import run_target_inline


def _split_csv(value: str | None) -> list[str] | None:
    if not value:
        return None
    items = [part.strip() for part in value.split(",") if part.strip()]
    return items or None


class Command(BaseCommand):
    help = "Run one scrape attempt now, in this process."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("target_id", type=int)
        parser.add_argument(
            "--platforms",
            default=None,
            help="Comma-separated platform names to probe (e.g. github,reddit).",
        )
        parser.add_argument(
            "--categories",
            default=None,
            help="Comma-separated platform categories to probe.",
        )
        parser.add_argument(
            "--max-depth",
            type=int,
            default=MAX_DISCOVERY_DEPTH,
            help="Maximum bio/URL discovery hop depth.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Print the planned discovery scope without launching a browser.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            target = Target.objects.fetch(options["target_id"])
        except PersonaliTreeError as exc:
            raise CommandError(str(exc)) from exc

        platform_names = _split_csv(options["platforms"])
        platform_categories = _split_csv(options["categories"])
        max_depth = options["max_depth"]
        discovery_options = DiscoveryOptions(
            max_depth=max_depth,
            platform_names=platform_names,
            platform_categories=platform_categories,
        )

        if options["dry_run"]:
            selected = select_platforms(
                names=platform_names,
                categories=platform_categories,
            )
            names_text = ", ".join(platform["name"] for platform in selected) or "none"
            self.stdout.write(
                f"Dry run for target {target.pk} ({target.seed_username}): "
                f"{len(selected)} platform(s), max_depth={max_depth}"
            )
            self.stdout.write(f"Platforms: {names_text}")
            return

        self.stdout.write(f"Running target {target.pk} ({target.seed_username})")
        if (
            platform_names is None
            and platform_categories is None
            and max_depth == MAX_DISCOVERY_DEPTH
        ):
            run_target_inline(target.pk)
        else:
            run_target_inline(target.pk, discovery_options=discovery_options)

        target.refresh_from_db()
        self.stdout.write(
            f"Target {target.pk} is {target.status} after {target.attempts} attempt(s)"
        )
        if target.last_error:
            self.stderr.write(target.last_error)
