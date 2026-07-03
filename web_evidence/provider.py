from typing import Protocol

from web_evidence.schemas import (
    ExternalWebEvidenceResult,
    ExternalWebSearchRequest,
)


class WebEvidenceProvider(Protocol):
    """Interface for external web evidence providers.

    Implementations may use search APIs, browser tools, or enterprise knowledge APIs.
    Tests should use a mock provider.
    """

    provider_name: str

    def search(
        self,
        request: ExternalWebSearchRequest,
    ) -> ExternalWebEvidenceResult:
        ...