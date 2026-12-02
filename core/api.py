"""
Strictly scoped HTTP JSON API for consented Self-Analysis mode.
Never exposes scraping tasks, target enumeration, or burner credentials.
"""

import asyncio
import json
from typing import Any

from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from core.exceptions import (
    LLMError,
    MissingCredentialError,
    QuestionnaireError,
    UnsupportedProviderError,
)
from core.reporting.html_report import render_html_report
from core.self_analysis import (
    build_sample_report,
    evaluate_own_writing,
    list_available_banks,
    load_bank,
    score_quiz_submission,
)


def _read_json(request: HttpRequest) -> dict[str, Any] | None:
    try:
        parsed = json.loads(request.body.decode("utf-8") or "{}")
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    return parsed if isinstance(parsed, dict) else None


@require_GET
def banks_list(request: HttpRequest) -> JsonResponse:
    """Return metadata for every psychometric instrument bank."""
    return JsonResponse({"banks": list_available_banks()})


@require_GET
def bank_detail(request: HttpRequest, slug: str) -> JsonResponse:
    """Return one instrument bank with all traits and items for interactive quizzes."""
    try:
        document = load_bank(slug)
    except QuestionnaireError as exc:
        return JsonResponse({"error": str(exc)}, status=404)
    return JsonResponse(document)


@require_GET
def sample_report(request: HttpRequest) -> JsonResponse:
    """Return the deterministic demonstration report for zero-setup exploration."""
    return JsonResponse(build_sample_report())


@csrf_exempt
@require_POST
def submit_quiz(request: HttpRequest) -> JsonResponse:
    """Score a self-report quiz submission in memory with zero API calls."""
    body = _read_json(request)
    if body is None:
        return JsonResponse({"error": "request body must be a JSON object"}, status=400)

    slug = body.get("slug")
    answers = body.get("answers")
    if not isinstance(slug, str) or not isinstance(answers, dict):
        return JsonResponse(
            {"error": "slug (string) and answers (object) are required"},
            status=400,
        )

    try:
        report = score_quiz_submission(slug, answers)
    except QuestionnaireError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    return JsonResponse(report)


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
    """Ephemerally evaluate consented own-writing text without persisting it."""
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
                "error": str(exc),
                "code": "provider_unconfigured",
            },
            status=503,
        )
    except LLMError as exc:
        return JsonResponse({"error": str(exc)}, status=502)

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
