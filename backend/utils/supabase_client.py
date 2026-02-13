"""
Supabase client initialization and connection management.
"""
import threading
from functools import lru_cache
from supabase import create_client, Client
from backend.config import get_settings

# Thread-local storage for Supabase clients used with asyncio.to_thread()
_thread_local = threading.local()


@lru_cache()
def get_supabase_client() -> Client:
    """
    Get cached Supabase client instance (main thread / asyncio event loop).

    Returns:
        Client: Supabase client instance
    """
    settings = get_settings()

    # Use service role key for backend operations (bypasses RLS)
    client = create_client(
        supabase_url=settings.SUPABASE_URL,
        supabase_key=settings.SUPABASE_SECRET_KEY
    )

    return client


def get_thread_supabase_client() -> Client:
    """
    Get thread-local Supabase client for use with asyncio.to_thread().

    Each worker thread gets its own client to avoid sharing the synchronous
    httpx client across threads (which is not thread-safe).

    Returns:
        Client: Thread-local Supabase client instance
    """
    if not hasattr(_thread_local, 'client'):
        settings = get_settings()
        _thread_local.client = create_client(
            supabase_url=settings.SUPABASE_URL,
            supabase_key=settings.SUPABASE_SECRET_KEY
        )
    return _thread_local.client


def test_connection() -> bool:
    """
    Test Supabase connection.

    Returns:
        bool: True if connection successful
    """
    try:
        client = get_supabase_client()
        # Test with a simple query
        client.table("personas").select("count", count="exact").execute()
        return True
    except Exception as e:
        print(f"Supabase connection test failed: {e}")
        return False
