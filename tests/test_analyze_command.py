from io import StringIO
import os

from django.core.management import call_command
from django.core.management.base import CommandError
import pytest

from core.management.commands import analyze
from core.models import Framework, Target

pytestmark = pytest.mark.django_db(transaction=True)


def test_analyze_dry_run_shows_default_starter_banks_and_filtered_platforms():
    stdout = StringIO()
    call_command(
        "analyze",
        "octocat",
        "--platforms",
        "github,dev.to",
        "--max-depth",
        "2",
        "--dry-run",
        stdout=stdout,
    )
    output = stdout.getvalue()
    assert "Dry run for 'octocat': 2 platform(s), max_depth=2, 5 test(s)" in output
    assert "mini-ipip6-24" in output
    assert "oejts-1.2" in output
    assert "github" in output
    assert Target.objects.count() == 0


def test_analyze_rejects_unknown_test_slug():
    with pytest.raises(CommandError):
        call_command("analyze", "octocat", "--tests", "not-a-real-bank", "--dry-run")


def test_analyze_autoloads_tests_overrides_model_and_writes_exports(
    monkeypatch, tmp_path
):
    recorded: dict[str, object] = {}

    def _fake_run_inline(target_id, *, discovery_options=None, framework_slugs=None):
        recorded["target_id"] = target_id
        recorded["discovery_options"] = discovery_options
        recorded["framework_slugs"] = framework_slugs
        recorded["provider"] = os.environ.get("LLM_PROVIDER")
        recorded["model"] = os.environ.get("GOOGLE_MODEL")
        Target.objects.filter(pk=target_id).update(status=Target.Status.COMPLETED)

    monkeypatch.setattr(analyze, "run_target_inline", _fake_run_inline)

    html_out = tmp_path / "out.html"
    json_out = tmp_path / "out.json"
    stdout = StringIO()

    call_command(
        "analyze",
        "octocat",
        "--tests",
        "disc-24,oejts-1.2",
        "--platforms",
        "github",
        "--provider",
        "google",
        "--model",
        "gemini-4-argon",
        "--html",
        str(html_out),
        "--json",
        str(json_out),
        stdout=stdout,
    )

    assert Framework.objects.filter(slug="disc-24").exists()
    assert Framework.objects.filter(slug="oejts-1.2").exists()
    assert recorded["framework_slugs"] == ["disc-24", "oejts-1.2"]
    assert recorded["provider"] == "google"
    assert recorded["model"] == "gemini-4-argon"
    assert html_out.exists()
    assert "<!DOCTYPE html>" in html_out.read_text(encoding="utf-8")
    assert json_out.exists()
    assert '"username": "octocat"' in json_out.read_text(encoding="utf-8")
