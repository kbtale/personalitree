from io import StringIO
from unittest.mock import AsyncMock

from cryptography.fernet import Fernet
from django.core.management import call_command
from django.core.management.base import CommandError
import pytest

from core.llm import pipeline
from core.models import BurnerAccount, RawScrape, Settings, Target

pytestmark = pytest.mark.django_db(transaction=True)


def test_manage_settings_set_list_masks_secrets_and_delete():
    call_command("manage_settings", "set", "OPENAI_API_KEY", "sk-secret-value")
    call_command("manage_settings", "set", "LLM_PROVIDER", "openai")

    stdout = StringIO()
    call_command("manage_settings", "list", stdout=stdout)
    listed = stdout.getvalue()
    assert "OPENAI_API_KEY=********" in listed
    assert "sk-secret-value" not in listed
    assert "LLM_PROVIDER=openai" in listed

    call_command("manage_settings", "delete", "LLM_PROVIDER")
    assert not Settings.objects.filter(key="LLM_PROVIDER").exists()

    with pytest.raises(CommandError):
        call_command("manage_settings", "delete", "NON_EXISTENT")


def test_manage_burners_add_list_toggle_delete(monkeypatch):
    monkeypatch.setenv("FIELD_ENCRYPTION_KEY", Fernet.generate_key().decode())

    stdout = StringIO()
    call_command(
        "manage_burners",
        "add",
        "github",
        "bot_user",
        "--password",
        "top-secret",
        stdout=stdout,
    )
    account = BurnerAccount.objects.get()
    assert account.platform_name == "github"
    assert account.password == "top-secret"

    list_out = StringIO()
    call_command("manage_burners", "list", stdout=list_out)
    assert "bot_user" in list_out.getvalue()
    assert "top-secret" not in list_out.getvalue()

    call_command("manage_burners", "toggle", str(account.pk))
    account.refresh_from_db()
    assert account.is_active is False

    call_command("manage_burners", "delete", str(account.pk))
    assert BurnerAccount.objects.count() == 0


def test_delete_target_removes_target_and_rejects_unknown(target):
    call_command("delete_target", str(target.pk))
    assert not Target.objects.filter(pk=target.pk).exists()

    with pytest.raises(CommandError):
        call_command("delete_target", "999999")


def test_toggle_framework_updates_active_state(instrument):
    call_command("toggle_framework", instrument.slug, "--inactive")
    instrument.refresh_from_db()
    assert instrument.is_active is False

    call_command("toggle_framework", instrument.slug, "--active")
    instrument.refresh_from_db()
    assert instrument.is_active is True

    with pytest.raises(CommandError):
        call_command("toggle_framework", "missing-slug", "--active")


def test_rescore_target_re_evaluates_existing_scrapes(instrument, monkeypatch, target):
    RawScrape.objects.create(
        target=target,
        platform_name="github",
        raw_text_dump="Curious and methodical builder.",
    )
    monkeypatch.setattr(
        pipeline,
        "generate_llm_response",
        AsyncMock(
            return_value=(
                '[{"id": "Q1", "score": 5}, {"id": "Q2", "score": 4}, '
                '{"id": "Q3", "score": 3}]'
            )
        ),
    )

    stdout = StringIO()
    call_command("rescore_target", str(target.pk), stdout=stdout)

    target.refresh_from_db()
    assert target.status == Target.Status.COMPLETED
    assert "Rescored target" in stdout.getvalue()


def test_run_target_dry_run_reports_filtered_platforms(target):
    stdout = StringIO()
    call_command(
        "run_target",
        str(target.pk),
        "--platforms",
        "github,reddit",
        "--max-depth",
        "3",
        "--dry-run",
        stdout=stdout,
    )

    output = stdout.getvalue()
    assert "2 platform(s), max_depth=3" in output
    assert "github" in output
    assert "reddit" in output
