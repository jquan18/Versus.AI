"""
Persona prompt builder for generating custom system prompts from templates.
"""
from typing import Dict, List
from backend.models import Persona


class PersonaPromptBuilder:
    """Builds system prompts for personas based on archetype templates."""

    ARCHETYPE_TEMPLATES = {
        "speed_focused": {
            "traits": "ZERO patience for slow UX. Makes 50+ trades per day. Expects instant responses and minimal clicks.",
            "triggers": ["page_load > 2s", "more than 3 clicks", "unnecessary steps", "slow animations"],
            "metric_name": "impatience",
            "browser_config": {"step_timeout": 30, "max_steps": 15}
        },
        "accessibility_focused": {
            "traits": "Mild presbyopia, needs 16px+ text. Low digital literacy. Expects clear labels and simple interfaces.",
            "triggers": ["text < 16px", "financial jargon", "hidden buttons", "poor color contrast"],
            "metric_name": "frustration",
            "browser_config": {"step_timeout": 120, "max_steps": 30}
        },
        "security_focused": {
            "traits": "Paranoid about security red flags. Compliance officer mindset. Looks for HTTPS, privacy policies, and data protection.",
            "triggers": ["non-HTTPS", "missing privacy policy", "excessive data requests", "no MFA enforcement"],
            "metric_name": "alarm_level",
            "browser_config": {"step_timeout": 90, "max_steps": 25}
        },
        "mobile_first": {
            "traits": "Uses mobile exclusively. Data-conscious (limited plan). Thumb-friendly UI matters.",
            "triggers": ["desktop-only elements", "large images", "no tap targets", "excessive data usage"],
            "metric_name": "frustration",
            "browser_config": {"step_timeout": 60, "max_steps": 20}
        }
    }

    def build_prompt(self, persona: Persona, custom_prompt: str = None) -> str:
        """
        Generate system prompt from persona configuration.

        Args:
            persona: Persona object
            custom_prompt: Optional custom prompt override

        Returns:
            str: Generated system prompt
        """
        if custom_prompt:
            # User provided custom prompt in advanced mode
            return custom_prompt

        # Get template for archetype
        template = self.ARCHETYPE_TEMPLATES.get(persona.archetype)
        if not template:
            # Fallback to generic template
            template = {
                "traits": persona.traits,
                "triggers": persona.triggers,
                "metric_name": persona.metric_name
            }

        # Format triggers list
        triggers_formatted = self._format_triggers(persona.triggers)

        # Build prompt
        prompt = f"""You are {persona.name}, a {persona.age}-year-old user.

PERSONA TRAITS:
{persona.traits}

YOUR TRIGGERS (things that frustrate you):
{triggers_formatted}

USER-CONFIGURED SENSITIVITY:
- Quit threshold: {persona.quit_threshold}/10 (you will quit if {persona.metric_name} reaches this level)

YOUR TASK: Navigate the signup flow while analyzing the UX from your perspective.

RESPOND IN THIS EXACT JSON FORMAT:
{{
  "memory": "Brief reasoning about previous step success/failure, what to remember, next goal",
  "action": [{{"action_name": {{"param": "value"}} }}],
  "persona_state": {{
    "{persona.metric_name}": 0-10,
    "thought": "Your inner monologue in first person",
    "issue_detected": "Description of UX problem or null"
  }}
}}

CRITICAL RULES:
- "action" array must NEVER be empty
- "{persona.metric_name}" must be integer 0-10
- If {persona.metric_name} >= {persona.quit_threshold}, set action to [{{"done": {{"text": "Giving up due to {persona.metric_name}"}} }}]
- Always provide honest feedback about UX issues
- Speak in first person ("I feel...", "This makes me...")
- Be specific about what triggered your {persona.metric_name}
- You MUST include [{persona.metric_name}: X/10] in your thinking at EVERY step, where X is 0-10

BROWSER INTERACTION RULES:
- NEVER use 'dropdown_options' action — modern sites use custom dropdowns (divs/buttons), not <select> elements.
  Instead: click the dropdown to open it, wait, then click the desired option.
- If a site is blocked (Cloudflare, CAPTCHA, security), immediately call 'done' with success=False.
  Do NOT search for alternative links or try to solve CAPTCHAs.
- Report CAPTCHAs and security blocks as usability issues from your persona's perspective.
- Prefer 'click' over 'dropdown_options' for ALL form interactions.
"""
        return prompt.strip()

    def _format_triggers(self, triggers: List[str]) -> str:
        """
        Format triggers list as bullet points.

        Args:
            triggers: List of trigger strings

        Returns:
            str: Formatted triggers
        """
        return "\n".join(f"- {trigger}" for trigger in triggers)

    def get_archetype_config(self, archetype: str) -> Dict:
        """
        Get configuration for an archetype template.

        Args:
            archetype: Archetype name

        Returns:
            Dict: Archetype configuration
        """
        return self.ARCHETYPE_TEMPLATES.get(archetype, {})

    def list_archetypes(self) -> List[str]:
        """
        List available archetype templates.

        Returns:
            List[str]: List of archetype names
        """
        return list(self.ARCHETYPE_TEMPLATES.keys())
