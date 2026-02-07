"""
Entry point for Versus.AI Backend.
Sets the correct event loop policy on Windows BEFORE uvicorn creates its loop.
Usage: python run.py
"""
import sys
import asyncio
import os
import logging
import faulthandler

# Enable faulthandler to dump traceback on segfaults / native crashes
faulthandler.enable()

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

import uvicorn

if __name__ == "__main__":
    # Configure root logging to capture any uncaught errors
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)-8s [%(name)s] %(message)s"
    )

    try:
        uvicorn.run(
            "backend.main:app",
            host="127.0.0.1",
            port=8000,
            # IMPORTANT: reload=True spawns a child process that creates its own
            # SelectorEventLoop, ignoring our ProactorEventLoop policy.
            # Disable reload so the ProactorEventLoop is used directly.
            reload=False,
        )
    except Exception as e:
        logging.error(f"Server crashed: {e}", exc_info=True)
        sys.exit(1)
