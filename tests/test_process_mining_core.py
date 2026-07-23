import hashlib
import json

import pytest

from tools.event_log_tools import load_log
from tools.process_mining_core import discover_dfg, variant_counts


@pytest.mark.parametrize(
    ("path", "events", "cases", "variants", "edges", "expected_hash"),
    [
        (
            "data/sample_log2.csv",
            6630,
            500,
            275,
            278,
            "14ea2f057c3325700ce8bd58fa9ee6034ba4aaefc940b022ef3bf85b5dbc6776",
        ),
        (
            "data/sample_log3.csv",
            16341,
            4620,
            39,
            35,
            "6ed61e7834b1d9211816e24674bade4f020a99e165d38df284401d9064ff911b",
        ),
    ],
)
def test_direct_calculations_match_validated_pm4py_reference(
    path,
    events,
    cases,
    variants,
    edges,
    expected_hash,
):
    df = load_log(path)
    variant_data = variant_counts(df)
    frequency, performance, starts, ends = discover_dfg(df)
    payload = {
        "variants": [[list(key), value] for key, value in sorted(variant_data.items())],
        "frequency": [[list(key), value] for key, value in sorted(frequency.items())],
        "performance": [
            [
                list(key),
                {name: round(value, 9) for name, value in sorted(metrics.items())},
            ]
            for key, metrics in sorted(performance.items())
        ],
        "starts": sorted(starts.items()),
        "ends": sorted(ends.items()),
    }
    digest = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()

    assert len(df) == events
    assert df["case_id"].nunique() == cases
    assert len(variant_data) == variants
    assert len(frequency) == edges
    assert sum(frequency.values()) == events - cases
    assert sum(starts.values()) == cases
    assert sum(ends.values()) == cases
    assert digest == expected_hash
