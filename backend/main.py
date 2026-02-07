"""
Versus.AI Backend - FastAPI application with WebSocket support.
"""
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from backend.config import get_settings
from backend.routers import personas_router, tests_router
from backend.utils.connection_manager import ConnectionManager
from backend.utils.persona_repository import PersonaRepository
from backend.utils.test_orchestrator import TestOrchestrator
from backend.routers.tests import init_test_router

# Global connection manager
manager = ConnectionManager()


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

    # Load default personas if table is empty
    repository = PersonaRepository()
    loaded_count = repository.load_default_personas()
    if loaded_count > 0:
        logger.info(f"Loaded {loaded_count} default personas")

    # Initialize test orchestrator
    orchestrator = TestOrchestrator(manager)
    init_test_router(orchestrator, repository)
    logger.info("Test orchestrator initialized")

    yield

    # Shutdown
    logger.info("Shutting down Versus.AI Backend")


# Create FastAPI app
app = FastAPI(
    title="Versus.AI API",
    description="Autonomous Mystery Shopper - AI Persona Swarm for Mobile Signup Testing",
    version="3.1.0",
    lifespan=lifespan
)

# Add CORS middleware (allow all origins for development)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify exact origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(personas_router)
app.include_router(tests_router)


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
