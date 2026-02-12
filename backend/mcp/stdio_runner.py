"""
Standalone STDIO entry point for MCP.

Usage:
    python -m backend.mcp.stdio_runner

This initializes services independently (no FastAPI server required)
and runs the MCP server over STDIO transport — suitable for Claude Desktop
and other MCP clients that communicate via stdin/stdout.
"""
import asyncio
import logging
import sys
import os

# Ensure the project root is on the path
project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if project_root not in sys.path:
    sys.path.insert(0, project_root)


async def _init_services():
    """Initialize backend services for standalone STDIO mode."""
    from backend.config import get_settings
    from backend import services as svc_registry
    from backend.utils.persona_repository import PersonaRepository
    from backend.utils.connection_manager import ConnectionManager
    from backend.utils.test_orchestrator import TestOrchestrator

    settings = get_settings()

    logging.basicConfig(
        level=getattr(logging, settings.LOG_LEVEL),
        format=settings.LOG_FORMAT,
        stream=sys.stderr,  # Log to stderr so stdout stays clean for MCP
    )
    logger = logging.getLogger(__name__)

    # Core services
    manager = ConnectionManager()
    repository = PersonaRepository()
    repository.load_default_personas()
    orchestrator = TestOrchestrator(manager)

    # CAPTCHA solver (optional)
    captcha_solver = None
    if settings.CAPTCHA_BYPASS_ENABLED:
        from backend.utils.captcha.solver import CaptchaSolver
        from backend.utils.captcha.providers import (
            FlareSolverrProvider, BrowserlessStealthProvider,
            CapSolverProvider, TwoCaptchaProvider,
        )

        captcha_solver = CaptchaSolver()

        if settings.FLARESOLVERR_ENABLED:
            captcha_solver.register_provider(
                FlareSolverrProvider(
                    api_url=settings.FLARESOLVERR_URL,
                    timeout_ms=settings.FLARESOLVERR_TIMEOUT,
                )
            )
        if settings.BROWSERLESS_ENABLED:
            captcha_solver.register_provider(
                BrowserlessStealthProvider(
                    ws_endpoint=settings.BROWSERLESS_WS_URL,
                    token=settings.BROWSERLESS_TOKEN,
                )
            )
        if settings.CAPSOLVER_ENABLED and settings.CAPSOLVER_API_KEY:
            captcha_solver.register_provider(
                CapSolverProvider(api_key=settings.CAPSOLVER_API_KEY)
            )
        if settings.TWO_CAPTCHA_ENABLED and settings.TWO_CAPTCHA_API_KEY:
            captcha_solver.register_provider(
                TwoCaptchaProvider(api_key=settings.TWO_CAPTCHA_API_KEY)
            )

        orchestrator.captcha_solver = captcha_solver

    # Populate registry
    svc_registry.orchestrator = orchestrator
    svc_registry.persona_repository = repository
    svc_registry.captcha_solver = captcha_solver
    svc_registry.connection_manager = manager

    logger.info("STDIO MCP services initialized")


def main():
    """Run the MCP server over STDIO transport."""
    asyncio.run(_init_services())

    from backend.mcp.server import mcp
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
