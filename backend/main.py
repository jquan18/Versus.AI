"""
Versus.AI Backend - FastAPI application with WebSocket support.
"""
import sys
import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from backend.config import get_settings
from backend.routers import personas_router, tests_router, issues_router, fixes_router
from backend.utils.connection_manager import ConnectionManager
from backend.utils.persona_repository import PersonaRepository
from backend.utils.test_orchestrator import TestOrchestrator
from backend.routers.tests import init_test_router
from backend.utils.captcha.solver import CaptchaSolver
from backend.utils.captcha.providers import (
    FlareSolverrProvider, BrowserlessStealthProvider,
    CapSolverProvider, TwoCaptchaProvider, AIVisionProvider,
    SkyvernProvider,
)
from backend.routers.captcha import router as captcha_router, init_captcha_router
from backend.routers.fixes import init_fixes_router
from backend.routers.auth import router as auth_router, init_auth_router
from backend.routers.auth_github import router as auth_github_router
from backend.routers.projects import router as projects_router
from backend.routers.ci import router as ci_router
from backend.routers.investigation_ws import router as investigation_ws_router
from backend.utils.google_auth import GoogleAuthManager

# Global connection manager
manager = ConnectionManager()


async def _ensure_subprocess_support():
    """
    On Windows, ensure the current event loop can spawn subprocesses.
    If we're stuck on a SelectorEventLoop (e.g. uvicorn reloader child),
    swap in a fresh ProactorEventLoop.
    """
    if sys.platform != "win32":
        return

    loop = asyncio.get_running_loop()
    if isinstance(loop, asyncio.ProactorEventLoop):
        return  # Already good

    # We're on a SelectorEventLoop. The only reliable fix is to
    # replace the loop. This works because we're called at the very
    # start of the lifespan, before any tasks are scheduled.
    logger = logging.getLogger(__name__)
    logger.warning("Detected SelectorEventLoop — replacing with ProactorEventLoop for subprocess support")

    # Create a new ProactorEventLoop, copy the policy for future loops
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

    # We can't swap the running loop, but we CAN run the full subprocess
    # lifecycle (create + communicate) on a ProactorEventLoop in a thread.
    # Returning a Process object to the main loop doesn't work because its
    # internal transport/futures are bound to the thread's loop.
    import subprocess as _subprocess
    import threading
    from concurrent.futures import Future as _CFuture

    _original = asyncio.create_subprocess_exec
    _original_shell = asyncio.create_subprocess_shell

    # ── Helper: run full subprocess lifecycle on a ProactorEventLoop thread ──

    async def run_subprocess_shell(cmd, *, timeout=300, **kwargs):
        """Run a shell command on a ProactorEventLoop thread, return (stdout, stderr, returncode).

        This avoids the 'Future attached to a different loop' error by keeping
        the Process object on the same loop that created it.
        """
        cf: _CFuture = _CFuture()

        def _run():
            try:
                pro_loop = asyncio.new_event_loop()
                asyncio.set_event_loop(pro_loop)
                try:
                    async def _do():
                        proc = await _original_shell(cmd, **kwargs)
                        stdout, stderr = await asyncio.wait_for(
                            proc.communicate(), timeout=timeout
                        )
                        return stdout, stderr, proc.returncode

                    result = pro_loop.run_until_complete(_do())
                    cf.set_result(result)
                finally:
                    pro_loop.close()
            except Exception as e:
                cf.set_exception(e)

        thread = threading.Thread(target=_run, daemon=True)
        thread.start()
        # Wait without blocking the event loop
        while not cf.done():
            await asyncio.sleep(0.05)
        return cf.result()

    async def run_subprocess_exec(*args, timeout=300, **kwargs):
        """Run an exec command on a ProactorEventLoop thread, return (stdout, stderr, returncode)."""
        cf: _CFuture = _CFuture()

        def _run():
            try:
                pro_loop = asyncio.new_event_loop()
                asyncio.set_event_loop(pro_loop)
                try:
                    async def _do():
                        proc = await _original(*args, **kwargs)
                        stdout, stderr = await asyncio.wait_for(
                            proc.communicate(), timeout=timeout
                        )
                        return stdout, stderr, proc.returncode

                    result = pro_loop.run_until_complete(_do())
                    cf.set_result(result)
                finally:
                    pro_loop.close()
            except Exception as e:
                cf.set_exception(e)

        thread = threading.Thread(target=_run, daemon=True)
        thread.start()
        while not cf.done():
            await asyncio.sleep(0.05)
        return cf.result()

    # Expose helpers on the module for ci_pipeline, fixes, and other callers
    import backend.utils.ci_pipeline as _ci_mod
    _ci_mod._run_subprocess_shell = run_subprocess_shell
    _ci_mod._run_subprocess_exec = run_subprocess_exec

    import backend.routers.fixes as _fixes_mod
    _fixes_mod._run_subprocess_exec = run_subprocess_exec

    # ── Patch create_subprocess for callers that only need fire-and-forget ──
    # (e.g. chrome_launcher). These return a Process, so they must NOT call
    # .communicate() on the main loop. Long-lived processes (servers) are OK
    # because they only use .pid and _kill_process().

    async def _patched_create_subprocess_exec(*args, **kwargs):
        """Create subprocess on a ProactorEventLoop thread (fire-and-forget only)."""
        cf: _CFuture = _CFuture()

        def _run():
            try:
                pro_loop = asyncio.new_event_loop()
                asyncio.set_event_loop(pro_loop)
                try:
                    result = pro_loop.run_until_complete(_original(*args, **kwargs))
                    cf.set_result(result)
                    # Keep loop alive so the process transport works
                    pro_loop.run_forever()
                finally:
                    pro_loop.close()
            except Exception as e:
                if not cf.done():
                    cf.set_exception(e)

        thread = threading.Thread(target=_run, daemon=True)
        thread.start()
        while not cf.done():
            await asyncio.sleep(0.01)
        return cf.result()

    async def _patched_create_subprocess_shell(*args, **kwargs):
        """Create subprocess shell on a ProactorEventLoop thread (fire-and-forget only)."""
        cf: _CFuture = _CFuture()

        def _run():
            try:
                pro_loop = asyncio.new_event_loop()
                asyncio.set_event_loop(pro_loop)
                try:
                    result = pro_loop.run_until_complete(_original_shell(*args, **kwargs))
                    cf.set_result(result)
                    # Keep loop alive so the process transport works
                    pro_loop.run_forever()
                finally:
                    pro_loop.close()
            except Exception as e:
                if not cf.done():
                    cf.set_exception(e)

        thread = threading.Thread(target=_run, daemon=True)
        thread.start()
        while not cf.done():
            await asyncio.sleep(0.01)
        return cf.result()

    asyncio.create_subprocess_exec = _patched_create_subprocess_exec
    asyncio.create_subprocess_shell = _patched_create_subprocess_shell
    logger.info("Patched asyncio subprocess for Windows SelectorEventLoop compatibility")


def _patch_browser_use_paint_order():
    """
    Monkey patch browser_use paint_order to handle AttributeError gracefully.

    Fixes: AttributeError: 'Rect' object has no attribute 'send'
    This error occurs when bounds values are coroutines or have property issues.
    Instead of crashing, we gracefully skip paint order calculation.
    """
    logger = logging.getLogger(__name__)
    try:
        from browser_use.dom.serializer import paint_order

        # Patch the calculate_paint_order method to catch AttributeError
        _OriginalPaintOrderRemoverInit = paint_order.PaintOrderRemover.__init__
        _OriginalCalculatePaintOrder = paint_order.PaintOrderRemover.calculate_paint_order

        def safe_calculate_paint_order(self, *args, **kwargs):
            try:
                return _OriginalCalculatePaintOrder(self, *args, **kwargs)
            except AttributeError as e:
                # Log the error but don't crash - paint order is optimization, not critical
                if "'Rect' object has no attribute 'send'" in str(e) or 'send' in str(e):
                    logger.debug(f"Skipping paint order calculation due to Rect attribute error: {e}")
                else:
                    logger.warning(f"Skipping paint order calculation due to AttributeError: {e}")
                # Return None to skip paint order processing
                return None
            except (TypeError, ValueError) as e:
                logger.warning(f"Skipping paint order calculation due to {type(e).__name__}: {e}")
                return None

        paint_order.PaintOrderRemover.calculate_paint_order = safe_calculate_paint_order

        # Also patch RectUnionPure methods to handle errors gracefully
        _OriginalRectUnionContains = paint_order.RectUnionPure.contains

        def safe_rect_union_contains(self, r):
            try:
                return _OriginalRectUnionContains(self, r)
            except (AttributeError, TypeError) as e:
                logger.debug(f"RectUnionPure.contains() error: {e}, returning False")
                return False

        paint_order.RectUnionPure.contains = safe_rect_union_contains

        # Patch Rect.intersects method
        _OriginalRectIntersects = paint_order.Rect.intersects

        def safe_rect_intersects(self, other):
            try:
                return _OriginalRectIntersects(self, other)
            except (AttributeError, TypeError) as e:
                logger.debug(f"Rect.intersects() error: {e}, returning False")
                return False

        paint_order.Rect.intersects = safe_rect_intersects

        logger.info("Applied browser_use paint_order safety patch")
        return True

    except Exception as e:
        logger.warning(f"Could not patch browser_use paint_order: {e}")
        return False


def _patch_openai_json_parsing():
    """
    Monkey patch browser-use OpenAI chat to handle trailing characters in JSON responses.
    
    Fixes: "Invalid JSON: trailing characters" errors from MaynorAPI proxy.
    The proxy may not fully support response_format=json_schema, causing the model
    to add trailing text after valid JSON. This patch strips trailing content before
    Pydantic validation.
    """
    logger = logging.getLogger(__name__)
    try:
        import json
        from browser_use.llm.openai import chat as openai_chat
        from pydantic import ValidationError
        
        _original_ainvoke = openai_chat.ChatOpenAI.ainvoke
        
        async def _patched_ainvoke(self, messages, output_format=None, **kwargs):
            """Patched ainvoke that handles JSON trailing characters."""
            try:
                # Try original implementation first
                return await _original_ainvoke(self, messages, output_format=output_format, **kwargs)
            except Exception as e:
                error_msg = str(e).lower()
                # Check if this is a JSON parsing error with trailing characters
                if ('trailing' in error_msg or 'invalid json' in error_msg or 'json' in error_msg) and output_format:
                    logger.warning(f"OpenAI JSON parsing failed ({str(e)[:100]}), attempting to clean JSON...")
                    
                    try:
                        from backend.utils.openai_compat import normalize_chat_completion_kwargs
                        # Call the underlying OpenAI API again to get raw response
                        # Use dont_force_structured_output to get raw text
                        normalized_kwargs = normalize_chat_completion_kwargs(self.model, dict(kwargs))
                        # Some browser_use call paths pass through non-OpenAI kwargs (e.g. CDP session_id).
                        # OpenAI client will reject unknown kwargs, so strip the common offenders.
                        normalized_kwargs.pop("session_id", None)
                        normalized_kwargs.pop("cdp_session_id", None)
                        normalized_kwargs.pop("cdp_client", None)
                        raw_response = await self.get_client().chat.completions.create(
                            model=self.model,
                            messages=openai_chat.OpenAIMessageSerializer.serialize_messages(messages),
                            temperature=self.temperature,
                            **normalized_kwargs
                        )
                        
                        if not raw_response.choices or not raw_response.choices[0].message.content:
                            raise ValueError("No content in fallback response")
                        
                        content = raw_response.choices[0].message.content
                        
                        # Strip markdown code blocks
                        if '```json' in content:
                            content = content.split('```json')[1]
                            if '```' in content:
                                content = content.split('```')[0]
                        elif '```' in content:
                            content = content.split('```')[1]
                            if '```' in content:
                                content = content.split('```')[0]
                        
                        content = content.strip()

                        # Extract the first JSON object even if there's leading/trailing text.
                        first_brace = content.find('{')
                        if first_brace > 0:
                            content = content[first_brace:]
                        
                        # Try parsing as-is first
                        try:
                            parsed_data = json.loads(content)
                            from browser_use.llm.views import ChatInvokeCompletion
                            parsed = output_format.model_validate(parsed_data)
                            usage = self._get_usage(raw_response) if hasattr(self, '_get_usage') else None
                            logger.info("Successfully recovered from JSON trailing characters error")
                            return ChatInvokeCompletion(
                                completion=parsed,
                                usage=usage,
                                stop_reason=raw_response.choices[0].finish_reason if raw_response.choices else None,
                            )
                        except json.JSONDecodeError:
                            # Find balanced JSON by counting braces, then parse only that slice.
                            brace_count = 0
                            start_pos = content.find('{')
                            if start_pos < 0:
                                raise

                            last_valid_pos = -1
                            for i, char in enumerate(content[start_pos:], start=start_pos):
                                if char == '{':
                                    brace_count += 1
                                elif char == '}':
                                    brace_count -= 1
                                    if brace_count == 0:
                                        last_valid_pos = i + 1
                                        break

                            if last_valid_pos > start_pos:
                                json_slice = content[start_pos:last_valid_pos]
                                parsed_data = json.loads(json_slice)
                                from browser_use.llm.views import ChatInvokeCompletion
                                parsed = output_format.model_validate(parsed_data)
                                usage = self._get_usage(raw_response) if hasattr(self, '_get_usage') else None
                                logger.info("Successfully recovered from JSON trailing characters error (balanced braces)")
                                return ChatInvokeCompletion(
                                    completion=parsed,
                                    usage=usage,
                                    stop_reason=raw_response.choices[0].finish_reason if raw_response.choices else None,
                                )
                    except Exception as recovery_error:
                        logger.warning(f"JSON recovery attempt failed: {recovery_error}")
                
                # Re-raise original error if recovery failed or not applicable
                raise
        
        openai_chat.ChatOpenAI.ainvoke = _patched_ainvoke
        logger.info("Applied browser_use OpenAI JSON parsing safety patch")
        return True
        
    except Exception as e:
        logger.warning(f"Could not patch browser_use OpenAI JSON parsing: {e}")
        return False


def _patch_browser_use_screenshot_capture():
    """
    Monkey patch browser_use BrowserSession.get_browser_state_summary to avoid
    screenshot capture in state reads.

    Rationale:
    - In CDP-attached real Chrome sessions, ScreenshotWatchdog can intermittently
      time out and spam TimeoutError traces, even when the agent can continue.
    - We prioritize stable state extraction over screenshot-based observability.
    """
    logger = logging.getLogger(__name__)
    try:
        from browser_use.browser.session import BrowserSession

        _original_get_state = BrowserSession.get_browser_state_summary

        async def _patched_get_browser_state_summary(
            self,
            include_screenshot: bool = True,
            cached: bool = False,
            include_recent_events: bool = False,
        ):
            # Force screenshot off to avoid ScreenshotWatchdog timeout failures.
            return await _original_get_state(
                self,
                include_screenshot=False,
                cached=cached,
                include_recent_events=include_recent_events,
            )

        BrowserSession.get_browser_state_summary = _patched_get_browser_state_summary
        logger.info("Applied browser_use screenshot timeout safety patch")
        return True

    except Exception as e:
        logger.warning(f"Could not patch browser_use screenshot capture: {e}")
        return False


def _patch_browser_use_signal_handler():
    """
    Monkey patch browser_use SignalHandler to kill tracked Chrome processes
    before os._exit() on Windows Ctrl+C.

    browser_use registers a Windows SIGINT handler that calls os._exit(0),
    which bypasses all Python cleanup (lifespan, finally blocks, atexit).
    This patch injects Chrome cleanup into that exit path.
    """
    logger = logging.getLogger(__name__)
    try:
        from browser_use.utils import SignalHandler
        from backend.utils.chrome_launcher import kill_all_tracked_chrome

        _original_register = SignalHandler.register

        def _patched_register(self):
            # Wrap the custom_exit_callback to include Chrome cleanup
            original_callback = self.custom_exit_callback

            def _cleanup_and_exit():
                kill_all_tracked_chrome()
                if original_callback:
                    original_callback()

            self.custom_exit_callback = _cleanup_and_exit
            _original_register(self)

        SignalHandler.register = _patched_register
        logger.info("Applied browser_use signal handler Chrome cleanup patch")
        return True

    except Exception as e:
        logger.warning(f"Could not patch browser_use signal handler: {e}")
        return False


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan manager for startup and shutdown events.
    """
    # Configure logging
    settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.LOG_LEVEL),
        format=settings.LOG_FORMAT
    )
    logger = logging.getLogger(__name__)

    # Startup
    logger.info(f"Starting Versus.AI Backend (DEBUG={settings.DEBUG})")

    # Ensure subprocess support on Windows (patch if needed)
    await _ensure_subprocess_support()

    # Patch browser_use paint_order to handle corrupted Rect values
    _patch_browser_use_paint_order()
    
    # Patch browser_use OpenAI JSON parsing to handle trailing characters from MaynorAPI
    _patch_openai_json_parsing()

    # Patch browser_use screenshot state capture to avoid watchdog timeout exceptions
    _patch_browser_use_screenshot_capture()

    # Patch browser_use signal handler to kill Chrome on Windows Ctrl+C
    _patch_browser_use_signal_handler()

    # Load default personas if table is empty
    repository = PersonaRepository()
    loaded_count = repository.load_default_personas()
    if loaded_count > 0:
        logger.info(f"Loaded {loaded_count} default personas")

    # Initialize Telegram notifier
    notifier = None
    if settings.TELEGRAM_ENABLED:
        from backend.utils.telegram_notifier import TelegramNotifier
        notifier = TelegramNotifier(websocket_broadcast=manager.broadcast)
        logger.info("Telegram notifier initialized")

    # Initialize test orchestrator
    orchestrator = TestOrchestrator(manager, notifier=notifier)
    init_test_router(orchestrator, repository)
    init_fixes_router(orchestrator)
    logger.info("Test orchestrator initialized")

    # Initialize CAPTCHA solver
    captcha_solver = None
    if settings.CAPTCHA_BYPASS_ENABLED:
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

        if settings.AI_VISION_CAPTCHA_ENABLED:
            # Reuse existing MaynorAPI client for vision
            from openai import AsyncOpenAI
            vision_client = AsyncOpenAI(
                api_key=settings.get_maynor_api_key(),
                base_url=settings.MAYNOR_BASE_URL + "/v1",
            ) if settings.get_maynor_api_key() else None
            if vision_client:
                captcha_solver.register_provider(AIVisionProvider(llm_client=vision_client))

        if settings.SKYVERN_ENABLED and settings.SKYVERN_API_KEY:
            captcha_solver.register_provider(
                SkyvernProvider(
                    api_key=settings.SKYVERN_API_KEY,
                    api_url=settings.SKYVERN_API_URL,
                )
            )

        init_captcha_router(captcha_solver)
        logger.info(f"CAPTCHA bypass enabled with {len(captcha_solver._providers)} providers")

    # Pass captcha_solver to orchestrator
    orchestrator.captcha_solver = captcha_solver

    # Initialize Google Auth manager (pre-login for CAPTCHA bypass)
    auth_manager = None
    if settings.GOOGLE_AUTH_ENABLED:
        auth_manager = GoogleAuthManager()
        init_auth_router(auth_manager)
        logger.info("Google Auth manager initialized")

    # Populate service registry for MCP tools (and any other consumers)
    from backend import services as svc_registry
    svc_registry.orchestrator = orchestrator
    svc_registry.persona_repository = repository
    svc_registry.captcha_solver = captcha_solver
    svc_registry.connection_manager = manager
    svc_registry.auth_manager = auth_manager
    svc_registry.notifier = notifier
    logger.info("Service registry populated")

    # Start MCP session manager (must wrap the yield so its task group stays alive)
    from backend.mcp import mcp_http_app
    async with mcp_http_app.router.lifespan_context(app):
        logger.info("MCP server initialized at /mcp")
        try:
            yield
        finally:
            from backend.utils.chrome_launcher import kill_all_tracked_chrome

            # 1. Kill all Chrome browsers IMMEDIATELY (user wants instant window close)
            kill_all_tracked_chrome()
            logger.info("Killed all tracked Chrome processes")

            # 2. Signal orchestrator to skip slow summary generation
            orchestrator._shutting_down = True

            # 3. Cancel active test tasks
            for test_id, record in list(orchestrator.active_tests.items()):
                task = record.get("task_handle")
                if task and not task.done():
                    task.cancel()
                    logger.info(f"Cancelling active test {test_id}")

            # 4. Brief wait for task cleanup (temp profiles, state), hard cap 5s
            cancelled = [r["task_handle"] for r in orchestrator.active_tests.values()
                         if r.get("task_handle") and not r["task_handle"].done()]
            if cancelled:
                _, pending = await asyncio.wait(cancelled, timeout=5)
                if pending:
                    logger.warning(f"{len(pending)} test task(s) did not finish in 5s, forcing exit")
                    for t in pending:
                        t.cancel()
                else:
                    logger.info(f"Cleaned up {len(cancelled)} active test(s)")

            # 5. Close Google Auth browser if open
            if auth_manager:
                try:
                    await auth_manager.close()
                except Exception as e:
                    logger.warning(f"Auth manager cleanup error: {e}")

            # 6. Final safety net
            kill_all_tracked_chrome()
            logger.info("Shutting down Versus.AI Backend")


# Create FastAPI app
app = FastAPI(
    title="Versus.AI API",
    description="Autonomous Mystery Shopper - AI Persona Swarm for Mobile Signup Testing",
    version="3.1.0",
    lifespan=lifespan
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(personas_router)
app.include_router(tests_router)
app.include_router(issues_router)
app.include_router(fixes_router)
app.include_router(captcha_router)
app.include_router(auth_router)
app.include_router(auth_github_router)
app.include_router(projects_router)
app.include_router(ci_router)
app.include_router(investigation_ws_router)

# Mount MCP (Model Context Protocol) server for AI agent access
from backend.mcp import mcp_http_app
app.mount("/mcp", mcp_http_app)


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "name": "Versus.AI API",
        "version": "3.1.0",
        "status": "running",
        "websocket_connections": manager.get_connection_count()
    }


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "websocket_connections": manager.get_connection_count()
    }


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """
    WebSocket endpoint for real-time agent updates.

    This is a broadcast-only channel: server pushes agent updates to clients.
    Clients should NOT send messages (they will be ignored).
    """
    logger = logging.getLogger(__name__)
    await manager.connect(websocket)
    try:
        # Keep connection alive by listening for messages
        # But don't act on them (broadcast-only channel)
        while True:
            # Receive messages to keep connection alive
            data = await websocket.receive_text()

            # Log for debugging only, don't echo back to prevent injection
            if get_settings().DEBUG:
                logger.debug(f"WebSocket received (ignored): {data[:100]}")

            # Don't echo back - this is a broadcast-only channel
            # Clients receive agent updates via ConnectionManager.broadcast()
            # No client-to-server commands allowed

    except WebSocketDisconnect:
        manager.disconnect(websocket)
        logger.info("WebSocket client disconnected")
    except Exception as e:
        logger.error(f"WebSocket error: {e}", exc_info=True)
        manager.disconnect(websocket)
