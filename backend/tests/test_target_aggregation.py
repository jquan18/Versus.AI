from backend.utils.target_aggregation import aggregate_by_target


def test_aggregate_by_target_with_control():
    targets = [
        {"id": "t1", "url": "https://a.com", "is_control": True},
        {"id": "t2", "url": "https://b.com"},
    ]
    results = [
        {"target_id": "t1", "completed": True},
        {"target_id": "t1", "completed": False},
        {"target_id": "t2", "completed": True},
    ]

    summary = aggregate_by_target(results, targets, control_target_id="t1")

    assert summary["targets"]["t1"]["completion_rate"] == 0.5
    assert summary["targets"]["t2"]["completion_rate"] == 1.0
    assert summary["targets"]["t2"]["delta_vs_control"] == 0.5
