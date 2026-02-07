"""
Persona repository for CRUD operations with Supabase.
"""
import json
from typing import List, Optional
from pathlib import Path
from backend.models import Persona, LLMConfig
from backend.utils.supabase_client import get_supabase_client


class PersonaRepository:
    """Repository for managing personas in Supabase."""

    def __init__(self):
        self.client = get_supabase_client()
        self.table = self.client.table("personas")

    def list_personas(self, enabled_only: bool = False) -> List[Persona]:
        """
        List all personas.

        Args:
            enabled_only: If True, only return enabled personas

        Returns:
            List[Persona]: List of persona objects
        """
        try:
            query = self.table.select("*")
            if enabled_only:
                query = query.eq("enabled", True)

            response = query.execute()
            personas = []
            for data in response.data:
                # Convert JSONB fields back to proper types
                persona = Persona(**data)
                personas.append(persona)
            return personas
        except Exception as e:
            print(f"Error listing personas: {e}")
            return []

    def get_persona(self, persona_id: str) -> Optional[Persona]:
        """
        Get a single persona by ID.

        Args:
            persona_id: Persona ID

        Returns:
            Optional[Persona]: Persona object or None if not found
        """
        try:
            response = self.table.select("*").eq("id", persona_id).execute()
            if response.data:
                return Persona(**response.data[0])
            return None
        except Exception as e:
            print(f"Error getting persona {persona_id}: {e}")
            return None

    def create_persona(self, persona: Persona) -> Optional[Persona]:
        """
        Create a new persona.

        Args:
            persona: Persona object to create

        Returns:
            Optional[Persona]: Created persona or None on error
        """
        try:
            # Convert Persona to dict, handling nested Pydantic models
            persona_dict = persona.model_dump(mode='json', exclude_none=False)

            response = self.table.insert(persona_dict).execute()
            if response.data:
                return Persona(**response.data[0])
            return None
        except Exception as e:
            print(f"Error creating persona: {e}")
            return None

    def update_persona(self, persona_id: str, updates: dict) -> Optional[Persona]:
        """
        Update a persona.

        Args:
            persona_id: Persona ID
            updates: Dictionary of fields to update

        Returns:
            Optional[Persona]: Updated persona or None on error
        """
        try:
            response = self.table.update(updates).eq("id", persona_id).execute()
            if response.data:
                return Persona(**response.data[0])
            return None
        except Exception as e:
            print(f"Error updating persona {persona_id}: {e}")
            return None

    def delete_persona(self, persona_id: str) -> bool:
        """
        Delete a persona.

        Args:
            persona_id: Persona ID

        Returns:
            bool: True if deleted successfully
        """
        try:
            self.table.delete().eq("id", persona_id).execute()
            return True
        except Exception as e:
            print(f"Error deleting persona {persona_id}: {e}")
            return False

    def update_llm_config(self, persona_id: str, llm_config: LLMConfig) -> Optional[Persona]:
        """
        Update LLM configuration for a persona.

        Args:
            persona_id: Persona ID
            llm_config: LLM configuration object

        Returns:
            Optional[Persona]: Updated persona or None on error
        """
        llm_config_dict = llm_config.model_dump(mode='json')
        return self.update_persona(persona_id, {"llm_config": llm_config_dict})

    def load_default_personas(self) -> int:
        """
        Load default personas from personas.json if table is empty.

        Returns:
            int: Number of personas loaded
        """
        try:
            # Check if table is empty
            response = self.table.select("count", count="exact").execute()
            if response.count and response.count > 0:
                print("Personas table already has data, skipping default load")
                return 0

            # Load from personas.json
            personas_json_path = Path(__file__).parent.parent / "personas.json"
            if not personas_json_path.exists():
                print(f"personas.json not found at {personas_json_path}")
                return 0

            with open(personas_json_path, 'r') as f:
                personas_data = json.load(f)

            loaded_count = 0
            for persona_data in personas_data:
                persona = Persona(**persona_data)
                if self.create_persona(persona):
                    loaded_count += 1
                    print(f"Loaded default persona: {persona.name}")

            return loaded_count
        except Exception as e:
            print(f"Error loading default personas: {e}")
            return 0
