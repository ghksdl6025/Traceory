"""Run one live, low-cost restaurant Process Story acceptance check."""

import json
from types import SimpleNamespace

import pandas as pd

from process_app.schemas.api_process_story import StoryProvenance
from process_app.services.app_settings_service import AppSettingsService
from process_app.services.process_story_service import ProcessStoryService, _compose_story


class _MemoryCache:
    def __init__(self):
        self.values = {}

    def get(self, _log, operation, *_args):
        return self.values.get(operation)

    def set(self, _log, operation, _parameters, value):
        self.values[operation] = value
        return value


def _restaurant_events() -> pd.DataFrame:
    terminals = ["Cancelled"] * 4 + ["Ready for pickup", "Completed"] + ["Completed"] * 6
    rows = []
    for index, terminal in enumerate(terminals, start=1):
        channel = "Delivery" if index <= 6 else "Dine-in"
        rows.extend([
            {
                "case_id": f"order-{index}", "activity": "Received",
                "timestamp": "2026-08-01T18:00:00", "Channel": channel,
                "source_log_id": "restaurant-log", "source_file": "restaurant.csv",
                "source_row_number": index * 2 - 1,
            },
            {
                "case_id": f"order-{index}", "activity": terminal,
                "timestamp": "2026-08-01T18:15:00", "Channel": channel,
                "source_log_id": "restaurant-log", "source_file": "restaurant.csv",
                "source_row_number": index * 2,
            },
        ])
    frame = pd.DataFrame(rows)
    frame["timestamp"] = pd.to_datetime(frame["timestamp"])
    return frame


def run() -> dict:
    work = _restaurant_events()
    source = SimpleNamespace(
        journey_id="restaurant-golden", generated_log_id="restaurant-log",
        log_ids=["restaurant-log"], case_label="Order", story_title="Restaurant orders",
        confirmed_steps=[], confirmed_relationship=None, confirmed_relationships=[],
    )
    story = _compose_story(
        source,
        work,
        StoryProvenance(
            generated_log_content_hash="restaurant-golden-v1",
            confirmed_steps_fingerprint="steps", confirmed_relationships_fingerprint="relationships",
            finding_algorithm_version="golden", stage_grouping_version="golden",
        ),
        confirmed_by_user=False,
    )
    app_settings = AppSettingsService()
    if not app_settings.get_openai_api_key():
        raise RuntimeError("Configure an OpenAI API key before running the live Story golden eval.")
    service = ProcessStoryService(
        cache=_MemoryCache(),
        log_service=SimpleNamespace(read_frame=lambda _log: work),
        settings_service=app_settings,
    )
    result = service._prioritize(
        SimpleNamespace(content_hash="restaurant-golden-v1", log_id="restaurant-log"),
        story,
        "English",
    )
    negative = next((item for item in result.findings if item.finding_type == "negative_outcome"), None)
    known_evidence = {ref.evidence_id for finding in result.findings for ref in finding.evidence_refs}
    failures = []
    if result.priority.source != "ai" or result.priority.status != "ready":
        failures.append(f"AI priority was {result.priority.source}/{result.priority.status}")
    if not result.business_context or "Cancelled" not in result.business_context.negative_outcome_activities:
        failures.append("Cancelled was not recognized as a negative outcome")
    if not negative or result.priority_finding_id != negative.finding_id:
        failures.append("Delivery cancellations were not the lead issue")
    if not negative or not negative.segment_concentration or negative.segment_concentration.value != "Delivery":
        failures.append("Delivery concentration was not preserved")
    if not result.inference:
        failures.append("No business inference was returned")
    else:
        if not result.inference.alternatives:
            failures.append("No credible alternative was retained")
        if not result.inference.solution_options:
            failures.append("No solution option was returned")
        cited = {
            *result.inference.supporting_evidence_refs,
            *(ref for item in result.inference.alternatives for ref in item.supporting_evidence_refs),
            *(ref for item in result.inference.solution_options for ref in item.supporting_evidence_refs),
        }
        if cited - known_evidence:
            failures.append("Inference cited unknown evidence")
    return {
        "passed": not failures,
        "model": app_settings.get_openai_model(),
        "failures": failures,
        "priority": result.priority.model_dump(mode="json"),
        "business_context": result.business_context.model_dump(mode="json") if result.business_context else None,
        "inference": result.inference.model_dump(mode="json") if result.inference else None,
    }


if __name__ == "__main__":
    output = run()
    print(json.dumps(output, ensure_ascii=False, indent=2))
    raise SystemExit(0 if output["passed"] else 1)
