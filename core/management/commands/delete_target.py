"""Delete a target and all associated accounts, scrapes, and results."""

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from core.exceptions import PersonaliTreeError
from core.models import Target


class Command(BaseCommand):
    help = "Delete a target and its cascaded records."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("target_id", type=int)

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            target = Target.objects.fetch(options["target_id"])
        except PersonaliTreeError as exc:
            raise CommandError(str(exc)) from exc

        username = target.seed_username
        target_id = target.pk
        target.delete()
        self.stdout.write(f"Deleted target {target_id} ({username})")
