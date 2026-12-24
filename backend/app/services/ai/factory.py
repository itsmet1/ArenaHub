from ...config import Settings
from .contracts import AIProvider
from .errors import AIProviderConfigurationError, AIProviderDisabledError
from .ollama import OllamaProvider


def create_ai_provider(settings: Settings) -> AIProvider:
    if not settings.ai_enabled:
        raise AIProviderDisabledError()
    if settings.ai_provider != "ollama":
        raise AIProviderConfigurationError()
    return OllamaProvider(
        base_url=settings.ollama_base_url,
        model=settings.ollama_model,
        timeout_seconds=settings.ai_timeout_seconds,
        context_tokens=settings.ollama_context_tokens,
        max_answer_tokens=settings.ai_max_answer_tokens,
    )
