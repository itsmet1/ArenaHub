class AIProviderError(Exception):
    """Base error for provider-independent AI service failures."""


class AIProviderDisabledError(AIProviderError):
    def __init__(self) -> None:
        super().__init__("AI is disabled.")


class AIProviderConfigurationError(AIProviderError):
    def __init__(self) -> None:
        super().__init__("The configured AI provider is not supported.")


class AIProviderConnectionError(AIProviderError):
    def __init__(self) -> None:
        super().__init__("Unable to connect to the AI provider.")


class AIProviderTimeoutError(AIProviderError):
    def __init__(self) -> None:
        super().__init__("The AI provider request timed out.")


class AIProviderHTTPError(AIProviderError):
    def __init__(self, status_code: int) -> None:
        self.status_code = status_code
        super().__init__(f"The AI provider returned HTTP status {status_code}.")


class AIProviderResponseError(AIProviderError):
    def __init__(self) -> None:
        super().__init__("The AI provider returned an invalid response.")
