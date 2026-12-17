import pandas as pd

from src.features import make_examples


def test_future_event_sets_positive_label_and_past_counts_are_causal():
    base = 1_700_000_000_000
    catalog = pd.DataFrame([
        {"id": "anchor", "event_time_ms": base, "magnitude": 4.5, "latitude": 35.0, "longitude": -117.0, "depth_km": 10.0, "event_type": "earthquake"},
        {"id": "past", "event_time_ms": base - 30 * 60 * 1000, "magnitude": 2.8, "latitude": 35.1, "longitude": -117.0, "depth_km": 8.0, "event_type": "earthquake"},
        {"id": "future", "event_time_ms": base + 2 * 60 * 60 * 1000, "magnitude": 3.0, "latitude": 35.2, "longitude": -117.0, "depth_km": 9.0, "event_type": "earthquake"},
        {"id": "too_far", "event_time_ms": base + 3 * 60 * 60 * 1000, "magnitude": 4.0, "latitude": 38.0, "longitude": -117.0, "depth_km": 9.0, "event_type": "earthquake"},
    ])

    result = make_examples(catalog, anchor_indices=[0], include_label=True)
    row = result.iloc[0]

    assert int(row["label"]) == 1
    assert int(row["recent_count_1h"]) == 1


def test_no_future_event_sets_negative_label():
    base = 1_700_000_000_000
    catalog = pd.DataFrame([
        {"id": "anchor", "event_time_ms": base, "magnitude": 4.5, "latitude": 35.0, "longitude": -117.0, "depth_km": 10.0, "event_type": "earthquake"},
        {"id": "future_small", "event_time_ms": base + 2 * 60 * 60 * 1000, "magnitude": 2.0, "latitude": 35.1, "longitude": -117.0, "depth_km": 9.0, "event_type": "earthquake"},
    ])

    result = make_examples(catalog, anchor_indices=[0], include_label=True)
    assert int(result.iloc[0]["label"]) == 0
