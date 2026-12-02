"""Manage encrypted BurnerAccount credentials from the command line."""

from getpass import getpass
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from core.exceptions import PersonaliTreeError
from core.models import BurnerAccount


class Command(BaseCommand):
    help = "Manage encrypted BurnerAccount rows (list, add, toggle, delete)."

    def add_arguments(self, parser: CommandParser) -> None:
        subparsers = parser.add_subparsers(dest="action", required=True)
        subparsers.add_parser("list", help="List burner accounts without passwords.")

        add_parser = subparsers.add_parser("add", help="Add a burner account.")
        add_parser.add_argument("platform")
        add_parser.add_argument("username")
        add_parser.add_argument("--password", default=None)

        toggle_parser = subparsers.add_parser(
            "toggle", help="Toggle active state of a burner account."
        )
        toggle_parser.add_argument("account_id", type=int)

        delete_parser = subparsers.add_parser("delete", help="Delete a burner account.")
        delete_parser.add_argument("account_id", type=int)

    def handle(self, *args: Any, **options: Any) -> None:
        action = options["action"]
        if action == "list":
            self._list()
        elif action == "add":
            self._add(options["platform"], options["username"], options["password"])
        elif action == "toggle":
            self._toggle(options["account_id"])
        else:
            self._delete(options["account_id"])

    def _list(self) -> None:
        rows = list(BurnerAccount.objects.order_by("platform_name", "username"))
        if not rows:
            self.stdout.write("No burner accounts stored")
            return
        for row in rows:
            state = "active" if row.is_active else "inactive"
            self.stdout.write(
                f"{row.pk}  {row.platform_name}  {row.username}  [{state}]"
            )

    def _add(self, platform: str, username: str, password: str | None) -> None:
        secret = password if password is not None else getpass("Password: ")
        if not secret:
            raise CommandError("a password is required")
        try:
            account = BurnerAccount.objects.create(
                platform_name=platform.strip().lower(),
                username=username.strip(),
                password=secret,
            )
        except PersonaliTreeError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(
            f"Added burner account {account.pk} for {account.platform_name}"
        )

    def _toggle(self, account_id: int) -> None:
        account = BurnerAccount.objects.filter(pk=account_id).first()
        if account is None:
            raise CommandError(f"burner account {account_id} does not exist")
        account.is_active = not account.is_active
        account.save(update_fields=["is_active"])
        state = "active" if account.is_active else "inactive"
        self.stdout.write(f"Burner account {account.pk} is now {state}")

    def _delete(self, account_id: int) -> None:
        deleted, _ = BurnerAccount.objects.filter(pk=account_id).delete()
        if not deleted:
            raise CommandError(f"burner account {account_id} does not exist")
        self.stdout.write(f"Deleted burner account {account_id}")
