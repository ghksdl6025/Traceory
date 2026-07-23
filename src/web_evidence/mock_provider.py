from web_evidence.schemas import (
    ExternalWebEvidenceItem,
    ExternalWebEvidenceResult,
    ExternalWebSearchRequest,
)


class MockWebEvidenceProvider:
    """Deterministic mock provider for tests and local demos.

    This does not access the internet.
    """

    provider_name = "mock_web_evidence_provider"

    def search(
        self,
        request: ExternalWebSearchRequest,
    ) -> ExternalWebEvidenceResult:
        if not request.query.strip():
            return ExternalWebEvidenceResult(
                request=request,
                items=[],
                provider_name=self.provider_name,
                status="no_results",
            )

        return ExternalWebEvidenceResult(
            request=request,
            items=[
                    ExternalWebEvidenceItem(
                        title="Mock source on shipment delay root causes",
                        url="https://example.com/mock-shipment-delay-root-causes",
                        source_name="Example Mock Source",
                        snippet="Mock shipment delay evidence.",
                        proof="Mock proof for local tests. Not real web evidence.",
                        citation_label="mock-web-1",
                        source_category="vendor_or_consulting",
                        domain_relevance="medium",
                        evidence_strength="low",
                        should_use_as_evidence=True,
                        limitations=["Mock provider result; not real web evidence."],
                    )
            ],
            provider_name=self.provider_name,
            status="completed",
        )