"""
Supabase client initialization and connection management.
"""
from functools import lru_cache
from supabase import create_client, Client
from backend.config import get_settings


@lru_cache()
def get_supabase_client() -> Client:
    """
    Get cached Supabase client instance.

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
