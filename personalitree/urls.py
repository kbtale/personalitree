"""
URL configuration for PersonaliTree.

Exposes only the consented Self-Analysis Web Studio and its JSON API.
Django admin, scraping jobs, target enumeration, and burner credentials
remain strictly unreachable over HTTP.
"""

from pathlib import Path

from django.conf import settings
from django.urls import path
from django.views.static import serve

from core import api, views

STUDIO_ASSETS_DIR = Path(settings.BASE_DIR) / "static" / "app" / "assets"

urlpatterns = [
    path("", views.studio_index, name="studio-index"),
    path("api/self/banks/", api.banks_list, name="api-self-banks"),
    path("api/self/banks/<slug:slug>/", api.bank_detail, name="api-self-bank-detail"),
    path("api/self/sample/", api.sample_report, name="api-self-sample"),
    path("api/self/quiz/", api.submit_quiz, name="api-self-quiz"),
    path("api/self/analyze-text/", api.analyze_writing, name="api-self-analyze-text"),
    path("api/self/export-html/", api.export_html_report, name="api-self-export-html"),
    path(
        "assets/<path:path>",
        serve,
        {"document_root": str(STUDIO_ASSETS_DIR)},
        name="studio-assets",
    ),
]
