"""
Per-site knowledge base with vector retrieval.
Learns from agent interactions, retrieves relevant knowledge per step.
Paper: AppAgent v2
"""
import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional
from urllib.parse import urlparse

from openai import AsyncOpenAI

from backend.utils.supabase_client import get_supabase_client, get_thread_supabase_client

logger = logging.getLogger(__name__)


@dataclass
class KnowledgeEntry:
    """A retrieved knowledge entry with confidence."""
    url_pattern: str
    element_type: str
    description: str
    confidence: float
    times_seen: int
    interaction_outcome: str
    similarity: float


class KnowledgeBase:
    """Per-site knowledge base with two-phase architecture.

    Phase 1 (Learn): After each step, record_interaction() upserts knowledge.
    Phase 2 (Retrieve): Before each step, get_relevant_knowledge() returns top-k known elements.
    """

    def __init__(
        self,
        embedding_client: AsyncOpenAI,
        embedding_model: str = "text-embedding-3-large",
    ):
        self.client = embedding_client
        self.model = embedding_model
        self._supabase = get_supabase_client()
        self.logger = logging.getLogger(f"{__name__}.KnowledgeBase")

    @staticmethod
    def _extract_domain(url: str) -> str:
        """Extract domain from URL."""
        try:
            parsed = urlparse(url)
            return parsed.netloc or url
        except Exception:
            return url

    @staticmethod
    def _extract_url_pattern(url: str) -> str:
        """Extract URL pattern (domain + path, no query params)."""
        try:
            parsed = urlparse(url)
            return f"{parsed.netloc}{parsed.path}".rstrip("/")
        except Exception:
            return url

    async def _get_embedding(self, text: str) -> Optional[List[float]]:
        """Get embedding vector for text."""
        try:
            response = await self.client.embeddings.create(
                model=self.model,
                input=text[:8000]
            )
            return response.data[0].embedding
        except Exception as e:
            self.logger.warning(f"Embedding failed: {e}")
            return None

    def _sync_check_existing(self, domain: str, pattern: str, element_type: str, desc: str):
        """Check if a knowledge entry exists (thread-local client)."""
        client = get_thread_supabase_client()
        return client.table("site_knowledge") \
            .select("id, confidence, times_seen") \
            .eq("site_domain", domain) \
            .eq("url_pattern", pattern) \
            .eq("element_type", element_type) \
            .eq("description", desc) \
            .execute()

    def _sync_update_existing(self, entry_id: str, data: dict):
        """Update an existing knowledge entry (thread-local client)."""
        client = get_thread_supabase_client()
        return client.table("site_knowledge") \
            .update(data) \
            .eq("id", entry_id) \
            .execute()

    def _sync_insert_knowledge(self, data: dict):
        """Insert a new knowledge entry (thread-local client)."""
        client = get_thread_supabase_client()
        return client.table("site_knowledge").insert(data).execute()

    async def record_interaction(
        self,
        url: str,
        action: str,
        element_desc: str,
        outcome: str,
    ) -> None:
        """Record an interaction for learning. Upserts: existing entries get confidence boost.

        Args:
            url: Current page URL
            action: Action taken (click, fill, etc.)
            element_desc: Description of the element interacted with
            outcome: What happened (navigated, form submitted, error, etc.)
        """
        if not element_desc or len(element_desc) < 3:
            return

        domain = self._extract_domain(url)
        pattern = self._extract_url_pattern(url)
        element_type = self._classify_element_type(action)

        try:
            # Check if entry exists (offloaded to thread)
            existing = await asyncio.to_thread(
                self._sync_check_existing, domain, pattern, element_type, element_desc[:500]
            )

            if existing.data:
                # Update existing (offloaded to thread)
                entry = existing.data[0]
                new_confidence = min(1.0, entry["confidence"] + 0.1)
                new_times = entry["times_seen"] + 1
                await asyncio.to_thread(self._sync_update_existing, entry["id"], {
                    "confidence": new_confidence,
                    "times_seen": new_times,
                    "last_seen": datetime.now(timezone.utc).isoformat(),
                    "interaction_outcome": outcome[:500],
                })
            else:
                # Insert new entry
                embedding = await self._get_embedding(
                    f"{element_type}: {element_desc} on {pattern}"
                )
                if embedding is None:
                    return

                await asyncio.to_thread(self._sync_insert_knowledge, {
                    "site_domain": domain,
                    "url_pattern": pattern,
                    "element_type": element_type,
                    "description": element_desc[:500],
                    "embedding": embedding,
                    "confidence": 0.5,
                    "times_seen": 1,
                    "interaction_outcome": outcome[:500],
                })

        except Exception as e:
            self.logger.warning(f"Knowledge record failed: {e}")

    async def get_relevant_knowledge(
        self,
        url: str,
        current_task: str,
        top_k: int = 3,
    ) -> List[KnowledgeEntry]:
        """Retrieve relevant knowledge for current page.

        Args:
            url: Current page URL
            current_task: Current task/goal description
            top_k: Number of entries to return

        Returns:
            List of relevant KnowledgeEntry objects
        """
        domain = self._extract_domain(url)
        pattern = self._extract_url_pattern(url)

        embedding = await self._get_embedding(
            f"Elements on {pattern}: {current_task}"
        )
        if embedding is None:
            return []

        try:
            result = await asyncio.to_thread(
                lambda: get_thread_supabase_client().rpc("match_site_knowledge", {
                    "query_embedding": embedding,
                    "match_domain": domain,
                    "match_count": top_k,
                }).execute()
            )

            if not result.data:
                return []

            return [
                KnowledgeEntry(
                    url_pattern=row["url_pattern"],
                    element_type=row["element_type"],
                    description=row["description"],
                    confidence=row["confidence"],
                    times_seen=row["times_seen"],
                    interaction_outcome=row["interaction_outcome"],
                    similarity=row["similarity"],
                )
                for row in result.data
            ]
        except Exception as e:
            self.logger.warning(f"Knowledge retrieval failed: {e}")
            return []

    def format_knowledge_for_prompt(self, entries: List[KnowledgeEntry]) -> str:
        """Format retrieved knowledge as context for LLM prompt."""
        if not entries:
            return ""
        lines = ["## Known Elements on This Page"]
        for e in entries:
            confidence_str = f"{'high' if e.confidence > 0.7 else 'medium' if e.confidence > 0.4 else 'low'} confidence"
            lines.append(
                f"- [{e.element_type}] {e.description} "
                f"({confidence_str}, seen {e.times_seen}x, outcome: {e.interaction_outcome})"
            )
        return "\n".join(lines)

    @staticmethod
    def _classify_element_type(action: str) -> str:
        """Classify element type from action text."""
        action_lower = action.lower()
        if any(w in action_lower for w in ["click", "tap", "press"]):
            if "button" in action_lower or "submit" in action_lower:
                return "button"
            if "link" in action_lower:
                return "link"
            return "interactive"
        if any(w in action_lower for w in ["type", "fill", "input", "enter"]):
            return "form_field"
        if "scroll" in action_lower:
            return "navigation"
        if "select" in action_lower or "dropdown" in action_lower:
            return "dropdown"
        return "element"
