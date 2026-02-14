"""
Standalone script to run a backend simulation with 2 agents.
Simulates the full flow without frontend, logging agent updates to console.
"""
import asyncio
import logging
import json
import sys
from typing import Dict, Any
from pathlib import Path

# Add project root to path
sys.path.append(str(Path(__file__).parent.parent))

from backend.config import get_settings
from backend.utils.connection_manager import ConnectionManager
from backend.utils.test_orchestrator import TestOrchestrator
from backend.utils.persona_repository import PersonaRepository
from backend.models import TestConfig, TestTarget, NetworkProfile, TestStatus

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger("SimulationRunner")

class MockConnectionManager(ConnectionManager):
    """Mocks ConnectionManager to print updates to console instead of WebSocket."""

    def __init__(self):
        super().__init__()
        self.updates = []

    async def broadcast(self, message: Dict[str, Any]):
        """Print broadcast messages to console."""
        msg_type = message.get("type")

        if msg_type == "agent_update":
            agent = message.get("persona")
            step = message.get("step_number")
            thought = message.get("thought")
            action = message.get("action", "")
            url = message.get("current_url")
            print(f"\n[AGENT UPDATE] {agent} (Step {step}):")
            print(f"  URL: {url}")
            print(f"  Thought: {thought}")
            if action:
                print(f"  Action: {action}")

        elif msg_type == "test_complete":
            print("\n[TEST COMPLETE]")
            print(json.dumps(message, indent=2, default=str))

        elif msg_type == "batch_progress":
            print(f"\n[BATCH] Batch {message.get('current_batch')}/{message.get('total_batches')}")

        self.updates.append(message)

async def run_simulation():
    """Run the simulation."""
    print("Initializing Simulation...")

    # 1. Initialize Mock Connection Manager
    mock_manager = MockConnectionManager()

    # 2. Initialize Repositories and Services
    repo = PersonaRepository()
    # Ensure default personas are loaded
    count = repo.load_default_personas()
    print(f"Loaded {count} default personas.")

    # Get all personas
    all_personas = repo.list_personas()
    if not all_personas:
        print("No personas found! Exiting.")
        return

    # Select 2 personas (Margaret and Alex if available, else first 2)
    selected_personas = []
    preferred_ids = ["margaret_67_retiree", "alex_32_trader"]

    for pid in preferred_ids:
        found = next((p for p in all_personas if p.id == pid), None)
        if found:
            selected_personas.append(found)

    # Fill remaining spots if needed
    if len(selected_personas) < 2:
        remaining = [p for p in all_personas if p not in selected_personas]
        selected_personas.extend(remaining[:2 - len(selected_personas)])

    print(f"Selected Personas: {[p.name for p in selected_personas]}")

    # 3. Create Test Configuration
    test_config = TestConfig(
        targets=[
            TestTarget(url="https://insectivelab.com/", name="Target A", is_control=True),
            TestTarget(url="https://www.bioloop.com.my/", name="Target B"),
        ],
        network_profile=NetworkProfile.FOUR_G,
        device_profile="Desktop", # Use Desktop for stability in headless
        enabled_persona_ids=[p.id for p in selected_personas],
        locale="en-US",
        ai_instruction="Browse homepage for 2 minutes. Click 5 random links. Report dead ends."
    )

    # 4. Initialize Orchestrator
    orchestrator = TestOrchestrator(mock_manager)

    # 5. Start Test
    print(f"Starting test with {len(selected_personas)} agents...")
    test_id = await orchestrator.start_test(test_config, selected_personas)
    print(f"Test ID: {test_id}")

    # 6. Poll for completion
    while True:
        status = orchestrator.get_test_status(test_id)
        if not status:
            print("Test status not found!")
            break

        current_status = status.get("status")
        if current_status in [TestStatus.COMPLETED, TestStatus.FAILED, TestStatus.STOPPED]:
            print(f"\nTest finished with status: {current_status}")
            break

        await asyncio.sleep(2)

if __name__ == "__main__":
    asyncio.run(run_simulation())
