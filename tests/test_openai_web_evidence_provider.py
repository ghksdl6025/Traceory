from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import os

import pytest

from web_evidence.openai_provider import OpenAIWebEvidenceProvider
from web_evidence.schemas import ExternalWebSearchRequest


@pytest.mark.skipif(
    os.getenv("RUN_OPENAI_WEB_INTEGRATION") != "1",
    reason="OpenAI web evidence integration test is opt-in.",
)
def test_openai_web_evidence_provider_live_search():
    provider = OpenAIWebEvidenceProvider()

    request = ExternalWebSearchRequest(
        query="common shipment delay root causes warehouse fulfillment",
        objective="Find external evidence about shipment delay root causes.",
        reason_internal_evidence_is_insufficient=(
            "Internal policy only defines SLA thresholds."
        ),
        required_source_type="reputable logistics or operations source",
        max_results=3,
    )

    result = provider.search(request)

    assert result.provider_name == "openai_web_search"
    assert result.status in {"completed", "no_results"}
    if result.status == "completed":
        assert result.items
        assert result.items[0].source_type == "external_web"
        assert result.items[0].provenance