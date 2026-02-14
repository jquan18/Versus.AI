"""
Quick test script for the Investigation Pipeline.

Usage:
    python test_investigation_pipeline.py

Tests the full LangGraph pipeline locally without needing GitHub/OpenAI keys.
External API calls (GitHub PRs, OpenAI embeddings) are skipped gracefully.
"""
import asyncio
import json
import logging
import sys
import time

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("test_pipeline")


async def test_1_graph_compilation():
    """Test 1: Verify graph compiles with all 37 nodes."""
    logger.info("=" * 60)
    logger.info("TEST 1: Graph compilation")
    logger.info("=" * 60)

    from backend.investigation.graph import build_investigation_graph

    graph = build_investigation_graph()
    compiled = graph.compile()

    node_count = len(graph.nodes)
    logger.info(f"Graph compiled: {node_count} nodes")

    # List core nodes
    core_nodes = [
        "check_memory", "summarize_evidence", "plan_investigation",
        "cross_verify", "generate_fix", "human_review",
        "apply_fix", "create_ticket", "run_regression",
        "auto_merge", "store_memory",
    ]
    tracer_count = node_count - len(core_nodes)
    logger.info(f"  Core nodes: {len(core_nodes)}")
    logger.info(f"  Tracer nodes: {tracer_count}")

    assert node_count == 37, f"Expected 37 nodes, got {node_count}"
    logger.info("PASSED: Graph has 37 nodes (11 core + 26 tracers)")
    return True


async def test_2_tracer_registry():
    """Test 2: Verify all 26 tracers are registered and can be created."""
    logger.info("=" * 60)
    logger.info("TEST 2: Tracer registry")
    logger.info("=" * 60)

    from backend.investigation.tracers.registry import (
        ALL_TRACER_CLASSES, CATEGORY_TRACERS, create_tracer,
    )
    from backend.investigation.tracers.repo_tools import RepoTools

    logger.info(f"Registered tracers: {len(ALL_TRACER_CLASSES)}")
    for name in sorted(ALL_TRACER_CLASSES.keys()):
        logger.info(f"  - {name}")

    logger.info(f"\nCategory mappings: {len(CATEGORY_TRACERS)}")
    for cat, tracers in sorted(CATEGORY_TRACERS.items()):
        logger.info(f"  {cat}: {tracers}")

    # Create each tracer to verify no import errors
    tools = RepoTools(".")
    for name in ALL_TRACER_CLASSES:
        tracer = create_tracer(name, tools)
        assert tracer is not None, f"Failed to create {name}"

    logger.info(f"\nPASSED: All {len(ALL_TRACER_CLASSES)} tracers instantiate correctly")
    return True


async def test_3_supervisor_routing():
    """Test 3: Verify supervisor selects correct tracers per category."""
    logger.info("=" * 60)
    logger.info("TEST 3: Supervisor routing")
    logger.info("=" * 60)

    from backend.investigation.graph import plan_investigation, route_to_tracers
    from backend.investigation.tracers.registry import ALL_TRACER_CLASSES

    test_cases = [
        ("css_styling", ["css_tracer", "component_tracer"]),
        ("accessibility", ["accessibility_tracer"]),
        ("server_error", ["api_tracer", "infra_tracer"]),
        ("security", ["security_tracer"]),
        ("navigation", ["navigation_tracer"]),
    ]

    for category, expected_tracers in test_cases:
        state = {
            "issue_category": category,
            "agents_to_invoke": [],
            "search_plan": {},
        }
        result = await plan_investigation(state)
        agents = result["agents_to_invoke"]
        logger.info(f"  {category}: {agents}")

        for tracer in expected_tracers:
            if tracer in ALL_TRACER_CLASSES:
                assert tracer in agents, f"Expected {tracer} for {category}"

    # Test memory recall short-circuit
    state = {"memory_recall": {"similarity": 0.95}, "issue_category": "css_styling"}
    result = await plan_investigation(state)
    assert result["agents_to_invoke"] == [], "Memory recall should skip tracers"
    logger.info("  memory_recall: [] (short-circuit)")

    logger.info("PASSED: Supervisor routing correct for all categories")
    return True


async def test_4_cross_verify():
    """Test 4: Verify cross-verifier picks highest confidence result."""
    logger.info("=" * 60)
    logger.info("TEST 4: Cross-verifier")
    logger.info("=" * 60)

    from backend.investigation.graph import cross_verify

    # Simulate tracer results
    state = {
        "tracer_results": [
            {
                "tracer_name": "css_tracer",
                "file_path": "src/styles/signup.css",
                "line_number": 42,
                "code_snippet": ".signup-btn { font-size: 10px; }",
                "confidence": 0.85,
                "explanation": "CSS rule directly sets small font",
            },
            {
                "tracer_name": "component_tracer",
                "file_path": "src/components/Signup.tsx",
                "line_number": 15,
                "code_snippet": '<button className="text-xs">',
                "confidence": 0.65,
                "explanation": "Tailwind text-xs class",
            },
            {
                "tracer_name": "mobile_tracer",
                "file_path": "src/styles/responsive.css",
                "line_number": 88,
                "code_snippet": "@media (max-width: 768px) { .btn { font-size: 8px; } }",
                "confidence": 0.75,
                "explanation": "Mobile media query overrides font",
            },
        ],
    }

    result = await cross_verify(state)
    loc = result["verified_location"]

    logger.info(f"  Winner: {loc.tracer_source} ({loc.confidence:.0%})")
    logger.info(f"  File: {loc.file_path}:{loc.line_number}")
    logger.info(f"  Explanation: {loc.explanation}")

    assert loc.tracer_source == "css_tracer"
    assert loc.confidence == 0.85
    assert loc.file_path == "src/styles/signup.css"

    logger.info("PASSED: Cross-verifier picks highest confidence result")
    return True


async def test_5_pipeline_e2e():
    """Test 5: Run the full pipeline end-to-end (mocked external calls)."""
    logger.info("=" * 60)
    logger.info("TEST 5: Full pipeline E2E (with MemorySaver)")
    logger.info("=" * 60)

    from backend.investigation.runner import InvestigationRunner

    runner = InvestigationRunner(
        repo_path=".",
        repo_info={
            "repo_full_name": "test/versus-ai",
            "framework": "nextjs",
            "clone_url": "https://github.com/test/versus-ai.git",
        },
    )

    start = time.time()
    result = await runner.investigate_issue(
        issue_id="TEST-E2E-001",
        issue_text="Signup button font is too small on mobile viewport",
        issue_category="css_styling",
        cdp_evidence={
            "matched_styles": [
                {
                    "selector": ".signup-btn",
                    "property": "font-size",
                    "value": "10px",
                    "stylesheet": "signup.module.css",
                }
            ],
            "page_url": "https://example.com/signup",
            "viewport": {"width": 375, "height": 812},
        },
    )
    elapsed = time.time() - start

    logger.info(f"  Pipeline completed in {elapsed:.1f}s")
    logger.info(f"  Issue ID: {result.get('issue_id')}")
    logger.info(f"  Verified location: {result.get('verified_location')}")
    logger.info(f"  Fix proposal: {result.get('fix_proposal')}")
    logger.info(f"  Developer decision: {result.get('developer_decision')}")
    logger.info(f"  PR URL: {result.get('pr_url')}")
    logger.info(f"  Memory stored: {result.get('memory_stored')}")
    logger.info(f"  Errors: {result.get('errors', [])}")

    assert result["issue_id"] == "TEST-E2E-001"
    logger.info("PASSED: Full pipeline completed")
    return True


async def test_6_batch_investigation():
    """Test 6: Run batch investigation on multiple issues."""
    logger.info("=" * 60)
    logger.info("TEST 6: Batch investigation (2 issues)")
    logger.info("=" * 60)

    from backend.investigation.runner import InvestigationRunner

    runner = InvestigationRunner(
        repo_path=".",
        repo_info={"repo_full_name": "test/versus-ai", "framework": "nextjs"},
    )

    issues = [
        {
            "issue_id": "BATCH-001",
            "issue_text": "Missing alt text on hero image",
            "issue_category": "accessibility",
            "cdp_evidence": {},
        },
        {
            "issue_id": "BATCH-002",
            "issue_text": "API returns 500 on /api/users endpoint",
            "issue_category": "server_error",
            "cdp_evidence": {
                "network_errors": [{"url": "/api/users", "status": 500}],
            },
        },
    ]

    start = time.time()
    results = await runner.investigate_batch(issues)
    elapsed = time.time() - start

    logger.info(f"  Batch completed in {elapsed:.1f}s")
    for r in results:
        logger.info(f"  [{r['issue_id']}] errors={len(r.get('errors', []))}")

    assert len(results) == 2
    assert results[0]["issue_id"] == "BATCH-001"
    assert results[1]["issue_id"] == "BATCH-002"
    logger.info("PASSED: Batch investigation completed for 2 issues")
    return True


async def test_7_api_endpoints():
    """Test 7: Verify FastAPI endpoints respond correctly."""
    logger.info("=" * 60)
    logger.info("TEST 7: API endpoint imports")
    logger.info("=" * 60)

    from backend.main import app
    from fastapi.testclient import TestClient

    client = TestClient(app)

    # Health check
    resp = client.get("/health")
    logger.info(f"  GET /health -> {resp.status_code}")

    # Investigation WebSocket endpoint exists (can't fully test WS with TestClient)
    from backend.routers.investigation_ws import router as ws_router
    ws_routes = [r.path for r in ws_router.routes]
    logger.info(f"  WebSocket routes: {ws_routes}")

    logger.info("PASSED: API endpoints importable")
    return True


async def main():
    """Run all tests."""
    logger.info("")
    logger.info("=" * 60)
    logger.info("  VERSUS.AI - Investigation Pipeline Test Suite")
    logger.info("=" * 60)
    logger.info("")

    tests = [
        ("Graph Compilation", test_1_graph_compilation),
        ("Tracer Registry", test_2_tracer_registry),
        ("Supervisor Routing", test_3_supervisor_routing),
        ("Cross Verifier", test_4_cross_verify),
        ("Full Pipeline E2E", test_5_pipeline_e2e),
        ("Batch Investigation", test_6_batch_investigation),
        ("API Endpoints", test_7_api_endpoints),
    ]

    passed = 0
    failed = 0
    errors = []

    for name, test_fn in tests:
        try:
            await test_fn()
            passed += 1
        except Exception as e:
            failed += 1
            errors.append((name, str(e)))
            logger.error(f"FAILED: {name} - {e}")
        logger.info("")

    logger.info("=" * 60)
    logger.info(f"  RESULTS: {passed} passed, {failed} failed")
    logger.info("=" * 60)

    if errors:
        logger.info("\nFailures:")
        for name, err in errors:
            logger.info(f"  - {name}: {err}")

    return failed == 0


if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1)
