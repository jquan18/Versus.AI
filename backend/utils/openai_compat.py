"""OpenAI API compatibility helpers.

OpenAI model families differ in which token-limit parameter they accept.
Some newer/reasoning families reject `max_tokens` and require
`max_completion_tokens` instead.

This module provides small helpers to keep call sites simple and robust.
"""

from __future__ import annotations

from typing import Any, Dict, Optional


_MAX_COMPLETION_TOKEN_PREFIXES = (
    "o1",
    "o3",
    "o4",
    "gpt-5",
)


def prefers_max_completion_tokens(model: Optional[str]) -> bool:
    """Return True when a model family prefers/requires `max_completion_tokens`."""
    if not model:
        return False
    normalized = model.strip().lower()
    return normalized.startswith(_MAX_COMPLETION_TOKEN_PREFIXES)


def token_limit_kwargs(model: Optional[str], limit: Optional[int]) -> Dict[str, int]:
    """Return the correct token-limit kwarg dict for a given model."""
    if limit is None:
        return {}
    if prefers_max_completion_tokens(model):
        return {"max_completion_tokens": int(limit)}
    return {"max_tokens": int(limit)}


def normalize_chat_completion_kwargs(model: Optional[str], kwargs: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize token-limit kwargs for `client.chat.completions.create(...)`.

    - If `max_tokens` is present but model prefers `max_completion_tokens`, rename it.
    - If `max_completion_tokens` is present but model prefers `max_tokens`, rename it.
    - If both are present, drop the one not preferred for the model.
    """
    wants_completion = prefers_max_completion_tokens(model)

    has_max_tokens = "max_tokens" in kwargs and kwargs.get("max_tokens") is not None
    has_max_completion = (
        "max_completion_tokens" in kwargs and kwargs.get("max_completion_tokens") is not None
    )

    if has_max_tokens and not has_max_completion and wants_completion:
        kwargs["max_completion_tokens"] = kwargs.pop("max_tokens")
        return kwargs

    if has_max_completion and not has_max_tokens and not wants_completion:
        kwargs["max_tokens"] = kwargs.pop("max_completion_tokens")
        return kwargs

    if has_max_tokens and has_max_completion:
        if wants_completion:
            kwargs.pop("max_tokens", None)
        else:
            kwargs.pop("max_completion_tokens", None)

    return kwargs
