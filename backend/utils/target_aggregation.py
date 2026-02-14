from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional


def aggregate_by_target(
    results: Iterable[Dict[str, Any]],
    targets: List[Dict[str, Any]],
    control_target_id: Optional[str] = None,
) -> Dict[str, Any]:
    results_by_target: Dict[str, List[Dict[str, Any]]] = {}
    for result in results:
        tid = result.get("target_id", "")
        results_by_target.setdefault(tid, []).append(result)

    target_summary: Dict[str, Dict[str, Any]] = {}
    control_id = control_target_id or next(
        (t.get("id") for t in targets if t.get("is_control")), None
    )
    control_rate = None

    for target in targets:
        tid = target.get("id", "")
        t_results = results_by_target.get(tid, [])
        completion_rate = (
            sum(1 for r in t_results if r.get("completed", False)) / len(t_results)
            if t_results
            else 0.0
        )
        is_control = tid == control_id or bool(target.get("is_control"))
        target_summary[tid] = {
            "completion_rate": completion_rate,
            "is_control": is_control,
            "url": target.get("url"),
            "target_id": tid,
            "target_name": target.get("name"),
        }
        if is_control:
            control_rate = completion_rate

    if control_rate is not None:
        for tid, summary in target_summary.items():
            if not summary.get("is_control"):
                summary["delta_vs_control"] = summary.get("completion_rate", 0.0) - control_rate

    return {"targets": target_summary}
