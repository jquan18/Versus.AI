"""
Embedding-based memory with scored retrieval via pgvector.
Additive layer over PersonaMemory for long-term semantic memory.
"""
import asyncio
import json
import logging
from dataclasses import dataclass
from typing import List, Optional
from openai import AsyncOpenAI

from backend.utils.supabase_client import get_supabase_client, get_thread_supabase_client
from backend.utils.openai_compat import token_limit_kwargs

logger = logging.getLogger(__name__)


@dataclass
class MemoryEntry:
    """A retrieved memory with similarity score."""
    content: str
    memory_type: str
    importance: float
    step_number: int
    similarity: float


# Memory type weights from UXAgent paper
MEMORY_TYPE_WEIGHTS = {
    "action": 10.0,
    "reflection": 10.0,
    "thought": 5.0,
    "observation": 1.0,
}


class EmbeddingMemory:
    """Vector-backed memory with scored retrieval. Additive layer over PersonaMemory."""

    def __init__(
        self,
        persona_name: str,
        test_id: str,
        site: str,
        embedding_client: AsyncOpenAI,
        embedding_model: str = "text-embedding-3-large",
        scoring_model: str = "gpt-4.1-nano",
    ):
        self.persona_name = persona_name
        self.test_id = test_id
        self.site = site
        self.client = embedding_client
        self.model = embedding_model
        self.scoring_model = scoring_model
        self._supabase = get_supabase_client()
        self._unscored_ids: List[str] = []
        self.logger = logging.getLogger(f"{__name__}.{persona_name}")

    async def _get_embedding(self, text: str) -> Optional[List[float]]:
        """Get embedding vector for text. Returns None on failure."""
        try:
            response = await self.client.embeddings.create(
                model=self.model,
                input=text[:8000]  # Truncate to avoid token limits
            )
            return response.data[0].embedding
        except Exception as e:
            self.logger.warning(f"Embedding failed: {e}")
            return None

    def _sync_insert(self, data: dict):
        """Insert a memory row using a thread-local Supabase client."""
        client = get_thread_supabase_client()
        return client.table("embedding_memories").insert(data).execute()

    async def store(self, content: str, memory_type: str, step: int) -> None:
        """Embed content and store in Supabase. Fire-and-forget safe."""
        if memory_type not in ("action", "reflection", "thought", "observation"):
            raise ValueError(f"Invalid memory_type: {memory_type}")

        embedding = await self._get_embedding(content)
        if embedding is None:
            return

        try:
            result = await asyncio.to_thread(self._sync_insert, {
                "persona_name": self.persona_name,
                "test_id": self.test_id,
                "site": self.site,
                "memory_type": memory_type,
                "content": content,
                "embedding": embedding,
                "step_number": step,
                "importance": 0.5,  # Default; scored later in batch
            })

            if result.data:
                self._unscored_ids.append(result.data[0]["id"])
        except Exception as e:
            self.logger.warning(f"Memory store failed: {e}")

    def _sync_rpc_match(self, params: dict):
        """Run the match_embedding_memories RPC using a thread-local client."""
        client = get_thread_supabase_client()
        return client.rpc("match_embedding_memories", params).execute()

    async def retrieve(self, query: str, k: int = 5) -> List[MemoryEntry]:
        """Retrieve top-k memories by scored similarity."""
        embedding = await self._get_embedding(query)
        if embedding is None:
            return []

        try:
            result = await asyncio.to_thread(self._sync_rpc_match, {
                "query_embedding": embedding,
                "match_persona": self.persona_name,
                "match_test_id": self.test_id,
                "match_count": k * 2,  # Fetch extra, re-rank with weights
            })

            if not result.data:
                return []

            # Apply memory type weights and re-rank
            scored = []
            for row in result.data:
                weight = MEMORY_TYPE_WEIGHTS.get(row["memory_type"], 1.0)
                # Weighted score: similarity * weight * 0.5 + importance * 0.3 + recency * 0.2
                sim_score = row["similarity"] * weight * 0.5
                imp_score = (row["importance"] or 0.5) * 0.3
                # Recency: higher step = more recent = higher score
                max_step = max(r["step_number"] for r in result.data) or 1
                recency_score = (row["step_number"] / max_step) * 0.2
                total = sim_score + imp_score + recency_score

                scored.append((total, MemoryEntry(
                    content=row["content"],
                    memory_type=row["memory_type"],
                    importance=row["importance"] or 0.5,
                    step_number=row["step_number"],
                    similarity=row["similarity"],
                )))

            scored.sort(key=lambda x: x[0], reverse=True)
            return [entry for _, entry in scored[:k]]

        except Exception as e:
            self.logger.warning(f"Memory retrieve failed: {e}")
            return []

    def _sync_fetch_unscored(self, ids: list):
        """Fetch unscored memories using thread-local client."""
        client = get_thread_supabase_client()
        return client.table("embedding_memories") \
            .select("id, content, memory_type") \
            .in_("id", ids) \
            .execute()

    def _sync_update_score(self, memory_id: str, score: float):
        """Update a memory's importance score using thread-local client."""
        client = get_thread_supabase_client()
        return client.table("embedding_memories") \
            .update({"importance": score}) \
            .eq("id", memory_id) \
            .execute()

    async def batch_score_importance(self, step: int) -> None:
        """Score importance of unscored memories every 5 steps. Uses LLM."""
        if step % 5 != 0 or not self._unscored_ids:
            return

        ids_to_score = self._unscored_ids[:10]  # Batch max 10
        self._unscored_ids = self._unscored_ids[10:]

        try:
            # Fetch unscored memories (offloaded to thread)
            result = await asyncio.to_thread(self._sync_fetch_unscored, ids_to_score)

            if not result.data:
                return

            # Build scoring prompt
            memories_text = "\n".join(
                f"- [{m['memory_type']}] {m['content'][:200]}"
                for m in result.data
            )
            prompt = (
                f"Rate the importance (0.0-1.0) of each memory for a UX testing agent.\n"
                f"Higher = more useful for future decisions.\n\n"
                f"Memories:\n{memories_text}\n\n"
                f"Return ONLY a JSON array of floats, one per memory. Example: [0.8, 0.3, 0.9]"
            )

            response = await self.client.chat.completions.create(
                model=self.scoring_model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.0,
                    **token_limit_kwargs(self.scoring_model, 100),
            )

            scores_text = response.choices[0].message.content.strip()
            # Handle markdown code blocks
            if scores_text.startswith("```"):
                scores_text = scores_text.split("```")[1]
                if scores_text.startswith("json"):
                    scores_text = scores_text[4:]
            scores = json.loads(scores_text)

            # Update scores (offloaded to thread)
            for i, memory in enumerate(result.data):
                if i < len(scores):
                    score = max(0.0, min(1.0, float(scores[i])))
                    await asyncio.to_thread(self._sync_update_score, memory["id"], score)

        except Exception as e:
            self.logger.warning(f"Batch importance scoring failed: {e}")
            # Put IDs back for next batch
            self._unscored_ids = ids_to_score + self._unscored_ids

    def format_memories_for_prompt(self, memories: List[MemoryEntry]) -> str:
        """Format retrieved memories as context for LLM prompt."""
        if not memories:
            return ""
        lines = ["## Relevant Past Experiences"]
        for m in memories:
            lines.append(f"- [{m.memory_type}, step {m.step_number}] {m.content}")
        return "\n".join(lines)
