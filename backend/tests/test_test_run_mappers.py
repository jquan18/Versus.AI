from backend.utils.test_run_mappers import build_test_run_record


def test_build_test_run_record_targets():
    config = {
        "targets": [{"id": "t1", "url": "https://a.com"}],
        "enabled_persona_ids": ["margaret_67_retiree"],
    }
    record = build_test_run_record("test-id", config, user_id="user")
    assert record["targets"][0]["id"] == "t1"
