"""
WebSocket connection manager for real-time agent updates.
"""
import json
from typing import List
from fastapi import WebSocket


class ConnectionManager:
    """Manages WebSocket connections and broadcasts messages."""

    def __init__(self):
        """Initialize connection manager."""
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        """
        Accept and register a new WebSocket connection.

        Args:
            websocket: WebSocket instance
        """
        await websocket.accept()
        self.active_connections.append(websocket)
        print(f"New WebSocket connection. Total: {len(self.active_connections)}")

    def disconnect(self, websocket: WebSocket):
        """
        Remove a WebSocket connection.

        Args:
            websocket: WebSocket instance
        """
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
            print(f"WebSocket disconnected. Total: {len(self.active_connections)}")

    async def send_personal_message(self, message: str, websocket: WebSocket):
        """
        Send a message to a specific WebSocket connection.

        Args:
            message: Message to send (JSON string)
            websocket: Target WebSocket
        """
        try:
            await websocket.send_text(message)
        except Exception as e:
            print(f"Error sending personal message: {e}")

    async def broadcast(self, message: dict):
        """
        Broadcast a message to all connected WebSocket clients.

        Args:
            message: Message dictionary (will be JSON serialized)
        """
        # Convert dict to JSON string
        message_json = json.dumps(message)

        # Send to all active connections
        disconnected = []
        for connection in self.active_connections:
            try:
                await connection.send_text(message_json)
            except Exception as e:
                print(f"Error broadcasting to connection: {e}")
                disconnected.append(connection)

        # Remove disconnected connections
        for connection in disconnected:
            self.disconnect(connection)

    async def broadcast_agent_update(self, agent_update: dict):
        """
        Broadcast an agent update to all clients.

        Args:
            agent_update: Agent update dictionary
        """
        await self.broadcast({
            "type": "agent_update",
            **agent_update
        })

    def get_connection_count(self) -> int:
        """
        Get number of active connections.

        Returns:
            int: Number of active connections
        """
        return len(self.active_connections)
