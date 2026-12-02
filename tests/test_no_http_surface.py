from django.urls import Resolver404, resolve
import pytest


@pytest.mark.parametrize(
    "forbidden_path",
    [
        "/admin/",
        "/api/targets/",
        "/api/scrape/",
        "/api/burners/",
        "/api/settings/",
    ],
)
def test_admin_and_scraper_surfaces_are_unreachable(forbidden_path):
    with pytest.raises(Resolver404):
        resolve(forbidden_path)
