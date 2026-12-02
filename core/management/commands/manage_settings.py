"""List, set, or delete runtime Settings stored in the database."""

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from core.models import Settings

SENSITIVE_TOKENS = ("KEY", "SECRET", "PASSWORD", "TOKEN")


def _mask_value(key: str, value: str) -> str:
    upper = key.upper()
    if any(token in upper for token in SENSITIVE_TOKENS) and value:
        return "********"
    return value


class Command(BaseCommand):
    help = "Manage database runtime Settings (list, set, delete)."

    def add_arguments(self, parser: CommandParser) -> None:
        subparsers = parser.add_subparsers(dest="action", required=True)
        subparsers.add_parser("list", help="List all stored settings.")

        set_parser = subparsers.add_parser("set", help="Create or update a setting.")
        set_parser.add_argument("key")
        set_parser.add_argument("value")

        delete_parser = subparsers.add_parser("delete", help="Delete a setting.")
        delete_parser.add_argument("key")

    def handle(self, *args: Any, **options: Any) -> None:
        action = options["action"]
        if action == "list":
            rows = list(Settings.objects.order_by("key"))
            if not rows:
                self.stdout.write("No settings stored in database")
                return
            for row in rows:
                self.stdout.write(f"{row.key}={_mask_value(row.key, row.value)}")
            return

        key = options["key"].strip()
        if not key:
            raise CommandError("a setting key is required")

        if action == "set":
            Settings.objects.update_or_create(
                key=key,
                defaults={"value": options["value"]},
            )
            self.stdout.write(f"Saved setting {key}")
            return

        deleted, _ = Settings.objects.filter(key=key).delete()
        if not deleted:
            raise CommandError(f"setting '{key}' does not exist")
        self.stdout.write(f"Deleted setting {key}")
