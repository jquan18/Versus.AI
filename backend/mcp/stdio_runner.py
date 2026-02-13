"""
Standalone STDIO entry point for MCP.

Usage:
    python -m backend.mcp.stdio_runner

This initializes services independently (no FastAPI server required)
and runs the MCP server over STDIO transport — suitable for Claude Desktop
and other MCP clients that communicate via stdin/stdout.
"""
import sys
import os

# CRITICAL: Suppress all warnings immediately to prevent pollution of stdout (which breaks MCP JSON-RPC)
import warnings
warnings.simplefilter("ignore")

# Also suppress specific categories that might slip through
warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", category=UserWarning)
warnings.filterwarnings("ignore", module="pyiceberg")
warnings.filterwarnings("ignore", module="pydantic")

# Redirect stdout to stderr for all imports to catch any "print" statements in 3rd party libs
# This is a nuclear option but necessary for robust MCP stdio transport
class StderrRedirect:
    def __enter__(self):
        self.old_stdout = sys.stdout
        self.old_stderr = sys.stderr

        # Open devnull
        self._devnull = open(os.devnull, 'w')

        # Redirect both to devnull to be absolutely safe
        sys.stdout = self._devnull
        sys.stderr = self._devnull
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        sys.stdout = self.old_stdout
        sys.stderr = self.old_stderr
        self._devnull.close()

# Wrap all top-level imports and setup in the redirector
with StderrRedirect():
    import asyncio
    import logging

# Ensure the project root is on the path
project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if project_root not in sys.path:
    sys.path.insert(0, project_root)


# Redirect stdout to devnull temporarily if needed, but FastMCP handles stdio.
# However, we must ensure NOTHING prints to stdout before mcp.run()


async def _init_services():
    """Initialize backend services for standalone STDIO mode."""
    from backend.config import get_settings
    from backend import services as svc_registry
    from backend.utils.persona_repository import PersonaRepository
    from backend.utils.connection_manager import ConnectionManager
    from backend.utils.test_orchestrator import TestOrchestrator

    settings = get_settings()

    # FORCE all logging to stderr
    # This is critical because some libraries (like docket/fastmcp) might default to stdout
    root_logger = logging.getLogger()
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)

    stderr_handler = logging.StreamHandler(sys.stderr)
    stderr_handler.setFormatter(logging.Formatter(settings.LOG_FORMAT))
    root_logger.addHandler(stderr_handler)
    root_logger.setLevel(getattr(logging, settings.LOG_LEVEL))

    # Explicitly silence or redirect chatty libraries
    for lib in ["docket", "fastmcp", "uvicorn", "watchfiles"]:
        lib_logger = logging.getLogger(lib)
        lib_logger.handlers = []
        lib_logger.addHandler(stderr_handler)
        lib_logger.propagate = False
        lib_logger.setLevel(getattr(logging, settings.LOG_LEVEL))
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
    # Wrap initialization in stderr redirect to silence all logs/warnings
    with StderrRedirect():
        asyncio.run(_init_services())

        # Import server/FastMCP here while still silenced
        # FastMCP might print a banner on import/init
        from backend.mcp.server import mcp

    # Now run the server with clean stdout
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
