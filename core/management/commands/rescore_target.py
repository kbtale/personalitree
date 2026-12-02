"""Re-run LLM evaluation on existing scrapes without re-scraping."""

import asyncio
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from core.exceptions import PersonaliTreeError
from core.llm.pipeline import run_evaluation_pipeline
from core.models import Target


class Command(BaseCommand):
    help = "Re-evaluate a target from its stored scrapes without re-scraping."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("target_id", type=int)

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            target = Target.objects.fetch(options["target_id"])
            asyncio.run(run_evaluation_pipeline(target.pk))
        except PersonaliTreeError as exc:
            raise CommandError(str(exc)) from exc

        target.refresh_from_db()
        self.stdout.write(
            f"Rescored target {target.pk} ({target.seed_username}): {target.status}"
        )
