"""
Strictly scoped HTTP JSON API for PersonaliTree Dashboard.
Provides read-only access to local CLI target reports, ephemeral AI writing
analysis across all 10 psychometric banks, and standalone HTML/PDF export.
Never exposes scraping triggers, target mutations, settings, or burner credentials.
"""

import asyncio
import json
import re
from typing import Any

from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from core.exceptions import (
    LLMError,
    MissingCredentialError,
    QuestionnaireError,
    TargetNotFoundError,
    UnsupportedProviderError,
)
from core.management.commands.report_target import build_payload
from core.models import Target
from core.reporting.html_report import render_html_report
from core.self_analysis import (
    evaluate_own_writing,
    list_available_banks,
    load_bank,
)

WINDOWS_PATH_PATTERN = re.compile(r"[A-Za-z]:\\[^\s\"']+")
POSIX_PATH_PATTERN = re.compile(r"/(?:Users|home|var|tmp|opt|etc|app)/[^\s\"']+")


def sanitize_public_error(raw: str) -> str:
    """Map raw internal exceptions to safe user-facing messages with zero path leaks."""
    text = (raw or "").strip()
    if not text:
        return ""
    lowered = text.lower()
    if (
        "browsertype.launch" in lowered
        or "executable doesn't exist" in lowered
        or "playwright" in lowered
        or "headless browser failed" in lowered
    ):
        return "Headless browser failed to start. Check local server logs for details."
    if "no scraped content" in lowered:
        return "No public profile content was collected for this target."
    if "is not configured" in lowered or "api_key" in lowered:
        return "LLM provider credentials are not configured."
    if WINDOWS_PATH_PATTERN.search(text) or POSIX_PATH_PATTERN.search(text):
        return "Run failed due to a local environment error. Check server logs."
    first_line = text.splitlines()[0].strip()
    return first_line[:180]


def _read_json(request: HttpRequest) -> dict[str, Any] | None:
    try:
        parsed = json.loads(request.body.decode("utf-8") or "{}")
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    return parsed if isinstance(parsed, dict) else None


@require_GET
def reports_list(request: HttpRequest) -> JsonResponse:
    """List real CLI targets stored in the local database (read-only)."""
    targets = Target.objects.order_by("-created_at")
    items = [
        {
            "id": target.pk,
            "username": target.seed_username,
            "status": target.status,
            "attempts": target.attempts,
            "last_error": sanitize_public_error(target.last_error),
            "created_at": target.created_at.isoformat(),
            "accounts_count": target.discovered_accounts.count(),
            "instruments_count": target.profile_results.count(),
            "snapshots_count": target.profile_snapshots.count(),
        }
        for target in targets
    ]
    return JsonResponse({"targets": items})


@require_GET
def report_detail(request: HttpRequest, target_id: int) -> JsonResponse:
    """Return the complete discovery tree and AI psychometric report for one target."""
    try:
        target = Target.objects.fetch(target_id)
    except TargetNotFoundError as exc:
        return JsonResponse({"error": str(exc)}, status=404)
    payload = build_payload(target)
    payload["target"]["last_error"] = sanitize_public_error(
        payload["target"].get("last_error", "")
    )
    return JsonResponse(payload)


@require_GET
def banks_list(request: HttpRequest) -> JsonResponse:
    """Return metadata for every psychometric instrument bank."""
    return JsonResponse({"banks": list_available_banks()})


@require_GET
def bank_detail(request: HttpRequest, slug: str) -> JsonResponse:
    """Return one instrument bank with all traits and items."""
    try:
        document = load_bank(slug)
    except QuestionnaireError as exc:
        return JsonResponse({"error": str(exc)}, status=404)
    return JsonResponse(document)


def _parse_analyze_body(
    request: HttpRequest,
) -> tuple[str, list[str], bool] | JsonResponse:
    body = _read_json(request)
    if body is None:
        return JsonResponse({"error": "request body must be a JSON object"}, status=400)
    text = body.get("text")
    slugs = body.get("slugs")
    if not isinstance(text, str) or not isinstance(slugs, list):
        return JsonResponse(
            {"error": "text (string) and slugs (list) are required"},
            status=400,
        )
    if not all(isinstance(slug, str) for slug in slugs):
        return JsonResponse({"error": "slugs must contain strings"}, status=400)
    return text, slugs, bool(body.get("consent"))


@csrf_exempt
@require_POST
def analyze_writing(request: HttpRequest) -> JsonResponse:
    """Ephemerally evaluate consented text with an LLM across selected instruments."""
    parsed = _parse_analyze_body(request)
    if isinstance(parsed, JsonResponse):
        return parsed
    text, slugs, consent = parsed

    try:
        report = asyncio.run(
            evaluate_own_writing(
                text,
                slugs=slugs,
                consent=consent,
            )
        )
    except QuestionnaireError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    except (MissingCredentialError, UnsupportedProviderError) as exc:
        return JsonResponse(
            {
                "error": sanitize_public_error(str(exc)),
                "code": "provider_unconfigured",
            },
            status=503,
        )
    except LLMError as exc:
        return JsonResponse({"error": sanitize_public_error(str(exc))}, status=502)

    return JsonResponse(report)


@csrf_exempt
@require_POST
def export_html_report(request: HttpRequest) -> HttpResponse:
    """Render a standalone zero-CDN HTML/PDF-printable report from a report payload."""
    body = _read_json(request)
    if body is None:
        return JsonResponse({"error": "request body must be a JSON object"}, status=400)

    html = render_html_report(body)
    response = HttpResponse(html, content_type="text/html; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="personalitree-report.html"'
    return response
