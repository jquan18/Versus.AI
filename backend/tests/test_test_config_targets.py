import pytest
from pydantic import ValidationError

from backend.models.test_config import TestConfig, TestTarget


def test_targets_required():
    with pytest.raises(ValidationError):
        TestConfig(
            targets=[],
            enabled_persona_ids=["margaret_67_retiree"],
        )


def test_control_target_must_exist():
    with pytest.raises(ValidationError):
        TestConfig(
            targets=[TestTarget(id="t1", url="https://example.com")],
            control_target_id="missing",
            enabled_persona_ids=["margaret_67_retiree"],
        )


def test_only_one_control_allowed():
    with pytest.raises(ValidationError):
        TestConfig(
            targets=[
                TestTarget(id="t1", url="https://a.com", is_control=True),
                TestTarget(id="t2", url="https://b.com", is_control=True),
            ],
            enabled_persona_ids=["margaret_67_retiree"],
        )


def test_control_target_id_cannot_conflict_with_is_control():
    with pytest.raises(ValidationError):
        TestConfig(
            targets=[
                TestTarget(id="t1", url="https://a.com", is_control=True),
                TestTarget(id="t2", url="https://b.com"),
            ],
            control_target_id="t2",
            enabled_persona_ids=["margaret_67_retiree"],
        )
