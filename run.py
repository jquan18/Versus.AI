"""
Entry point for Versus.AI Backend.
Sets the correct event loop policy on Windows BEFORE uvicorn creates its loop.
Usage: python run.py
"""
import sys
import asyncio
import os

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        "backend.main:app",
        host="127.0.0.1",
        port=8000,
        # IMPORTANT: reload=True spawns a child process that creates its own
        # SelectorEventLoop, ignoring our ProactorEventLoop policy.
        # Disable reload so the ProactorEventLoop is used directly.
        reload=False,
    )
