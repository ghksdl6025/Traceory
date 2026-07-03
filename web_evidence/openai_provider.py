import json
from typing import Any

from openai import OpenAI

from web_evidence.schemas import (
    ExternalWebEvidenceItem,
    ExternalWebEvidenceResult,
    ExternalWebSearchRequest,
)


class OpenAIWebEvidenceProvider:
    """Real external web evidence provider using OpenAI Responses API web_search."""

    provider_name = "openai_web_search"

    def __init__(
        self,
        *,
        model: str = "gpt-5.5",
        max_results: int = 5,
        force_search: bool = True,
    ) -> None:
        self.client = OpenAI()
        self.model = model
        self.max_results = max_results
        self.force_search = force_search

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
                provider_metadata={
                    "reason": "empty_query",
                },
            )

        try:
            prompt = self._build_prompt(request)

            response = self.client.responses.create(
                model=self.model,
                tools=[
                    {
                        "type": "web_search",
                    }
                ],
                tool_choice="required" if self.force_search else "auto",
                include=["web_search_call.action.sources"],
                input=prompt,
            )

            response_payload = self._response_to_dict(response)
            items = self._parse_response_to_evidence_items(response)
            web_search_calls = self._extract_web_search_calls(response_payload)
            web_search_sources = self._extract_web_search_sources(web_search_calls)

            return ExternalWebEvidenceResult(
                request=request,
                items=items,
                provider_name=self.provider_name,
                status="completed" if items else "no_results",
                provider_metadata={
                    "response_id": response_payload.get("id"),
                    "model": self.model,
                    "force_search": self.force_search,
                    "web_search_call_count": len(web_search_calls),
                    "web_search_sources": web_search_sources,
                    "output_item_types": [
                        item.get("type")
                        for item in response_payload.get("output", [])
                        if isinstance(item, dict)
                    ],
                },
            )

        except Exception as exc:
            return ExternalWebEvidenceResult(
                request=request,
                items=[],
                provider_name=self.provider_name,
                status="failed",
                error=str(exc),
                provider_metadata={
                    "model": self.model,
                    "force_search": self.force_search,
                },
            )

    def _build_prompt(self, request: ExternalWebSearchRequest) -> str:
        max_results = request.max_results or self.max_results

        return (
                "Return a compact JSON object only with this schema:\n"
                "{\n"
                '  "items": [\n'
                "    {\n"
                '      "title": "source title",\n'
                '      "url": "source url",\n'
                '      "source_name": "publisher or site name",\n'
                '      "snippet": "short evidence summary",\n'
                '      "proof": "why this source supports the evidence claim",\n'
                '      "citation_label": "short label",\n'
                '      "source_category": "official_company | regulator | standards_body | industry_association | academic | reputable_news | vendor_or_consulting | documentation | community_forum | wiki_or_encyclopedia | unknown",\n'
                '      "domain_relevance": "low | medium | high",\n'
                '      "evidence_strength": "low | medium | high",\n'
                '      "should_use_as_evidence": true,\n'
                '      "limitations": ["short limitation if any"]\n'
                "    }\n"
                "  ]\n"
                "}\n\n"
                "Select sources dynamically based on the query, objective, required source type, "
                "and the reason internal evidence is insufficient. "
                "Do not rely on fixed preferred-domain lists. "
                "Prefer sources that are authoritative for the current business/process domain. "
                "Community forums and encyclopedias may appear in raw search metadata, but only "
                "include them as evidence items if they are clearly useful and explicitly marked "
                "with limitations. "
        )

    def _parse_response_to_evidence_items(
        self,
        response: Any,
    ) -> list[ExternalWebEvidenceItem]:
        output_text = getattr(response, "output_text", None)

        if not output_text:
            return []

        payload = self._load_json_object(output_text)
        raw_items = payload.get("items", [])

        items: list[ExternalWebEvidenceItem] = []

        for raw_item in raw_items:
            if not isinstance(raw_item, dict):
                continue
            
            title = raw_item.get("title")
            url = raw_item.get("url")
            snippet = raw_item.get("snippet")

            if not title or not url or not snippet:
                continue

            proof = (
                raw_item.get("proof")
                or raw_item.get("proof")
                or "OpenAI web search returned this item as relevant exteranal evidence."
            )

            try:
                item = ExternalWebEvidenceItem(
                    title=raw_item["title"],
                    url=raw_item["url"],
                    source_name=raw_item.get("source_name"),
                    snippet=raw_item["snippet"],
                    proof=proof,
                    citation_label=raw_item.get("citation_label"),
                    source_category=raw_item.get("source_category", "unknown"),
                    domain_relevance=raw_item.get("domain_relevance", "medium"),
                    evidence_strength=raw_item.get("evidence_strength", "medium"),
                    should_use_as_evidence=raw_item.get("should_use_as_evidence", True),
                    limitations=raw_item.get("limitations", [])
                )
            except KeyError:
                continue
            
            if item.should_use_as_evidence:
                items.append(item)

        return items

    def _load_json_object(self, text: str) -> dict[str, Any]:
        cleaned = text.strip()

        if cleaned.startswith("```json"):
            cleaned = cleaned.removeprefix("```json").removesuffix("```").strip()
        elif cleaned.startswith("```"):
            cleaned = cleaned.removeprefix("```").removesuffix("```").strip()

        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            return {
                "items": [
                    {
                        "title": "OpenAI web search response",
                        "url": "unknown",
                        "source_name": "OpenAI web_search",
                        "snippet": cleaned,
                        "proof": (
                            "The provider returned a non-JSON web-grounded response. "
                            "Review manually before using as evidence."
                        ),
                        "citation_label": "openai-web-response",
                    }
                ]
            }

    def _response_to_dict(self, response: Any) -> dict[str, Any]:
        if hasattr(response, "model_dump"):
            return response.model_dump(mode="json")

        if hasattr(response, "to_dict"):
            return response.to_dict()

        return {}

    def _extract_web_search_calls(
        self,
        response_payload: dict[str, Any],
    ) -> list[dict[str, Any]]:
        output = response_payload.get("output", [])

        if not isinstance(output, list):
            return []

        return [
            item
            for item in output
            if isinstance(item, dict) and item.get("type") == "web_search_call"
        ]

    def _extract_web_search_sources(
        self,
        web_search_calls: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        sources: list[dict[str, Any]] = []

        for call in web_search_calls:
            action = call.get("action")

            if not isinstance(action, dict):
                continue

            raw_sources = action.get("sources", [])

            if not isinstance(raw_sources, list):
                continue

            for source in raw_sources:
                if isinstance(source, dict):
                    sources.append(source)

        return sources