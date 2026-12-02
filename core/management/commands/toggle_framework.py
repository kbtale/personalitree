"""Activate or deactivate a loaded psychometric instrument."""

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from core.models import Framework


class Command(BaseCommand):
    help = "Activate or deactivate a loaded framework by slug."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("slug")
        group = parser.add_mutually_exclusive_group(required=True)
        group.add_argument("--active", action="store_true")
        group.add_argument("--inactive", action="store_true")

    def handle(self, *args: Any, **options: Any) -> None:
        slug = options["slug"].strip()
        framework = Framework.objects.filter(slug=slug).first()
        if framework is None:
            raise CommandError(f"framework '{slug}' does not exist")

        framework.is_active = bool(options["active"])
        framework.save(update_fields=["is_active"])
        state = "active" if framework.is_active else "inactive"
        self.stdout.write(f"Framework {framework.slug} is now {state}")
