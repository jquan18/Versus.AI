import sys
import os
import asyncio

# Add project root to sys.path to allow running from backend directory
_project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(_project_root)

# Remove the script's own directory (backend/) from sys.path[0] so that
# ``import mcp`` inside third-party libs (fastmcp) resolves to the PyPI
# ``mcp`` package rather than the local ``backend/mcp`` sub-package.
_backend_dir = os.path.dirname(os.path.abspath(__file__))
if _backend_dir in sys.path:
    sys.path.remove(_backend_dir)

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        "backend.main:app",
        host="127.0.0.1",
        port=8000,
        reload=True,
        reload_dirs=["backend"],
        loop="asyncio",  # Use asyncio loop (ProactorEventLoop on Windows)
    )
