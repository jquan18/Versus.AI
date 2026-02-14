"""LangGraph investigation pipeline: Evidence -> Tracers -> Verify -> Fix -> END.

Post-decision flow (apply_fix, regression, merge, memory) is handled by
backend/routers/fixes.py _run_post_decision_pipeline() when the user
clicks Accept/Refuse in the dashboard.
"""
from __future__ import annotations

import json
import logging
from typing import Any

from langgraph.graph import StateGraph, START, END
from langgraph.types import Send, RetryPolicy

from backend.config import get_settings
from backend.investigation.state import (
    CodeLocation, FixProposalData, InvestigationState,
)
from backend.investigation.tracers.registry import (
    get_tracers_for_category, create_tracer, ALL_TRACER_CLASSES,
)
from backend.investigation.tracers.repo_tools import RepoTools

# Import node implementations used in the graph
from backend.investigation.nodes.memory_agent import check_memory

logger = logging.getLogger(__name__)

# Retry policy for tracer nodes (network/file I/O can be flaky)
TRACER_RETRY = RetryPolicy(
    max_attempts=3,
    initial_interval=1.0,
    backoff_factor=2.0,
)


# --- Node functions ---


async def summarize_evidence(state: InvestigationState) -> dict:
    """Extract high-value signals from CDP evidence and build strategy hints.

    Analyzes the raw cdp_evidence dict to produce:
    - evidence_signals: structured extraction of CSS rules, network errors, etc.
    - strategies: ordered list of investigation approaches for tracers
    - evidence_quality: score indicating how rich the evidence is (0-1)
    """
    evidence = state.get("cdp_evidence", {})
    issue_text = state.get("issue_text", "")
    issue_category = state.get("issue_category", "unknown")

    strategies = []
    evidence_signals = {}
    evidence_quality = 0.0

    # --- Extract CSS signals ---
    matched_rules = evidence.get("matched_css_rules", [])
    element_classes = evidence.get("element_classes", [])
    element_selector = evidence.get("element_selector", "")
    computed_styles = evidence.get("computed_styles", {})
    component_name = evidence.get("component_name")
    framework = evidence.get("framework")

    if matched_rules:
        # Extract stylesheet file hints from CSS rules
        stylesheet_files = set()
        source_locations = []
        for rule in matched_rules:
            url = rule.get("stylesheet_url", "")
            if url:
                stylesheet_files.add(url.split("?")[0].rsplit("/", 1)[-1])
            if rule.get("source_line") is not None:
                source_locations.append({
                    "file": url,
                    "line": rule["source_line"],
                    "property": rule.get("property_name", ""),
                    "value": rule.get("property_value", ""),
                })
        evidence_signals["stylesheet_files"] = list(stylesheet_files)
        evidence_signals["source_locations"] = source_locations[:20]
        strategies.append("css_rules_primary")
        evidence_quality += 0.3

    if element_classes:
        evidence_signals["element_classes"] = element_classes
        strategies.append("class_name_search")
        evidence_quality += 0.15

    if element_selector:
        evidence_signals["element_selector"] = element_selector
        strategies.append("selector_search")
        evidence_quality += 0.1

    if computed_styles:
        # Extract the most relevant styles (non-default values)
        evidence_signals["computed_styles"] = computed_styles
        strategies.append("property_value_search")
        evidence_quality += 0.1

    if component_name:
        evidence_signals["component_name"] = component_name
        strategies.append("component_search")
        evidence_quality += 0.15

    if framework:
        evidence_signals["framework"] = framework
        evidence_quality += 0.05

    # --- Extract network/API signals ---
    network_errors = evidence.get("network_errors", [])
    console_errors = evidence.get("console_errors", [])

    if network_errors:
        # Extract endpoint paths and status codes
        endpoints = []
        for err in network_errors:
            url = err.get("url", "")
            status = err.get("status")
            method = err.get("method", "")
            if url:
                # Extract path from URL
                from urllib.parse import urlparse
                try:
                    path = urlparse(url).path
                    endpoints.append({"path": path, "status": status, "method": method})
                except Exception:
                    endpoints.append({"url": url, "status": status})
        evidence_signals["failed_endpoints"] = endpoints[:10]
        strategies.append("endpoint_search")
        evidence_quality += 0.2

    if console_errors:
        # Extract error patterns (file references, function names)
        error_patterns = []
        for err in console_errors:
            err_str = err if isinstance(err, str) else str(err)
            error_patterns.append(err_str[:200])
        evidence_signals["console_errors"] = error_patterns[:10]
        strategies.append("error_pattern_search")
        evidence_quality += 0.1

    # --- Extract DOM/element signals ---
    dom_path = evidence.get("element_dom_path", "")
    element_tag = evidence.get("element_tag", "")
    element_text = evidence.get("element_text", "")

    if dom_path:
        evidence_signals["dom_path"] = dom_path
    if element_tag:
        evidence_signals["element_tag"] = element_tag
    if element_text:
        evidence_signals["element_text"] = element_text[:100]

    # --- Performance signals ---
    perf_entries = evidence.get("performance_entries", [])
    if perf_entries:
        evidence_signals["performance_entries"] = perf_entries[:5]
        strategies.append("performance_bottleneck_search")
        evidence_quality += 0.1

    # Cap at 1.0
    evidence_quality = min(evidence_quality, 1.0)

    # If no strategies from evidence, add fallback text-search strategies
    if not strategies:
        strategies = ["keyword_search", "file_tree_exploration"]
        logger.info(
            "No CDP evidence available for issue '%s', tracers will use text-search fallback",
            issue_text[:80],
        )

    logger.info(
        "Evidence summary: quality=%.2f, strategies=%s, signals=%d fields, category=%s",
        evidence_quality, strategies, len(evidence_signals), issue_category,
    )

    return {
        "search_plan": {
            "category": issue_category,
            "strategies": strategies,
            "evidence_signals": evidence_signals,
            "evidence_quality": evidence_quality,
        }
    }


async def plan_investigation(state: InvestigationState) -> dict:
    """Supervisor: analyze evidence and decide which tracers to invoke."""
    # Short-circuit if memory recalled a fix
    if state.get("memory_recall"):
        logger.info("Memory recall active, skipping tracers")
        return {
            "search_plan": {"category": "memory_recall", "strategies": []},
            "agents_to_invoke": [],
        }

    category = state.get("issue_category", "unknown")
    search_plan = state.get("search_plan", {})
    agents = get_tracers_for_category(category)

    # Merge category into existing search_plan (preserving evidence_signals from summarize_evidence)
    search_plan["category"] = category
    if not search_plan.get("strategies"):
        search_plan["strategies"] = []

    logger.info(
        "Investigation plan: category=%s, tracers=%s, evidence_quality=%.2f",
        category, agents,
        search_plan.get("evidence_quality", 0.0),
    )

    return {
        "search_plan": search_plan,
        "agents_to_invoke": agents,
    }


def make_tracer_node(tracer_name: str):
    """Factory: create a LangGraph node function for a specific tracer."""
    async def tracer_node(state: InvestigationState) -> dict:
        import time
        repo_path = state["repo_path"]
        evidence = state.get("cdp_evidence", {})
        search_plan = state.get("search_plan", {})

        # Log evidence availability for this tracer
        evidence_keys = [k for k, v in evidence.items() if v] if evidence else []
        logger.info(
            "Tracer %s starting (evidence_keys=%s, plan_strategies=%s)",
            tracer_name,
            evidence_keys[:10],
            search_plan.get("strategies", []),
        )

        t0 = time.monotonic()
        tools = RepoTools(repo_path)
        tracer = create_tracer(tracer_name, tools)

        try:
            result = await tracer.trace(
                issue_text=state["issue_text"],
                issue_category=state["issue_category"],
                cdp_evidence=evidence,
                search_plan=search_plan,
            )
            elapsed_ms = int((time.monotonic() - t0) * 1000)

            # Extract result info for logging
            r = result.__dict__ if hasattr(result, "__dict__") else result
            conf = r.get("confidence", 0) if isinstance(r, dict) else getattr(result, "confidence", 0)
            fpath = r.get("file_path", "") if isinstance(r, dict) else getattr(result, "file_path", "")
            err = r.get("error") if isinstance(r, dict) else getattr(result, "error", None)

            if err:
                logger.warning(
                    "Tracer %s finished in %dms with error: %s",
                    tracer_name, elapsed_ms, err,
                )
            elif conf > 0:
                logger.info(
                    "Tracer %s finished in %dms → %s (confidence=%.2f)",
                    tracer_name, elapsed_ms, fpath, conf,
                )
            else:
                logger.info(
                    "Tracer %s finished in %dms → no location found",
                    tracer_name, elapsed_ms,
                )

            return {"tracer_results": [result.__dict__ if hasattr(result, "__dict__") else result]}

        except Exception as e:
            elapsed_ms = int((time.monotonic() - t0) * 1000)
            logger.error(
                "Tracer %s FAILED in %dms: %s", tracer_name, elapsed_ms, e,
            )
            # Return a zero-confidence error result so other tracers still contribute
            return {"tracer_results": [{
                "tracer_name": tracer_name,
                "file_path": None,
                "line_number": None,
                "code_snippet": None,
                "confidence": 0.0,
                "explanation": "",
                "error": str(e),
            }]}

    tracer_node.__name__ = tracer_name
    return tracer_node


def route_to_tracers(state: InvestigationState):
    """Fan-out: send state to each tracer selected by the supervisor."""
    agents = state.get("agents_to_invoke", [])
    if not agents:
        # No tracers needed (e.g., memory recall) → skip to cross_verify
        return [Send("cross_verify", state)]
    return [Send(name, state) for name in agents if name in ALL_TRACER_CLASSES]


def _normalize_result(r) -> dict:
    """Convert a TracerResult (dict or dataclass) to a plain dict."""
    if isinstance(r, dict):
        return r
    return r.__dict__ if hasattr(r, "__dict__") else {}


async def cross_verify(state: InvestigationState) -> dict:
    """Validate tracer findings using multi-tracer consensus and code verification.

    Instead of simply picking the highest-confidence result, this:
    1. Groups results by file_path (tracers agreeing on the same file)
    2. Applies file-agreement bonus (multiple tracers pointing to same file)
    3. Validates the file exists in the repo
    4. Reads the actual code to verify the snippet is real
    5. Builds a final CodeLocation with combined confidence
    """
    # If memory recall already set a verified_location, keep it
    if state.get("memory_recall") and state.get("verified_location"):
        return {}

    results = state.get("tracer_results", [])
    if not results:
        logger.info("cross_verify: no tracer results")
        return {"verified_location": None}

    # Normalize all results to dicts and filter out errors/empty
    normalized = []
    for r in results:
        d = _normalize_result(r)
        conf = d.get("confidence", 0)
        fpath = d.get("file_path", "")
        if conf > 0 and fpath:
            normalized.append(d)

    if not normalized:
        # All tracers failed or returned no location
        logger.warning("cross_verify: all %d tracer results have zero confidence or no file_path", len(results))
        return {"verified_location": None}

    # Log all tracer results for debugging
    for d in normalized:
        logger.info(
            "  Tracer %-25s → %s:%s (confidence=%.2f)",
            d.get("tracer_name", "unknown"),
            d.get("file_path", ""),
            d.get("line_number", "?"),
            d.get("confidence", 0),
        )

    # --- Multi-tracer consensus: group by file_path ---
    from collections import defaultdict
    file_groups: dict[str, list[dict]] = defaultdict(list)
    for d in normalized:
        file_groups[d["file_path"]].append(d)

    # Score each file group: sum of confidences + agreement bonus
    file_scores: list[tuple[str, float, dict]] = []
    for fpath, group in file_groups.items():
        # Sum of individual confidences
        total_conf = sum(d.get("confidence", 0) for d in group)
        # Agreement bonus: multiple tracers pointing to same file
        agreement_bonus = min(0.15 * (len(group) - 1), 0.30) if len(group) > 1 else 0
        score = total_conf + agreement_bonus
        # Pick the best individual result from this group as representative
        best_in_group = max(group, key=lambda d: d.get("confidence", 0))
        file_scores.append((fpath, score, best_in_group))

    if not file_scores:
        return {"verified_location": None}

    # Sort by score descending
    file_scores.sort(key=lambda x: -x[1])

    # Log consensus analysis
    for fpath, score, rep in file_scores[:5]:
        n_tracers = len(file_groups[fpath])
        logger.info(
            "  File consensus: %s (score=%.2f, tracers=%d, best=%.2f from %s)",
            fpath, score, n_tracers,
            rep.get("confidence", 0), rep.get("tracer_name", "?"),
        )

    # --- Code verification: validate the top candidate ---
    repo_path = state.get("repo_path", "")
    best_fpath, best_score, best_result = file_scores[0]
    final_confidence = min(best_result.get("confidence", 0), 1.0)
    final_snippet = best_result.get("code_snippet", "")
    verified_by_code = False

    if repo_path:
        try:
            tools = RepoTools(repo_path)
            line_num = best_result.get("line_number", 0)
            start = max(1, line_num - 3) if line_num else 1
            end = (line_num + 3) if line_num else 10
            actual_code = tools.read_file(best_fpath, start_line=start, end_line=end)

            if actual_code and not actual_code.startswith("ERROR:"):
                verified_by_code = True
                final_snippet = actual_code
                # Boost confidence if code verification passes
                n_agreeing = len(file_groups[best_fpath])
                agreement_boost = min(0.05 * n_agreeing, 0.15)
                final_confidence = min(final_confidence + 0.05 + agreement_boost, 1.0)
                logger.info(
                    "cross_verify: code verified at %s:%s (%d tracers agree, final_confidence=%.2f)",
                    best_fpath, line_num, n_agreeing, final_confidence,
                )
            else:
                logger.warning("cross_verify: file %s not found or empty in repo", best_fpath)
                # Try the next candidate if top one doesn't exist
                for alt_fpath, alt_score, alt_result in file_scores[1:]:
                    alt_line = alt_result.get("line_number", 0)
                    alt_start = max(1, alt_line - 3) if alt_line else 1
                    alt_end = (alt_line + 3) if alt_line else 10
                    alt_code = tools.read_file(alt_fpath, start_line=alt_start, end_line=alt_end)
                    if alt_code and not alt_code.startswith("ERROR:"):
                        best_fpath = alt_fpath
                        best_result = alt_result
                        final_snippet = alt_code
                        final_confidence = min(alt_result.get("confidence", 0) + 0.05, 1.0)
                        verified_by_code = True
                        logger.info(
                            "cross_verify: fallback to verified file %s:%s",
                            alt_fpath, alt_line,
                        )
                        break
        except Exception as e:
            logger.warning("cross_verify: code verification failed: %s", e)

    # Build alternative locations from other file groups
    alternatives = []
    for fpath, score, rep in file_scores[1:6]:
        alternatives.append({
            "file_path": fpath,
            "line_number": rep.get("line_number", 0),
            "confidence": rep.get("confidence", 0),
            "tracer_source": rep.get("tracer_name", ""),
            "tracers_agreeing": len(file_groups[fpath]),
        })

    # Build explanation
    n_agreeing = len(file_groups[best_fpath])
    tracer_names = [d.get("tracer_name", "?") for d in file_groups[best_fpath]]
    explanation = best_result.get("explanation", "")
    if n_agreeing > 1:
        explanation = (
            f"[{n_agreeing} tracers agree: {', '.join(tracer_names)}] {explanation}"
        )
    if verified_by_code:
        explanation = f"[code verified] {explanation}"

    loc = CodeLocation(
        file_path=best_fpath,
        line_number=best_result.get("line_number", 0),
        code_snippet=final_snippet,
        confidence=final_confidence,
        explanation=explanation,
        tracer_source=", ".join(tracer_names),
        alternative_locations=alternatives,
    )

    logger.info(
        "cross_verify result: %s:%d (confidence=%.2f, verified=%s, alternatives=%d)",
        loc.file_path, loc.line_number, loc.confidence,
        verified_by_code, len(alternatives),
    )

    return {"verified_location": loc}


async def generate_fix(state: InvestigationState) -> dict:
    """Generate corrected code for the verified location using an LLM."""
    # If memory recall already set a fix_proposal, keep it
    if state.get("memory_recall") and state.get("fix_proposal"):
        return {}

    verified = state.get("verified_location")
    if not verified:
        logger.info("No verified_location, skipping fix generation")
        return {"fix_proposal": None}

    # Normalize verified_location to dict
    if hasattr(verified, "__dict__"):
        vl = verified.__dict__
    elif isinstance(verified, dict):
        vl = verified
    else:
        logger.warning("verified_location has unexpected type: %s", type(verified))
        return {"fix_proposal": None}

    file_path = vl.get("file_path", "")
    line_number = vl.get("line_number", 0)
    if not file_path:
        logger.info("verified_location has no file_path, skipping fix generation")
        return {"fix_proposal": None}

    # Read surrounding code context from the repo
    repo_path = state.get("repo_path", "")
    code_context = ""
    if repo_path:
        try:
            tools = RepoTools(repo_path)
            start = max(1, line_number - 30)
            end = line_number + 30
            code_context = tools.read_file(file_path, start_line=start, end_line=end)
        except Exception as e:
            logger.warning("Failed to read code context: %s", e)

    # Build the LLM prompt
    issue_text = state.get("issue_text", "")
    explanation = vl.get("explanation", "")
    code_snippet = vl.get("code_snippet", "")

    # Detect language from file extension
    ext = file_path.rsplit(".", 1)[-1] if "." in file_path else ""
    lang_map = {
        "js": "javascript", "jsx": "javascript", "ts": "typescript",
        "tsx": "typescript", "css": "css", "scss": "scss", "html": "html",
        "py": "python", "vue": "vue", "svelte": "svelte",
    }
    language = lang_map.get(ext, ext)

    prompt = f"""You are a senior developer fixing a bug found by an automated testing pipeline.

## Issue
{issue_text}

## Root Cause Analysis
{explanation}

## Identified Code Location
File: {file_path} (line {line_number})
Snippet: {code_snippet}

## Surrounding Code Context
```{language}
{code_context}
```

## Instructions
Generate a targeted code fix. Return ONLY valid JSON with these fields:
- "code_before": the exact code that needs to be replaced (copy from the context above)
- "code_after": the corrected code that fixes the issue
- "explanation": a brief explanation of what the fix does and why

Keep the fix minimal — only change what's necessary to resolve the issue.
The code_before MUST be an exact substring of the file content so it can be found and replaced.

Respond with ONLY the JSON object, no markdown fences or extra text."""

    try:
        from openai import AsyncOpenAI

        settings = get_settings()
        api_key = settings.OPENAI_API_KEY
        if not api_key:
            logger.warning("OPENAI_API_KEY not set, cannot generate fix")
            return {"fix_proposal": None}

        client = AsyncOpenAI(api_key=api_key)
        model = settings.INVESTIGATION_MODEL or "gpt-4.1-mini"

        response = await client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2,
            max_tokens=2000,
        )

        raw = response.choices[0].message.content.strip()

        # Strip markdown fences if present
        if raw.startswith("```"):
            raw = raw.split("\n", 1)[1] if "\n" in raw else raw[3:]
            if raw.endswith("```"):
                raw = raw[:-3]
            raw = raw.strip()

        fix_data = json.loads(raw)

        code_before = fix_data.get("code_before", "")
        code_after = fix_data.get("code_after", "")
        fix_explanation = fix_data.get("explanation", "")

        if not code_before or not code_after:
            logger.warning("LLM returned empty code_before or code_after")
            return {"fix_proposal": None}

        proposal = FixProposalData(
            file_path=file_path,
            line_number=line_number,
            code_before=code_before,
            code_after=code_after,
            language=language,
            explanation=fix_explanation,
        )
        logger.info("Generated fix proposal for %s:%d", file_path, line_number)
        return {"fix_proposal": proposal}

    except json.JSONDecodeError as e:
        logger.error("Failed to parse LLM fix response as JSON: %s", e)
        return {"fix_proposal": None}
    except Exception as e:
        logger.error("Fix generation failed: %s", e)
        return {"fix_proposal": None}


# --- Graph builder ---


def build_investigation_graph() -> StateGraph:
    """Build the LangGraph investigation pipeline.

    Flow: START -> check_memory -> summarize_evidence -> plan_investigation
         -> [tracers in parallel] -> cross_verify -> generate_fix -> END

    Post-decision flow (apply_fix, regression, merge, memory) is handled by
    fixes.py when the user accepts/refuses in the dashboard.
    """
    graph = StateGraph(InvestigationState)

    # Core pipeline nodes
    graph.add_node("check_memory", check_memory, retry_policy=TRACER_RETRY)
    graph.add_node("summarize_evidence", summarize_evidence)
    graph.add_node("plan_investigation", plan_investigation)
    graph.add_node("cross_verify", cross_verify)
    graph.add_node("generate_fix", generate_fix)

    # Register all 26 tracer nodes with retry policy
    for tracer_name in ALL_TRACER_CLASSES:
        graph.add_node(tracer_name, make_tracer_node(tracer_name), retry_policy=TRACER_RETRY)

    # Linear pipeline edges
    graph.add_edge(START, "check_memory")
    graph.add_edge("check_memory", "summarize_evidence")
    graph.add_edge("summarize_evidence", "plan_investigation")

    # Fan-out from supervisor to tracers (parallel)
    graph.add_conditional_edges("plan_investigation", route_to_tracers)

    # All tracers converge to cross_verify
    for tracer_name in ALL_TRACER_CLASSES:
        graph.add_edge(tracer_name, "cross_verify")

    graph.add_edge("cross_verify", "generate_fix")
    graph.add_edge("generate_fix", END)

    return graph
