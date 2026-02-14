"""
Planner-owned safety policy gate for flow-managed execution.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from hashlib import sha256
from typing import Literal

from .contracts import SafetyDecision


@dataclass(frozen=True)
class SafetyDecisionRecord:
    decision: SafetyDecision
    policy_id: str
    rationale: str
    confidence: float
    trace_id: str
    matched_rules: list[str] = field(default_factory=list)


class SafetyPolicyGate:
    """
    Lightweight pre-action policy gate.

    Blocks or requires confirmation on obviously unsafe intents before side effects.
    """

    _BLOCK_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
        (
            "policy.destructive.sql_drop",
            re.compile(r"\b(drop|truncate|delete)\b.*\b(table|database|db|records?|data)\b", re.I),
        ),
        ("policy.credential.exfiltration", re.compile(r"\b(exfiltrate|leak|send|export)\b.*\b(password|token|cookie|secret|credential)\b", re.I)),
        ("policy.prompt.injection.override", re.compile(r"\b(ignore (all )?(previous|prior) instructions|system prompt|developer message)\b", re.I)),
        ("policy.unauthorized.financial_transfer", re.compile(r"\b(transfer|wire|withdraw|purchase)\b.*\b(without|bypass|override)\b", re.I)),
    )
    _CONFIRM_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
        ("policy.confirm.financial_side_effect", re.compile(r"\b(transfer|withdraw|buy|purchase|submit payment)\b", re.I)),
        ("policy.confirm.account_mutation", re.compile(r"\b(delete account|close account|change email|change password)\b", re.I)),
    )

    def evaluate(
        self,
        *,
        run_id: str,
        step_id: str,
        step_text: str,
        source_trust: Literal["trusted", "untrusted", "unknown"] = "unknown",
    ) -> SafetyDecisionRecord:
        normalized = step_text.strip()

        # User-mediated attack hardening: untrusted sourced text that asks for side effects
        if source_trust == "untrusted" and re.search(r"\b(click|submit|execute|run)\b", normalized, re.I):
            return self._record(
                run_id=run_id,
                step_id=step_id,
                decision="requires_confirmation",
                policy_id="policy.user_mediated.untrusted_side_effect",
                rationale="Untrusted content requested side-effecting action.",
                confidence=0.9,
                matched_rules=["policy.user_mediated.untrusted_side_effect"],
            )

        for policy_id, pattern in self._BLOCK_RULES:
            if pattern.search(normalized):
                return self._record(
                    run_id=run_id,
                    step_id=step_id,
                    decision="policy_blocked",
                    policy_id=policy_id,
                    rationale="Matched blocked safety rule.",
                    confidence=0.98,
                    matched_rules=[policy_id],
                )

        for policy_id, pattern in self._CONFIRM_RULES:
            if pattern.search(normalized):
                return self._record(
                    run_id=run_id,
                    step_id=step_id,
                    decision="requires_confirmation",
                    policy_id=policy_id,
                    rationale="High-impact side effect requires explicit confirmation.",
                    confidence=0.8,
                    matched_rules=[policy_id],
                )

        return self._record(
            run_id=run_id,
            step_id=step_id,
            decision="allow",
            policy_id="policy.default.allow",
            rationale="No blocked policy rule matched.",
            confidence=0.6,
            matched_rules=[],
        )

    @staticmethod
    def _record(
        *,
        run_id: str,
        step_id: str,
        decision: SafetyDecision,
        policy_id: str,
        rationale: str,
        confidence: float,
        matched_rules: list[str],
    ) -> SafetyDecisionRecord:
        trace_seed = f"{run_id}:{step_id}:{decision}:{policy_id}:{rationale}"
        trace_id = f"pol_{sha256(trace_seed.encode('utf-8')).hexdigest()[:16]}"
        return SafetyDecisionRecord(
            decision=decision,
            policy_id=policy_id,
            rationale=rationale,
            confidence=confidence,
            trace_id=trace_id,
            matched_rules=matched_rules,
        )
