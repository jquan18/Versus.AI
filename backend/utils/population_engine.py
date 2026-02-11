"""
Population Engine — Generate diverse persona variants from demographic specs.

Hackathon scope: 7-20 personas. Two modes:
- Template-based (default): Vary age/traits/triggers from 3 base archetypes
- LLM-generated (opt-in): Uses Maynor API to generate structured persona JSON
"""
import json
import random
import logging
from typing import List, Optional, Dict, Any

from backend.config import get_settings

logger = logging.getLogger(__name__)

# Base archetype templates — the 3 originals with parameterized fields
BASE_ARCHETYPES = {
    "accessibility_focused": {
        "icon": "👵",
        "metric_name": "frustration",
        "quit_threshold": 8,
        "base_traits": "Needs clear labels, readable text, simple navigation",
        "base_triggers": ["text < 16px", "missing labels", "complex jargon", "no ARIA landmarks"],
        "browser_config": {"step_timeout": 120, "max_steps": 30, "max_failures": 3},
    },
    "speed_focused": {
        "icon": "📈",
        "metric_name": "impatience",
        "quit_threshold": 7,
        "base_traits": "Expects fast load times, minimal steps, efficient UX",
        "base_triggers": ["slow page load", "too many form fields", "unnecessary steps"],
        "browser_config": {"step_timeout": 60, "max_steps": 25, "max_failures": 3},
    },
    "security_focused": {
        "icon": "🔒",
        "metric_name": "alarm_level",
        "quit_threshold": 9,
        "base_traits": "Checks for HTTPS, privacy policies, suspicious data collection",
        "base_triggers": ["HTTP page", "no privacy policy", "excessive trackers", "sensitive data exposure"],
        "browser_config": {"step_timeout": 90, "max_steps": 30, "max_failures": 3},
    },
}


class PopulationEngine:
    """Generate N diverse personas from a demographic specification."""

    def __init__(self, llm_client=None):
        """
        Args:
            llm_client: Optional LLM client (OpenAI-compatible) for LLM-generated personas.
                        If None, only template mode is available.
        """
        self.llm_client = llm_client
        self.logger = logging.getLogger(f"{__name__}.PopulationEngine")

    def generate_from_templates(
        self,
        demographic_spec: str,
        n: int = 7,
    ) -> List[Dict[str, Any]]:
        """Generate N personas by varying base archetypes with demographic context.

        Always produces 3 base archetypes + (n-3) demographic variations.
        Deterministic for same inputs (seeded RNG).

        Args:
            demographic_spec: User-provided demographic description
                e.g., "70% teenager, salary top 20%, Southeast Asia"
            n: Number of personas to generate (default 7, max 20)

        Returns:
            List of persona dicts ready for Persona(**dict) construction
        """
        n = max(3, min(n, 20))
        personas = []
        archetypes = list(BASE_ARCHETYPES.keys())

        # First 3: base archetypes with demographic flavor added to traits
        for i, archetype_key in enumerate(archetypes):
            template = BASE_ARCHETYPES[archetype_key]
            persona = self._build_persona(
                index=i,
                archetype=archetype_key,
                template=template,
                demographic_spec=demographic_spec,
                is_base=True,
            )
            personas.append(persona)

        # Remaining: variations cycling through archetypes
        rng = random.Random(hash(demographic_spec))
        for i in range(3, n):
            archetype_key = archetypes[i % len(archetypes)]
            template = BASE_ARCHETYPES[archetype_key]
            persona = self._build_persona(
                index=i,
                archetype=archetype_key,
                template=template,
                demographic_spec=demographic_spec,
                is_base=False,
                rng=rng,
            )
            personas.append(persona)

        return personas

    async def generate_from_llm(
        self,
        demographic_spec: str,
        n: int = 7,
    ) -> List[Dict[str, Any]]:
        """Generate N personas via LLM from demographic spec.

        Non-deterministic. Requires llm_client to be set.
        Uses Maynor API via ChatOpenAI with settings from config.

        Args:
            demographic_spec: User demographic description
            n: Number of personas

        Returns:
            List of persona dicts, or falls back to template mode on error
        """
        if not self.llm_client:
            self.logger.warning("No LLM client, falling back to template mode")
            return self.generate_from_templates(demographic_spec, n)

        settings = get_settings()

        prompt = f"""Generate {n} diverse user personas for UX testing a financial trading signup flow.

Demographic specification: {demographic_spec}

Each persona must test from a DIFFERENT perspective. Mix these archetypes:
- accessibility_focused (needs readable text, clear labels, simple navigation)
- speed_focused (expects fast loads, minimal steps, efficient UX)
- security_focused (checks HTTPS, privacy policies, data collection)

Return a JSON array of {n} objects, each with:
{{
  "name": "human first name",
  "age": integer 18-80,
  "archetype": "accessibility_focused" | "speed_focused" | "security_focused",
  "icon": "single emoji",
  "quit_threshold": integer 5-10 (higher = more patient),
  "metric_name": "frustration" | "impatience" | "alarm_level",
  "traits": "2-3 sentences describing this person's UX expectations",
  "triggers": ["specific UX issue 1", "specific UX issue 2", ...],
  "browser_config": {{"step_timeout": 60-120, "max_steps": 20-35, "max_failures": 3}}
}}

Make each persona distinct. Vary ages, patience levels, and specific triggers.
Return ONLY the JSON array, no markdown."""

        try:
            response = await self.llm_client.chat.completions.create(
                model=settings.DEFAULT_LLM_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.8,
            )
            content = response.choices[0].message.content.strip()
            # Strip markdown fences if present
            if content.startswith("```"):
                content = content.split("\n", 1)[1].rsplit("```", 1)[0]
            personas_raw = json.loads(content)

            # Add IDs and validate
            personas = []
            for i, p in enumerate(personas_raw[:n]):
                p["id"] = f"gen_{p.get('name', f'persona_{i}').lower().replace(' ', '_')}_{i}"
                p["enabled"] = True
                p.setdefault("browser_config", {"step_timeout": 60, "max_steps": 25, "max_failures": 3})
                personas.append(p)
            return personas

        except Exception as e:
            self.logger.error(f"LLM persona generation failed: {e}")
            return self.generate_from_templates(demographic_spec, n)

    def _build_persona(
        self,
        index: int,
        archetype: str,
        template: dict,
        demographic_spec: str,
        is_base: bool,
        rng: random.Random = None,
    ) -> Dict[str, Any]:
        """Build a single persona dict from archetype template + demographic context."""
        rng = rng or random.Random(index)

        # Name pools — diverse international names
        names = ["Aisha", "Wei", "Siti", "Raj", "Yuki", "Carlos", "Fatima",
                 "Dmitri", "Priya", "Ahmed", "Lin", "Sofia", "Kenji",
                 "Maria", "Hassan", "Mei", "Diego", "Amira", "Hiroshi", "Zara"]
        name = names[index % len(names)]

        # Age variation
        if is_base:
            age_pools = {"accessibility_focused": 67, "speed_focused": 32, "security_focused": 45}
            age = age_pools.get(archetype, 35)
        else:
            age = rng.randint(18, 75)

        # Traits: base + demographic context
        traits = template["base_traits"]
        if demographic_spec:
            traits += f". Background: {demographic_spec}"
        if not is_base:
            trait_modifiers = [
                "Gets confused by technical terms",
                "Prefers mobile-first experiences",
                "Has limited internet bandwidth",
                "Is very privacy-conscious",
                "Expects instant feedback on every action",
                "Needs high contrast and large text",
            ]
            traits += f". {rng.choice(trait_modifiers)}"

        # Quit threshold variation
        qt = template["quit_threshold"]
        if not is_base:
            qt = max(4, min(10, qt + rng.randint(-2, 1)))

        return {
            "id": f"pop_{name.lower()}_{index}",
            "name": name,
            "age": age,
            "archetype": archetype,
            "icon": template["icon"],
            "enabled": True,
            "quit_threshold": qt,
            "metric_name": template["metric_name"],
            "traits": traits,
            "triggers": list(template["base_triggers"]),
            "browser_config": dict(template["browser_config"]),
        }
