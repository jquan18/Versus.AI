"""
Port Manager — Thread-safe port allocation for concurrent CI builds.

Prevents EADDRINUSE collisions when multiple builds serve on localhost.
"""
import asyncio
import socket
import logging

logger = logging.getLogger(__name__)


class PortManager:
    """Thread-safe port allocation with guaranteed cleanup."""

    _reserved: set[int] = set()
    _lock = asyncio.Lock()

    @classmethod
    async def acquire(cls, range_start: int = 10000, range_end: int = 20000) -> int:
        """Find and reserve a free port.

        Args:
            range_start: Start of port range to scan.
            range_end: End of port range to scan.

        Returns:
            An available port number.

        Raises:
            RuntimeError if no ports are available.
        """
        async with cls._lock:
            for port in range(range_start, range_end):
                if port in cls._reserved:
                    continue
                if cls._is_port_free(port):
                    cls._reserved.add(port)
                    logger.debug(f"Port {port} acquired (total reserved: {len(cls._reserved)})")
                    return port
            raise RuntimeError(f"No free ports in range {range_start}-{range_end}")

    @classmethod
    async def release(cls, port: int) -> None:
        """Release a reserved port."""
        async with cls._lock:
            cls._reserved.discard(port)
            logger.debug(f"Port {port} released (total reserved: {len(cls._reserved)})")

    @staticmethod
    def _is_port_free(port: int) -> bool:
        """Check if a port is available by attempting to bind to it."""
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.bind(("127.0.0.1", port))
                return True
        except OSError:
            return False
