from django.core.exceptions import ImproperlyConfigured
import pytest

from personalitree.settings import validate_secret_key


def test_default_secret_key_allowed_when_debug_is_true():
    validate_secret_key("insecure-dev-key-change-me", debug=True)


@pytest.mark.parametrize(
    "secret_key",
    [
        "",
        "insecure-dev-key-change-me",
        "change-me-to-a-random-secret-key",
    ],
)
def test_insecure_secret_key_rejected_when_debug_is_false(secret_key):
    with pytest.raises(ImproperlyConfigured):
        validate_secret_key(secret_key, debug=False)


def test_strong_secret_key_allowed_when_debug_is_false():
    validate_secret_key("a-real-random-production-secret-key-value", debug=False)
