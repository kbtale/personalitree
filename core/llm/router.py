"""
Routes requests to OpenAI, Anthropic, Google, OpenRouter, or Ollama based on config.
"""

import asyncio
from collections.abc import Awaitable, Callable
import logging
from typing import Any

from core.constants import (
    DEFAULT_ANTHROPIC_MAX_TOKENS,
    DEFAULT_ANTHROPIC_MODEL,
    DEFAULT_GOOGLE_MODEL,
    DEFAULT_OLLAMA_BASE_URL,
    DEFAULT_OLLAMA_MODEL,
    DEFAULT_OPENAI_MODEL,
    DEFAULT_OPENROUTER_BASE_URL,
    DEFAULT_OPENROUTER_MODEL,
    ConfigKey,
    LLMProvider,
)
from core.exceptions import (
    LLMProviderError,
    LLMResponseError,
    MissingCredentialError,
    UnsupportedProviderError,
)
from core.utils.config import get_config

logger = logging.getLogger(__name__)

ProviderHandler = Callable[[str, str], Awaitable[str]]


async def generate_llm_response(system_prompt: str, user_payload: str) -> str:
    provider = await asyncio.to_thread(
        get_config, ConfigKey.LLM_PROVIDER, LLMProvider.OPENAI
    )

    handler = _PROVIDER_HANDLERS.get(provider.lower())
    if handler is None:
        raise UnsupportedProviderError(provider)

    return await handler(system_prompt, user_payload)


async def _query_openai_compatible(
    system_prompt: str,
    user_payload: str,
    *,
    api_key: str,
    model: str,
    base_url: str = "",
) -> str:
    from openai import APIError, AsyncOpenAI

    client_kwargs: dict[str, Any] = {"api_key": api_key}
    if base_url:
        client_kwargs["base_url"] = base_url

    async with AsyncOpenAI(**client_kwargs) as client:
        try:
            response = await client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_payload},
                ],
                temperature=0.0,
            )
        except APIError as exc:
            raise LLMProviderError(str(exc)) from exc

    if not response.choices:
        raise LLMResponseError("provider returned no completion choices")
    content = response.choices[0].message.content
    if not content:
        raise LLMResponseError("provider returned an empty completion")
    return content


async def _query_openai(system_prompt: str, user_payload: str) -> str:
    api_key = await asyncio.to_thread(get_config, ConfigKey.OPENAI_API_KEY, "")
    if not api_key:
        raise MissingCredentialError(f"{ConfigKey.OPENAI_API_KEY} is not configured")

    model = await asyncio.to_thread(
        get_config, ConfigKey.OPENAI_MODEL, DEFAULT_OPENAI_MODEL
    )
    base_url = await asyncio.to_thread(get_config, ConfigKey.OPENAI_BASE_URL, "")
    return await _query_openai_compatible(
        system_prompt,
        user_payload,
        api_key=api_key,
        model=model,
        base_url=base_url,
    )


async def _query_openrouter(system_prompt: str, user_payload: str) -> str:
    api_key = await asyncio.to_thread(get_config, ConfigKey.OPENROUTER_API_KEY, "")
    if not api_key:
        raise MissingCredentialError(
            f"{ConfigKey.OPENROUTER_API_KEY} is not configured"
        )

    model = await asyncio.to_thread(
        get_config, ConfigKey.OPENROUTER_MODEL, DEFAULT_OPENROUTER_MODEL
    )
    return await _query_openai_compatible(
        system_prompt,
        user_payload,
        api_key=api_key,
        model=model,
        base_url=DEFAULT_OPENROUTER_BASE_URL,
    )


async def _query_ollama(system_prompt: str, user_payload: str) -> str:
    base_url = await asyncio.to_thread(
        get_config, ConfigKey.OLLAMA_BASE_URL, DEFAULT_OLLAMA_BASE_URL
    )
    model = await asyncio.to_thread(
        get_config, ConfigKey.OLLAMA_MODEL, DEFAULT_OLLAMA_MODEL
    )
    return await _query_openai_compatible(
        system_prompt,
        user_payload,
        api_key="ollama",
        model=model,
        base_url=base_url,
    )


async def _query_anthropic(system_prompt: str, user_payload: str) -> str:
    from anthropic import APIError, AsyncAnthropic

    api_key = await asyncio.to_thread(get_config, ConfigKey.ANTHROPIC_API_KEY, "")
    if not api_key:
        raise MissingCredentialError(f"{ConfigKey.ANTHROPIC_API_KEY} is not configured")

    model = await asyncio.to_thread(
        get_config, ConfigKey.ANTHROPIC_MODEL, DEFAULT_ANTHROPIC_MODEL
    )
    max_tokens = int(
        await asyncio.to_thread(
            get_config,
            ConfigKey.ANTHROPIC_MAX_TOKENS,
            str(DEFAULT_ANTHROPIC_MAX_TOKENS),
        )
    )
    async with AsyncAnthropic(api_key=api_key) as client:
        try:
            response = await client.messages.create(
                model=model,
                system=system_prompt,
                messages=[
                    {"role": "user", "content": user_payload},
                ],
                max_tokens=max_tokens,
                temperature=0.0,
            )
        except APIError as exc:
            raise LLMProviderError(str(exc)) from exc

    for block in response.content:
        text = getattr(block, "text", None)
        if isinstance(text, str) and text.strip():
            return text
    raise LLMResponseError("anthropic returned no text content")


async def _query_google(system_prompt: str, user_payload: str) -> str:
    from google.api_core.exceptions import GoogleAPIError
    import google.generativeai as genai

    api_key = await asyncio.to_thread(get_config, ConfigKey.GOOGLE_API_KEY, "")
    if not api_key:
        raise MissingCredentialError(f"{ConfigKey.GOOGLE_API_KEY} is not configured")

    model_name = await asyncio.to_thread(
        get_config, ConfigKey.GOOGLE_MODEL, DEFAULT_GOOGLE_MODEL
    )
    genai.configure(api_key=api_key)
    model = genai.GenerativeModel(
        model_name=model_name,
        system_instruction=system_prompt,
        generation_config={"temperature": 0.0},
    )
    try:
        response = await asyncio.to_thread(
            model.generate_content,
            user_payload,
        )
        text = response.text
    except (GoogleAPIError, genai.types.BlockedPromptException, ValueError) as exc:
        raise LLMProviderError(str(exc)) from exc

    if not text or not text.strip():
        raise LLMResponseError("google returned an empty completion")
    return text


_PROVIDER_HANDLERS: dict[str, ProviderHandler] = {
    LLMProvider.OPENAI.value: _query_openai,
    LLMProvider.ANTHROPIC.value: _query_anthropic,
    LLMProvider.GOOGLE.value: _query_google,
    LLMProvider.OPENROUTER.value: _query_openrouter,
    LLMProvider.OLLAMA.value: _query_ollama,
}
