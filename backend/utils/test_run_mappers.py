from datetime import datetime, timezone
from typing import Any, Dict, Optional


def build_test_run_record(test_id: str, config: Dict[str, Any], user_id: Optional[str] = None) -> Dict[str, Any]:
    return {
        "id": test_id,
        "user_id": user_id,
        "status": "running",
        "targets": config.get("targets", []),
        "control_target_id": config.get("control_target_id"),
        "network_profile": config.get("network_profile", "4G"),
        "device_profile": config.get("device_profile", "Mobile"),
        "ai_instruction": config.get("ai_instruction"),
        "locale": config.get("locale", "en-US"),
        "enabled_persona_ids": config.get("enabled_persona_ids", []),
        "started_at": datetime.now(timezone.utc).isoformat(),
    }
