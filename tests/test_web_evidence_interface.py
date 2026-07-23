from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from web_evidence.mock_provider import MockWebEvidenceProvider
from web_evidence.schemas import (
    ExternalWebEvidenceItem,
    ExternalWebSearchRequest,
)


def test_external_web_evidence_item_requires_proof_and_quality_fields():
    item = ExternalWebEvidenceItem(
        title="Example source",
        url="https://example.com/source",
        source_name="Example",
        snippet="Example external evidence snippet.",
        proof="This source supports the claim because it discusses the requested topic.",
        citation_label="example-source",
        source_category="vendor_or_consulting",
        domain_relevance="medium",
        evidence_strength="low",
        should_use_as_evidence=True,
        limitations=["Example test source."],
    )

    assert item.source_type == "external_web"
    assert item.proof
    assert item.source_category == "vendor_or_consulting"
    assert item.domain_relevance == "medium"
    assert item.evidence_strength == "low"
    assert item.should_use_as_evidence is True
    assert item.limitations == ["Example test source."]


def test_external_web_evidence_item_defaults_quality_fields():
    item = ExternalWebEvidenceItem(
        title="Example source",
        url="https://example.com/source",
        snippet="Example external evidence snippet.",
        proof="Example proof.",
    )

    assert item.source_type == "external_web"
    assert item.source_category == "unknown"
    assert item.domain_relevance == "medium"
    assert item.evidence_strength == "medium"
    assert item.should_use_as_evidence is True
    assert item.limitations == []


def test_mock_web_evidence_provider_returns_external_web_evidence():
    provider = MockWebEvidenceProvider()

    request = ExternalWebSearchRequest(
        query="shipment delay root causes",
        objective="Find shipment delay root-cause best practices.",
        reason_internal_evidence_is_insufficient=(
            "Internal policy only defines SLA thresholds."
        ),
        required_source_type="reputable logistics source",
    )

    result = provider.search(request)

    assert result.status == "completed"
    assert result.provider_name == "mock_web_evidence_provider"
    assert len(result.items) == 1

    item = result.items[0]

    assert item.source_type == "external_web"
    assert item.url
    assert item.proof
    assert item.citation_label == "mock-web-1"
    assert item.source_category
    assert item.domain_relevance in {"low", "medium", "high"}
    assert item.evidence_strength in {"low", "medium", "high"}
    assert item.should_use_as_evidence is True


def test_mock_web_evidence_provider_handles_empty_query():
    provider = MockWebEvidenceProvider()

    request = ExternalWebSearchRequest(
        query="",
        objective="",
        reason_internal_evidence_is_insufficient="Missing context.",
    )

    result = provider.search(request)

    assert result.status == "no_results"
    assert result.items == []