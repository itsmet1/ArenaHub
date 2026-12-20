from typing import Literal

import httpx
from pydantic import BaseModel, Field, ValidationError

from .contracts import ChatRequest, ChatResponse
from .errors import (
    AIProviderConnectionError,
    AIProviderHTTPError,
    AIProviderResponseError,
    AIProviderTimeoutError,
)


class _OllamaAssistantMessage(BaseModel):
    role: Literal["assistant"]
    content: str


class _OllamaChatResponse(BaseModel):
    model: str = Field(min_length=1)
    message: _OllamaAssistantMessage


class OllamaProvider:
    def __init__(
        self,
        base_url: str,
        model: str,
        timeout_seconds: float,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._timeout_seconds = timeout_seconds
        self._transport = transport

    async def chat(self, request: ChatRequest) -> ChatResponse:
        payload = {
            "model": self._model,
            "messages": [message.model_dump() for message in request.messages],
            "stream": False,
        }
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout_seconds,
                transport=self._transport,
            ) as client:
                response = await client.post(f"{self._base_url}/api/chat", json=payload)
            response.raise_for_status()
        except httpx.TimeoutException as exc:
            raise AIProviderTimeoutError() from exc
        except httpx.HTTPStatusError as exc:
            raise AIProviderHTTPError(exc.response.status_code) from exc
        except httpx.RequestError as exc:
            raise AIProviderConnectionError() from exc

        try:
            provider_response = _OllamaChatResponse.model_validate(response.json())
        except (ValueError, ValidationError) as exc:
            raise AIProviderResponseError() from exc

        return ChatResponse(
            model=provider_response.model,
            content=provider_response.message.content,
        )
