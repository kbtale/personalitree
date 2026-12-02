"""
URL configuration for PersonaliTree.

Exposes only read-only local target report inspection, ephemeral AI text analysis,
and standalone HTML/PDF export. Django admin, scraping triggers, settings, and
burner credentials remain strictly unreachable over HTTP.
"""

from pathlib import Path

from django.conf import settings
from django.urls import path
from django.views.static import serve

from core import api, views

STUDIO_ASSETS_DIR = Path(settings.BASE_DIR) / "static" / "app" / "assets"

urlpatterns = [
    path("", views.studio_index, name="studio-index"),
    path("api/reports/", api.reports_list, name="api-reports-list"),
    path(
        "api/reports/<int:target_id>/",
        api.report_detail,
        name="api-report-detail",
    ),
    path("api/self/banks/", api.banks_list, name="api-self-banks"),
    path("api/self/banks/<slug:slug>/", api.bank_detail, name="api-self-bank-detail"),
    path("api/self/analyze-text/", api.analyze_writing, name="api-self-analyze-text"),
    path("api/self/export-html/", api.export_html_report, name="api-self-export-html"),
    path(
        "assets/<path:path>",
        serve,
        {"document_root": str(STUDIO_ASSETS_DIR)},
        name="studio-assets",
    ),
]
