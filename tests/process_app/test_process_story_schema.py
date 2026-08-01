from process_app.schemas.api_process_story import ProcessStory


def test_process_story_validates_machine_resolvable_findings_and_defaults():
    story = ProcessStory.model_validate(
        {
            "journey_id": "journey-1",
            "generated_log_id": "log-1",
            "title": "Order delivery story",
            "summary": "Orders usually move from order to delivery.",
            "lifecycle_status": "ready",
            "perspective": {
                "case_label": "Order",
                "case_id_source": "orders.Order No",
                "activity_source": "confirmed journey steps",
                "timestamp_source": "confirmed journey steps",
                "confirmed_by_user": True,
            },
            "scope": {
                "source_log_ids": ["orders", "shipments"],
                "case_count": 2,
                "event_count": 6,
            },
            "confidence": {
                "level": "high",
                "score": 0.9,
                "reasons": ["Confirmed mappings were used."],
            },
            "stages": [
                {
                    "stage_id": "ordered",
                    "label": "Order received",
                    "activity_names": ["Ordered"],
                    "position": 1,
                    "case_count": 2,
                    "event_count": 2,
                    "is_start": True,
                    "grouping_source": "deterministic",
                }
            ],
            "transitions": [
                {
                    "transition_id": "ordered-to-delivered",
                    "source_stage_id": "ordered",
                    "target_stage_id": "delivered",
                    "case_count": 2,
                    "event_count": 2,
                    "median_waiting_seconds": 7200.0,
                }
            ],
            "findings": [
                {
                    "finding_id": "wait-1",
                    "finding_type": "long_wait",
                    "title": "Orders waited before delivery",
                    "observed_fact": "One order waited 12 hours.",
                    "severity": "important",
                    "rank_score": 0.8,
                    "confidence": {
                        "level": "high",
                        "score": 0.9,
                        "reasons": ["Timestamps are available."],
                    },
                    "affected_case_count": 1,
                    "affected_case_ids": ["O-1"],
                    "stage_ids": ["ordered", "delivered"],
                    "evidence_refs": [
                        {
                            "evidence_id": "event-1",
                            "source_type": "event_log",
                            "label": "Delivery timestamp for O-1",
                            "source_log_id": "shipments",
                            "case_id": "O-1",
                            "source_filename": "shipments.xlsx",
                            "source_row_number": 4,
                            "event_index": 2,
                            "value": 43200.0,
                        }
                    ],
                },
                {
                    "finding_id": "rework-1",
                    "finding_type": "rework",
                    "title": "One order returned to review",
                    "observed_fact": "Order O-2 repeated review.",
                    "severity": "notice",
                    "rank_score": 0.4,
                    "confidence": {
                        "level": "medium",
                        "score": 0.7,
                        "reasons": ["The activity sequence repeats."],
                    },
                    "affected_case_count": 1,
                    "affected_case_ids": ["O-2"],
                    "stage_ids": ["ordered"],
                    "evidence_refs": [
                        {
                            "evidence_id": "event-2",
                            "source_type": "event_log",
                            "label": "Repeated review for O-2",
                            "case_id": "O-2",
                        }
                    ],
                },
            ],
            "provenance": {
                "generated_log_content_hash": "log-hash",
                "confirmed_steps_fingerprint": "steps-hash",
                "confirmed_relationships_fingerprint": "relationships-hash",
                "finding_algorithm_version": "1.0",
                "stage_grouping_version": "1.0",
            },
            "generated_at": "2026-07-27T12:00:00Z",
        }
    )

    serialized = story.model_dump(mode="json")

    assert serialized["schema_version"] == "1.0"
    assert serialized["primary_path_stage_ids"] == []
    assert serialized["branch_stage_ids"] == []
    assert serialized["suggested_questions"] == []
    assert serialized["limitations"] == []
    assert [finding["finding_type"] for finding in serialized["findings"]] == [
        "long_wait",
        "rework",
    ]
    assert serialized["findings"][0]["evidence_refs"][0]["source_type"] == "event_log"
    assert "analysis_id" not in serialized
