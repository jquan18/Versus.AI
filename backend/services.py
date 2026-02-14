"""
Service registry — module-level globals populated by main.py lifespan.

MCP tools and other consumers import this module and access services at call time
(lazy access), so they get the fully-initialized instances without circular imports.
"""
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from backend.utils.test_orchestrator import TestOrchestrator
    from backend.utils.persona_repository import PersonaRepository
    from backend.utils.captcha.solver import CaptchaSolver
    from backend.utils.connection_manager import ConnectionManager
    from backend.utils.google_auth import GoogleAuthManager
    from backend.utils.telegram_notifier import TelegramNotifier

orchestrator: "TestOrchestrator | None" = None
persona_repository: "PersonaRepository | None" = None
captcha_solver: "CaptchaSolver | None" = None
connection_manager: "ConnectionManager | None" = None
auth_manager: "GoogleAuthManager | None" = None
notifier: "TelegramNotifier | None" = None
