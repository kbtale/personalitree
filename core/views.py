"""HTTP views for the Self-Analysis Web Studio shell."""

from pathlib import Path

from django.conf import settings
from django.http import HttpRequest, HttpResponse

STUDIO_INDEX = Path(settings.BASE_DIR) / "static" / "app" / "index.html"


def studio_index(request: HttpRequest) -> HttpResponse:
    """Serve the built Self-Analysis Web Studio SPA shell."""
    if STUDIO_INDEX.exists():
        return HttpResponse(
            STUDIO_INDEX.read_text(encoding="utf-8"),
            content_type="text/html; charset=utf-8",
        )
    return HttpResponse(
        "<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'/>"
        "<title>PersonaliTree Studio</title></head><body>"
        "<h1>PersonaliTree Self-Analysis Studio</h1>"
        "<p>Frontend bundle not built yet. Run <code>npm run build</code> in "
        "<code>web/</code>.</p></body></html>",
        content_type="text/html; charset=utf-8",
    )
