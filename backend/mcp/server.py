"""
FastMCP server instance and tool registration.

All tools are registered via @mcp.tool() decorators in the tools/ subpackage.
Importing the tool modules triggers registration.
"""
from fastmcp import FastMCP

mcp = FastMCP(
    "Versus.AI",
    instructions=(
        "Versus.AI is an autonomous UX testing platform that uses AI persona agents "
        "to evaluate website signup flows. You can start competitive tests, monitor "
        "progress, review results, browse detected issues, and manage test personas. "
        "Use list_personas to see available agents, then start_test to run a comparison."
    ),
)

# Import tool modules to trigger @mcp.tool() registration
import backend.mcp.tools.test_tools      # noqa: F401, E402
import backend.mcp.tools.persona_tools   # noqa: F401, E402
import backend.mcp.tools.issue_tools     # noqa: F401, E402
import backend.mcp.tools.system_tools    # noqa: F401, E402
import backend.mcp.tools.fix_tools       # noqa: F401, E402
import backend.mcp.tools.ci_tools       # noqa: F401, E402
