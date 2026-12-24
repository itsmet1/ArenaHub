import asyncio
import json

import httpx
import pytest
from pydantic import ValidationError

from app.config import Settings
from app.services.ai import (
    AIProviderConnectionError,
    AIProviderDisabledError,
    AIProviderHTTPError,
    AIProviderResponseError,
    AIProviderTimeoutError,
    ChatMessage,
    ChatRequest,
    OllamaProvider,
    create_ai_provider,
)


def provider_for(handler):
    return OllamaProvider(
        base_url="http://ollama.test:11434",
        model="qwen3:8b",
        timeout_seconds=2,
        transport=httpx.MockTransport(handler),
    )


def test_factory_selects_ollama_provider():
    settings = Settings(_env_file=None, ai_enabled=True, ai_provider="ollama")

    assert isinstance(create_ai_provider(settings), OllamaProvider)


def test_ollama_chat_builds_messages_and_parses_response():
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(
            200,
            json={
                "model": "qwen3:8b",
                "message": {"role": "assistant", "content": "Hello"},
                "done": True,
            },
        )

    provider = provider_for(handler)
    response = asyncio.run(
        provider.chat(
            ChatRequest(
                messages=[
                    ChatMessage(role="system", content="Be concise."),
                    ChatMessage(role="user", content="Hi."),
                ]
            )
        )
    )

    assert response.model == "qwen3:8b"
    assert response.content == "Hello"
    assert len(requests) == 1
    assert str(requests[0].url) == "http://ollama.test:11434/api/chat"
    assert json.loads(requests[0].content) == {
        "model": "qwen3:8b",
        "messages": [
            {"role": "system", "content": "Be concise."},
            {"role": "user", "content": "Hi."},
        ],
        "stream": False,
        "think": False,
        "options": {"num_ctx": 8192, "num_predict": 700, "temperature": 0.2},
    }


def test_reasoning_is_removed_from_the_answer():
    provider = provider_for(lambda _: httpx.Response(200, json={
        "model": "qwen3:8b", "message": {"role": "assistant", "content": "<think>\nhmm\n</think>\n\nAlpha leads."}}))
    response = asyncio.run(provider.chat(ChatRequest(messages=[ChatMessage(role="user", content="Hi.")])))
    assert response.content == "Alpha leads."


def test_ollama_connection_failure_is_normalized():
    def handler(request):
        raise httpx.ConnectError("private connection detail", request=request)

    with pytest.raises(AIProviderConnectionError) as error:
        asyncio.run(provider_for(handler).chat(ChatRequest(messages=[
            ChatMessage(role="user", content="private prompt")
        ])))

    assert "private" not in str(error.value)


def test_ollama_timeout_is_normalized():
    def handler(request):
        raise httpx.ReadTimeout("private timeout detail", request=request)

    with pytest.raises(AIProviderTimeoutError) as error:
        asyncio.run(provider_for(handler).chat(ChatRequest(messages=[
            ChatMessage(role="user", content="private prompt")
        ])))

    assert "private" not in str(error.value)


def test_ollama_http_error_does_not_expose_response_body():
    provider = provider_for(
        lambda _: httpx.Response(503, text="private provider response")
    )

    with pytest.raises(AIProviderHTTPError) as error:
        asyncio.run(provider.chat(ChatRequest(messages=[
            ChatMessage(role="user", content="private prompt")
        ])))

    assert error.value.status_code == 503
    assert "private" not in str(error.value)


@pytest.mark.parametrize(
    "response_body",
    [
        b"not-json",
        b'{"model":"qwen3:8b","message":{"role":"user","content":"unexpected"}}',
        b'{"model":"qwen3:8b","message":{"role":"assistant","content":"  "}}',
    ],
)
def test_ollama_malformed_response_is_rejected(response_body):
    provider = provider_for(lambda _: httpx.Response(200, content=response_body))

    with pytest.raises(AIProviderResponseError):
        asyncio.run(
            provider.chat(
                ChatRequest(messages=[ChatMessage(role="user", content="Hi.")])
            )
        )


def test_factory_rejects_ai_disabled_by_default(monkeypatch):
    monkeypatch.delenv("ARENAHUB_AI_ENABLED", raising=False)
    settings = Settings(_env_file=None)

    assert settings.ai_enabled is False
    with pytest.raises(AIProviderDisabledError):
        create_ai_provider(settings)


def test_unsupported_provider_is_refused_at_startup():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, ai_enabled=True, ai_provider="unknown")
