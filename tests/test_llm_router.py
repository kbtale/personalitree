import asyncio
import sys
import types
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from core.constants import DEFAULT_GOOGLE_MODEL, ConfigKey, LLMProvider
from core.exceptions import (
    LLMProviderError,
    LLMResponseError,
    MissingCredentialError,
    UnsupportedProviderError,
)
from core.llm import router
from core.models import Settings


def _stub_config(monkeypatch, **values):
    def _get_config(key, default):
        return values.get(str(key), default)

    monkeypatch.setattr(router, "get_config", _get_config)


def test_unsupported_provider_is_rejected(monkeypatch):
    _stub_config(monkeypatch, LLM_PROVIDER="mystery")

    with pytest.raises(UnsupportedProviderError):
        asyncio.run(router.generate_llm_response("system", "payload"))


def test_missing_api_key_is_reported(monkeypatch):
    _stub_config(monkeypatch, LLM_PROVIDER=LLMProvider.OPENAI, OPENAI_API_KEY="")

    with pytest.raises(MissingCredentialError):
        asyncio.run(router.generate_llm_response("system", "payload"))


@pytest.mark.parametrize(
    ("provider", "handler_name"),
    [
        (LLMProvider.OPENAI, "_query_openai"),
        (LLMProvider.ANTHROPIC, "_query_anthropic"),
        (LLMProvider.GOOGLE, "_query_google"),
        (LLMProvider.OPENROUTER, "_query_openrouter"),
        (LLMProvider.OLLAMA, "_query_ollama"),
    ],
)
def test_request_is_dispatched_to_the_selected_provider(
    monkeypatch, provider, handler_name
):
    handler = AsyncMock(return_value="response text")
    monkeypatch.setitem(router._PROVIDER_HANDLERS, provider.value, handler)
    _stub_config(monkeypatch, LLM_PROVIDER=provider)

    result = asyncio.run(router.generate_llm_response("system", "payload"))

    assert result == "response text"
    handler.assert_awaited_once_with("system", "payload")


@pytest.mark.django_db(transaction=True)
def test_provider_is_read_from_settings_while_the_loop_runs(monkeypatch):
    Settings.objects.create(key=ConfigKey.LLM_PROVIDER, value=LLMProvider.ANTHROPIC)
    handler = AsyncMock(return_value="response text")
    monkeypatch.setitem(router._PROVIDER_HANDLERS, LLMProvider.ANTHROPIC.value, handler)

    result = asyncio.run(router.generate_llm_response("system", "payload"))

    assert result == "response text"
    handler.assert_awaited_once_with("system", "payload")


def test_openai_adapter_passes_base_url_and_closes_client(monkeypatch):
    recorded: dict[str, object] = {}

    class FakeAsyncOpenAI:
        def __init__(self, **kwargs):
            recorded["init"] = kwargs
            self.chat = SimpleNamespace(
                completions=SimpleNamespace(create=self._create)
            )

        async def _create(self, **kwargs):
            recorded["create"] = kwargs
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content="[]"))]
            )

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            recorded["closed"] = True

    fake_openai = types.ModuleType("openai")
    fake_openai.AsyncOpenAI = FakeAsyncOpenAI
    fake_openai.APIError = RuntimeError
    monkeypatch.setitem(sys.modules, "openai", fake_openai)
    _stub_config(
        monkeypatch,
        OPENAI_API_KEY="sk-test",
        OPENAI_BASE_URL="https://example.local/v1",
        OPENAI_MODEL="gpt-4o-mini",
    )

    result = asyncio.run(router._query_openai("sys", "user"))

    assert result == "[]"
    assert recorded["init"] == {
        "api_key": "sk-test",
        "base_url": "https://example.local/v1",
    }
    assert recorded["closed"] is True


def test_openai_adapter_rejects_empty_choices(monkeypatch):
    class FakeAsyncOpenAI:
        def __init__(self, **kwargs):
            self.chat = SimpleNamespace(
                completions=SimpleNamespace(
                    create=AsyncMock(return_value=SimpleNamespace(choices=[]))
                )
            )

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

    fake_openai = types.ModuleType("openai")
    fake_openai.AsyncOpenAI = FakeAsyncOpenAI
    fake_openai.APIError = RuntimeError
    monkeypatch.setitem(sys.modules, "openai", fake_openai)
    _stub_config(monkeypatch, OPENAI_API_KEY="sk-test")

    with pytest.raises(LLMResponseError):
        asyncio.run(router._query_openai("sys", "user"))


def test_anthropic_adapter_uses_safe_max_tokens_and_handles_empty_content(monkeypatch):
    recorded: dict[str, object] = {}

    class FakeAsyncAnthropic:
        def __init__(self, **kwargs):
            self.messages = SimpleNamespace(create=self._create)

        async def _create(self, **kwargs):
            recorded["create"] = kwargs
            return SimpleNamespace(content=[])

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            recorded["closed"] = True

    fake_anthropic = types.ModuleType("anthropic")
    fake_anthropic.AsyncAnthropic = FakeAsyncAnthropic
    fake_anthropic.APIError = RuntimeError
    monkeypatch.setitem(sys.modules, "anthropic", fake_anthropic)
    _stub_config(monkeypatch, ANTHROPIC_API_KEY="ant-test")

    with pytest.raises(LLMResponseError):
        asyncio.run(router._query_anthropic("sys", "user"))

    assert recorded["create"]["max_tokens"] >= 4096
    assert recorded["closed"] is True


def test_anthropic_adapter_skips_non_text_blocks(monkeypatch):
    class FakeAsyncAnthropic:
        def __init__(self, **kwargs):
            self.messages = SimpleNamespace(
                create=AsyncMock(
                    return_value=SimpleNamespace(
                        content=[
                            SimpleNamespace(type="thinking"),
                            SimpleNamespace(type="text", text="[]"),
                        ]
                    )
                )
            )

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

    fake_anthropic = types.ModuleType("anthropic")
    fake_anthropic.AsyncAnthropic = FakeAsyncAnthropic
    fake_anthropic.APIError = RuntimeError
    monkeypatch.setitem(sys.modules, "anthropic", fake_anthropic)
    _stub_config(monkeypatch, ANTHROPIC_API_KEY="ant-test")

    result = asyncio.run(router._query_anthropic("sys", "user"))

    assert result == "[]"


def test_default_google_model_uses_gemini_4_neon():
    assert DEFAULT_GOOGLE_MODEL == "gemini-4-neon"


def test_google_adapter_catches_blocked_value_error(monkeypatch):
    class FakeResponse:
        @property
        def text(self):
            raise ValueError("blocked by safety filters")

    class FakeModels:
        async def generate_content(self, **kwargs):
            return FakeResponse()

    class FakeClient:
        def __init__(self, **kwargs):
            self.aio = SimpleNamespace(models=FakeModels())

    fake_google = types.ModuleType("google")
    fake_genai = types.ModuleType("google.genai")
    fake_errors = types.ModuleType("google.genai.errors")
    fake_types = types.ModuleType("google.genai.types")
    fake_errors.APIError = RuntimeError
    fake_types.GenerateContentConfig = lambda **kwargs: kwargs
    fake_genai.Client = FakeClient
    fake_genai.errors = fake_errors
    fake_genai.types = fake_types
    fake_google.genai = fake_genai

    monkeypatch.setitem(sys.modules, "google", fake_google)
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai)
    monkeypatch.setitem(sys.modules, "google.genai.errors", fake_errors)
    monkeypatch.setitem(sys.modules, "google.genai.types", fake_types)
    _stub_config(monkeypatch, GOOGLE_API_KEY="g-test")

    with pytest.raises(LLMProviderError):
        asyncio.run(router._query_google("sys", "user"))


def test_ollama_provider_dispatches_via_openai_compatible_client(monkeypatch):
    recorded: dict[str, object] = {}

    class FakeAsyncOpenAI:
        def __init__(self, **kwargs):
            recorded["init"] = kwargs
            self.chat = SimpleNamespace(
                completions=SimpleNamespace(
                    create=AsyncMock(
                        return_value=SimpleNamespace(
                            choices=[
                                SimpleNamespace(message=SimpleNamespace(content="[]"))
                            ]
                        )
                    )
                )
            )

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

    fake_openai = types.ModuleType("openai")
    fake_openai.AsyncOpenAI = FakeAsyncOpenAI
    fake_openai.APIError = RuntimeError
    monkeypatch.setitem(sys.modules, "openai", fake_openai)
    _stub_config(monkeypatch, LLM_PROVIDER=LLMProvider.OLLAMA)

    result = asyncio.run(router.generate_llm_response("sys", "user"))

    assert result == "[]"
    assert recorded["init"]["base_url"] == "http://localhost:11434/v1"


def test_openrouter_provider_requires_key_and_uses_openrouter_base_url(monkeypatch):
    recorded: dict[str, object] = {}

    class FakeAsyncOpenAI:
        def __init__(self, **kwargs):
            recorded["init"] = kwargs
            self.chat = SimpleNamespace(
                completions=SimpleNamespace(
                    create=AsyncMock(
                        return_value=SimpleNamespace(
                            choices=[
                                SimpleNamespace(message=SimpleNamespace(content="[]"))
                            ]
                        )
                    )
                )
            )

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

    fake_openai = types.ModuleType("openai")
    fake_openai.AsyncOpenAI = FakeAsyncOpenAI
    fake_openai.APIError = RuntimeError
    monkeypatch.setitem(sys.modules, "openai", fake_openai)
    _stub_config(
        monkeypatch,
        LLM_PROVIDER=LLMProvider.OPENROUTER,
        OPENROUTER_API_KEY="or-key",
    )

    result = asyncio.run(router.generate_llm_response("sys", "user"))

    assert result == "[]"
    assert recorded["init"]["base_url"] == "https://openrouter.ai/api/v1"
