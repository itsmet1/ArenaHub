from ...config import Settings, get_settings
from .contracts import AIProvider
from .errors import AIProviderConfigurationError, AIProviderDisabledError
from .ollama import OllamaProvider


def create_ai_provider(settings: Settings | None = None) -> AIProvider:
    current_settings = settings or get_settings()
    if not current_settings.ai_enabled:
        raise AIProviderDisabledError()
    if current_settings.ai_provider != "ollama":
        raise AIProviderConfigurationError()

    return OllamaProvider(
        base_url=current_settings.ollama_base_url,
        model=current_settings.ollama_model,
        timeout_seconds=current_settings.ai_timeout_seconds,
    )
