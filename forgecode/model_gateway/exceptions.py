from forgecode.core.exceptions import ModelGatewayError


class ModelProviderError(ModelGatewayError):
    """An error returned by an inference provider."""

    code = "model_provider_error"

    def __init__(
        self,
        message: str,
        *,
        transient: bool = False,
    ) -> None:
        super().__init__(message)
        self.transient = transient


class ModelResponseError(ModelProviderError):
    """The provider returned an invalid or unusable response."""

    code = "model_response_error"
