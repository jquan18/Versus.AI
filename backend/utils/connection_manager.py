"""
WebSocket connection manager for real-time agent updates.
"""
import json
import logging
from typing import List, Dict, Any
from fastapi import WebSocket


class ConnectionManager:
    """Manages WebSocket connections and broadcasts messages."""

    def __init__(self) -> None:
        """Initialize connection manager."""
        self.active_connections: List[WebSocket] = []
        self.logger = logging.getLogger(__name__)

    async def connect(self, websocket: WebSocket) -> None:
        """
        Accept and register a new WebSocket connection.

        Args:
            websocket: WebSocket instance
        """
        await websocket.accept()
        self.active_connections.append(websocket)
        self.logger.info(f"New WebSocket connection. Total: {len(self.active_connections)}")

    def disconnect(self, websocket: WebSocket) -> None:
        """
        Remove a WebSocket connection.

        Args:
            websocket: WebSocket instance
        """
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
            self.logger.info(f"WebSocket disconnected. Total: {len(self.active_connections)}")

    async def send_personal_message(self, message: str, websocket: WebSocket) -> None:
        """
        Send a message to a specific WebSocket connection.

        Args:
            message: Message to send (JSON string)
            websocket: Target WebSocket
        """
        try:
            await websocket.send_text(message)
        except Exception as e:
            self.logger.error(f"Error sending personal message: {e}", exc_info=True)

    async def broadcast(self, message: Dict[str, Any]) -> None:
        """
        Broadcast a message to all connected WebSocket clients.

        Args:
            message: Message dictionary (will be JSON serialized)
        """
        # Convert dict to JSON string (protected to avoid crashing caller)
        try:
            message_json = json.dumps(message, default=str)
        except Exception as e:
            self.logger.error(f"JSON serialization failed: {e}", exc_info=True)
            return

        # Send to all active connections (copy list to avoid mutation during iteration)
        disconnected = []
        for connection in list(self.active_connections):
            try:
                await connection.send_text(message_json)
            except Exception as e:
                self.logger.error(f"Error broadcasting to connection: {e}", exc_info=True)
                disconnected.append(connection)

        # Remove disconnected connections
        for connection in disconnected:
            self.disconnect(connection)

    async def broadcast_agent_update(self, agent_update: Dict[str, Any]) -> None:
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
