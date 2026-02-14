import pytest
from pydantic import ValidationError

from backend.models.test_config import AgentUpdate


def test_agent_update_requires_target_id():
    with pytest.raises(ValidationError):
        AgentUpdate(
            persona="Margaret",
            site="https://a.com",
            timestamp="2026-02-14T00:00:00Z",
            current_url="https://a.com",
            screenshot="data:image/png;base64,xyz",
            thought="...",
            metric_value=5,
            metric_name="frustration",
            step_number=1,
        )
