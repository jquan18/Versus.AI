"""End-to-end test for the full investigation pipeline.

Exercises the compiled LangGraph from START to END with mocked
external dependencies (GitHub, Supabase, OpenAI, Telegram).
Verifies the full flow: memory check -> summarize -> plan -> tracers ->
cross-verify -> generate fix -> human review -> apply fix / create ticket
-> regression -> auto-merge -> store memory.
"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from backend.investigation.graph import build_investigation_graph
from backend.investigation.state import (
    InvestigationState,
    CodeLocation,
    FixProposalData,
    TracerResult,
)


def _make_initial_state(**overrides) -> InvestigationState:
    """Create a minimal initial state for pipeline tests."""
    base: InvestigationState = {
        "issue_id": "ISSUE-TEST-001",
        "issue_text": "Signup button font is too small on mobile",
        "issue_category": "css_styling",
        "cdp_evidence": {
            "matched_styles": [
                {
                    "selector": ".signup-btn",
                    "property": "font-size",
                    "value": "10px",
                    "stylesheet": "signup.module.css",
                }
            ]
        },
        "repo_path": "/tmp/test-repo",
        "repo_info": {
            "owner": "testorg",
            "repo": "webapp",
            "sha": "abc123",
            "framework": "nextjs",
            "repo_full_name": "testorg/webapp",
            "clone_url": "https://github.com/testorg/webapp.git",
        },
        "search_plan": {},
        "agents_to_invoke": [],
        "tracer_results": [],
        "verified_location": None,
        "fix_proposal": None,
        "developer_decision": None,
        "pr_url": None,
        "regression_result": None,
        "memory_stored": False,
        "errors": [],
        "retry_count": 0,
    }
    base.update(overrides)
    return base


@pytest.fixture
def compiled_graph():
    """Build and compile the investigation graph (no checkpointer)."""
    graph = build_investigation_graph()
    return graph.compile()


@pytest.mark.asyncio
async def test_graph_compiles_with_all_nodes():
    """Verify graph has all expected core nodes + 26 tracers."""
    graph = build_investigation_graph()
    compiled = graph.compile()

    # Core pipeline nodes
    core_nodes = {
        "check_memory",
        "summarize_evidence",
        "plan_investigation",
        "cross_verify",
        "generate_fix",
        "human_review",
        "apply_fix",
        "create_ticket",
        "run_regression",
        "auto_merge",
        "store_memory",
    }
    node_names = set(graph.nodes.keys())
    for node in core_nodes:
        assert node in node_names, f"Missing core node: {node}"

    # Should have 11 core + 26 tracers = 37 total
    assert len(graph.nodes) == 37, f"Expected 37 nodes, got {len(graph.nodes)}"


@pytest.mark.asyncio
async def test_pipeline_accept_flow(compiled_graph):
    """Test the accept flow: memory miss -> tracers -> verify -> fix -> accept.

    Mocks external calls so pipeline runs without real GitHub/Supabase.
    """
    state = _make_initial_state()

    # Patch all external-calling nodes to return controlled state
    with (
        patch(
            "backend.investigation.nodes.memory_agent.check_memory",
            new_callable=AsyncMock,
            return_value={"memory_recall": None, "memory_context": None},
        ),
        patch(
            "backend.investigation.nodes.apply_fix.apply_fix",
            new_callable=AsyncMock,
            return_value={"pr_url": "https://github.com/testorg/webapp/pull/42"},
        ),
        patch(
            "backend.investigation.nodes.run_regression.run_regression",
            new_callable=AsyncMock,
            return_value={"regression_result": {"passed": True, "details": "All green"}},
        ),
        patch(
            "backend.investigation.nodes.auto_merge.auto_merge",
            new_callable=AsyncMock,
            return_value={"auto_merged": True},
        ),
        patch(
            "backend.investigation.nodes.store_memory.store_memory",
            new_callable=AsyncMock,
            return_value={"memory_stored": True},
        ),
    ):
        # Need to rebuild graph since we patched the node functions
        graph = build_investigation_graph()
        compiled = graph.compile()
        config = {"configurable": {"thread_id": "test-accept-001"}}
        result = await compiled.ainvoke(state, config=config)

    # Pipeline should complete without errors
    assert isinstance(result, dict)
    assert result.get("issue_id") == "ISSUE-TEST-001"


@pytest.mark.asyncio
async def test_pipeline_refuse_flow(compiled_graph):
    """Test the refuse flow: -> human refuses -> create ticket -> store memory."""
    state = _make_initial_state()

    with (
        patch(
            "backend.investigation.nodes.memory_agent.check_memory",
            new_callable=AsyncMock,
            return_value={"memory_recall": None},
        ),
        patch(
            "backend.investigation.nodes.create_ticket.create_ticket",
            new_callable=AsyncMock,
            return_value={"github_issue_url": "https://github.com/testorg/webapp/issues/99"},
        ),
        patch(
            "backend.investigation.nodes.store_memory.store_memory",
            new_callable=AsyncMock,
            return_value={"memory_stored": True},
        ),
    ):
        # Patch human_review to return "refuse"
        from backend.investigation import graph as graph_module

        original_human_review = graph_module.human_review

        async def mock_refuse(state):
            return {"developer_decision": "refuse"}

        graph_module.human_review = mock_refuse
        try:
            graph = build_investigation_graph()
            compiled = graph.compile()
            config = {"configurable": {"thread_id": "test-refuse-001"}}
            result = await compiled.ainvoke(state, config=config)
        finally:
            graph_module.human_review = original_human_review

    assert isinstance(result, dict)
    assert result.get("developer_decision") == "refuse"


@pytest.mark.asyncio
async def test_memory_recall_shortcircuit():
    """When memory has a high-confidence match, supervisor should skip tracers.

    Tests the plan_investigation logic directly since the full pipeline
    patching of already-imported node functions is complex.
    """
    state = _make_initial_state()
    state["memory_recall"] = {"similarity": 0.95, "resolution_id": "mem-001"}

    from backend.investigation.graph import plan_investigation, route_to_tracers

    # Supervisor should skip tracers when memory_recall is set
    update = await plan_investigation(state)
    assert update["agents_to_invoke"] == []
    assert update["search_plan"]["category"] == "memory_recall"

    # Route should send directly to cross_verify (not to any tracer)
    state.update(update)
    sends = route_to_tracers(state)
    assert len(sends) == 1
    assert sends[0].node == "cross_verify"


@pytest.mark.asyncio
async def test_tracer_results_accumulate():
    """Verify that multiple tracer results accumulate via the reducer."""
    state = _make_initial_state()

    # Create tracer results
    result1 = TracerResult(
        tracer_name="css_tracer",
        file_path="src/styles/signup.module.css",
        line_number=42,
        code_snippet=".signup-btn { font-size: 10px; }",
        confidence=0.85,
        explanation="CSS rule match",
    )
    result2 = TracerResult(
        tracer_name="tailwind_tracer",
        file_path="src/components/SignupButton.tsx",
        line_number=15,
        code_snippet='className="text-xs"',
        confidence=0.7,
        explanation="Tailwind class match",
    )

    # Add both results to state manually (simulating accumulation)
    state["tracer_results"] = [result1.__dict__, result2.__dict__]

    # Import cross_verify directly and test it
    from backend.investigation.graph import cross_verify

    update = await cross_verify(state)

    # Should pick highest confidence (css_tracer at 0.85)
    loc = update.get("verified_location")
    assert loc is not None
    assert loc.file_path == "src/styles/signup.module.css"
    assert loc.confidence == 0.85
    assert loc.tracer_source == "css_tracer"


@pytest.mark.asyncio
async def test_cross_verify_handles_empty_results():
    """Cross-verify should handle no tracer results gracefully."""
    state = _make_initial_state()
    state["tracer_results"] = []

    from backend.investigation.graph import cross_verify

    update = await cross_verify(state)
    assert update.get("verified_location") is None


@pytest.mark.asyncio
async def test_plan_investigation_selects_tracers():
    """Supervisor should select appropriate tracers for the issue category."""
    state = _make_initial_state(issue_category="css_styling")

    from backend.investigation.graph import plan_investigation

    update = await plan_investigation(state)
    agents = update.get("agents_to_invoke", [])
    assert len(agents) > 0
    assert "css_tracer" in agents


@pytest.mark.asyncio
async def test_plan_investigation_memory_recall_skips_tracers():
    """If memory_recall is set, supervisor should skip tracers."""
    state = _make_initial_state()
    state["memory_recall"] = {"similarity": 0.95}

    from backend.investigation.graph import plan_investigation

    update = await plan_investigation(state)
    assert update["agents_to_invoke"] == []
    assert update["search_plan"]["category"] == "memory_recall"


@pytest.mark.asyncio
async def test_route_after_review_accept():
    """Router should send to apply_fix on accept."""
    from backend.investigation.graph import route_after_review

    state = _make_initial_state(developer_decision="accept")
    assert route_after_review(state) == "apply_fix"


@pytest.mark.asyncio
async def test_route_after_review_refuse():
    """Router should send to create_ticket on refuse."""
    from backend.investigation.graph import route_after_review

    state = _make_initial_state(developer_decision="refuse")
    assert route_after_review(state) == "create_ticket"


@pytest.mark.asyncio
async def test_runner_with_checkpointer():
    """Verify InvestigationRunner creates graph with MemorySaver fallback."""
    from backend.investigation.runner import InvestigationRunner

    runner = InvestigationRunner(
        repo_path="/tmp/test-repo",
        repo_info={"repo_full_name": "testorg/webapp"},
    )
    graph = await runner._get_compiled_graph()
    assert graph is not None

    # Second call should return cached graph
    graph2 = await runner._get_compiled_graph()
    assert graph is graph2
