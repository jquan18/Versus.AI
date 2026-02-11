"""
Persona management API endpoints.
"""
from typing import List
from fastapi import APIRouter, HTTPException, status, Query
from pydantic import BaseModel
from openai import AsyncOpenAI
from backend.models import Persona, LLMConfig
from backend.utils import PersonaRepository, LLMFactory, APIKeyEncryptor
from backend.utils.population_engine import PopulationEngine
from backend.config import get_settings

router = APIRouter(prefix="/api/personas", tags=["personas"])


class PersonaCreateRequest(BaseModel):
    """Request model for creating a custom persona."""
    name: str
    age: int
    archetype: str
    icon: str
    quit_threshold: int
    traits: str
    triggers: List[str]
    browser_config: dict
    llm_config: LLMConfig | None = None


class PersonaUpdateRequest(BaseModel):
    """Request model for updating a persona."""
    enabled: bool | None = None
    quit_threshold: int | None = None
    llm_config: LLMConfig | None = None


class LLMConfigTestRequest(BaseModel):
    """Request model for testing LLM configuration."""
    provider: str
    model: str
    api_key: str
    base_url: str | None = None
    temperature: float = 0.7


class LLMConfigUpdateRequest(BaseModel):
    """Request model for updating LLM config (accepts PLAIN api_key, encrypts server-side)."""
    provider: str
    model: str
    api_key: str  # Plain text (encrypted by server before storage)
    base_url: str | None = None
    temperature: float = 0.7
    max_tokens: int | None = None
    custom_params: dict = {}


@router.get("", response_model=List[Persona])
async def list_personas(enabled_only: bool = False):
    """
    List all personas.

    Args:
        enabled_only: If True, only return enabled personas

    Returns:
        List[Persona]: List of persona objects
    """
    repository = PersonaRepository()
    personas = repository.list_personas(enabled_only=enabled_only)
    return personas


@router.get("/{persona_id}", response_model=Persona)
async def get_persona(persona_id: str):
    """
    Get a single persona by ID.

    Args:
        persona_id: Persona ID

    Returns:
        Persona: Persona object

    Raises:
        HTTPException: 404 if persona not found
    """
    repository = PersonaRepository()
    persona = repository.get_persona(persona_id)
    if not persona:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Persona {persona_id} not found"
        )
    return persona


@router.post("", response_model=Persona, status_code=status.HTTP_201_CREATED)
async def create_persona(request: PersonaCreateRequest):
    """
    Create a new custom persona.

    Args:
        request: Persona creation request

    Returns:
        Persona: Created persona

    Raises:
        HTTPException: 400 if creation fails
    """
    repository = PersonaRepository()

    # Generate persona ID
    persona_id = f"{request.name.lower()}_{request.age}_{request.archetype}"

    # Create persona object
    persona = Persona(
        id=persona_id,
        name=request.name,
        age=request.age,
        archetype=request.archetype,
        icon=request.icon,
        enabled=True,
        quit_threshold=request.quit_threshold,
        metric_name="frustration",  # Default, can be derived from archetype
        traits=request.traits,
        triggers=request.triggers,
        browser_config=request.browser_config,
        llm_config=request.llm_config
    )

    created_persona = repository.create_persona(persona)
    if not created_persona:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to create persona"
        )

    return created_persona


@router.patch("/{persona_id}", response_model=Persona)
async def update_persona(persona_id: str, request: PersonaUpdateRequest):
    """
    Update a persona.

    Args:
        persona_id: Persona ID
        request: Update request with fields to modify

    Returns:
        Persona: Updated persona

    Raises:
        HTTPException: 404 if persona not found, 400 if update fails
    """
    repository = PersonaRepository()

    # Build updates dict
    updates = {}
    if request.enabled is not None:
        updates["enabled"] = request.enabled
    if request.quit_threshold is not None:
        updates["quit_threshold"] = request.quit_threshold
    if request.llm_config is not None:
        updates["llm_config"] = request.llm_config.model_dump(mode='json')

    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields to update"
        )

    updated_persona = repository.update_persona(persona_id, updates)
    if not updated_persona:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Persona {persona_id} not found"
        )

    return updated_persona


@router.patch("/{persona_id}/toggle", response_model=Persona)
async def toggle_persona(persona_id: str):
    """
    Toggle persona enabled/disabled state.

    Args:
        persona_id: Persona ID

    Returns:
        Persona: Updated persona with toggled state

    Raises:
        HTTPException: 404 if persona not found
    """
    repository = PersonaRepository()

    # Get current persona
    persona = repository.get_persona(persona_id)
    if not persona:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Persona {persona_id} not found"
        )

    # Toggle enabled state
    updated_persona = repository.update_persona(
        persona_id,
        {"enabled": not persona.enabled}
    )

    return updated_persona


@router.delete("/{persona_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_persona(persona_id: str):
    """
    Delete a persona.

    Args:
        persona_id: Persona ID

    Raises:
        HTTPException: 404 if persona not found
    """
    repository = PersonaRepository()
    success = repository.delete_persona(persona_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Persona {persona_id} not found"
        )


@router.get("/llm-providers", response_model=dict)
async def get_llm_providers():
    """
    Get available LLM providers and their supported models.

    Returns:
        dict: Provider configurations
    """
    import json
    from pathlib import Path

    defaults_path = Path(__file__).parent.parent / "llm_defaults.json"
    with open(defaults_path, 'r') as f:
        defaults = json.load(f)

    return defaults


@router.post("/{persona_id}/llm-config", response_model=Persona)
async def update_persona_llm_config(persona_id: str, request: LLMConfigUpdateRequest):
    """
    Update LLM configuration for a persona.

    Accepts plain text API key in request, encrypts it server-side before storage.

    Args:
        persona_id: Persona ID
        request: LLM configuration with plain API key

    Returns:
        Persona: Updated persona

    Raises:
        HTTPException: 400 if validation fails, 404 if persona not found
    """
    repository = PersonaRepository()
    factory = LLMFactory()
    encryptor = APIKeyEncryptor()

    # Encrypt API key before storage
    encrypted_key = encryptor.encrypt(request.api_key)

    # Create LLMConfig with encrypted key
    llm_config = LLMConfig(
        provider=request.provider,
        model=request.model,
        api_key_encrypted=encrypted_key,
        base_url=request.base_url,
        temperature=request.temperature,
        max_tokens=request.max_tokens,
        custom_params=request.custom_params
    )

    # Validate configuration (makes test API call)
    is_valid, message = factory.validate_llm_config(llm_config)
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"LLM configuration validation failed: {message}"
        )

    # Update persona
    updated_persona = repository.update_llm_config(persona_id, llm_config)
    if not updated_persona:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Persona {persona_id} not found"
        )

    return updated_persona


@router.post("/{persona_id}/llm-config/test", response_model=dict)
async def test_llm_config(persona_id: str, request: LLMConfigTestRequest):
    """
    Test LLM configuration without saving.

    Args:
        persona_id: Persona ID
        request: LLM configuration to test

    Returns:
        dict: Test result with validity status
    """
    # Create temporary LLMConfig for testing
    encryptor = APIKeyEncryptor()
    encrypted_key = encryptor.encrypt(request.api_key)

    llm_config = LLMConfig(
        provider=request.provider,
        model=request.model,
        api_key_encrypted=encrypted_key,
        base_url=request.base_url,
        temperature=request.temperature
    )

    factory = LLMFactory()
    is_valid, message = factory.validate_llm_config(llm_config)

    return {
        "valid": is_valid,
        "message": message
    }


# ============================================
# Population Engine Endpoints
# ============================================


class SaveGeneratedRequest(BaseModel):
    """Request model for saving generated personas."""
    personas: List[dict]


@router.post("/generate")
async def generate_personas(
    demographic_spec: str,
    n: int = Query(7, ge=3, le=20),
    use_llm: bool = Query(False),
):
    """Generate diverse personas from demographic specification.

    Args:
        demographic_spec: e.g., "70% teenager, salary top 20%, Southeast Asia"
        n: Number of personas (default 7, max 20)
        use_llm: If True, use LLM to generate (slower, more creative)

    Returns:
        List of persona dicts (NOT saved to DB — user reviews first)
    """
    llm_client = None
    if use_llm:
        settings = get_settings()
        api_key = settings.get_maynor_api_key()
        if api_key:
            llm_client = AsyncOpenAI(
                api_key=api_key,
                base_url=settings.MAYNOR_BASE_URL + "/v1"
            )

    engine = PopulationEngine(llm_client=llm_client)
    if use_llm and llm_client:
        persona_dicts = await engine.generate_from_llm(demographic_spec, n)
    else:
        persona_dicts = engine.generate_from_templates(demographic_spec, n)

    return persona_dicts


@router.post("/save-generated")
async def save_generated_personas(request: SaveGeneratedRequest):
    """Save user-confirmed generated personas to Supabase.

    Args:
        request: List of persona dicts to save

    Returns:
        List of saved persona dicts
    """
    repository = PersonaRepository()
    saved = []

    for p_dict in request.personas:
        try:
            # Ensure metric_name is set based on archetype
            archetype = p_dict.get("archetype", "accessibility_focused")
            metric_map = {
                "accessibility_focused": "frustration",
                "speed_focused": "impatience",
                "security_focused": "alarm_level",
            }
            p_dict.setdefault("metric_name", metric_map.get(archetype, "frustration"))
            p_dict.setdefault("enabled", True)
            p_dict.setdefault("browser_config", {"step_timeout": 60, "max_steps": 25, "max_failures": 3})

            persona = Persona(**p_dict)
            created = repository.create_persona(persona)
            if created:
                saved.append(created)
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Failed to save persona {p_dict.get('name', 'unknown')}: {e}"
            )

    return saved
