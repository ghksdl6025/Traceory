from web_evidence.cached_provider import CachedWebEvidenceProvider
from web_evidence.schemas import ExternalWebEvidenceResult, ExternalWebSearchRequest


class FakeProvider:
    provider_name = "fake"
    model = "test-model"

    def __init__(self):
        self.calls = 0

    def search(self, request):
        self.calls += 1
        return ExternalWebEvidenceResult(
            request=request,
            provider_name=self.provider_name,
            status="no_results",
        )


def test_web_evidence_cache_reuses_identical_request(tmp_path):
    provider = FakeProvider()
    cached = CachedWebEvidenceProvider(provider, tmp_path, ttl_seconds=60)
    request = ExternalWebSearchRequest(
        query="shipment delays",
        objective="Find causes",
        reason_internal_evidence_is_insufficient="External context required",
    )

    assert cached.search(request).provider_metadata["cache"] == "miss"
    assert cached.search(request).provider_metadata["cache"] == "hit"
    assert provider.calls == 1
