"""
API key encryption utilities using Fernet symmetric encryption.
"""
import base64
from cryptography.fernet import Fernet
from backend.config import get_settings


class APIKeyEncryptor:
    """Encrypts and decrypts API keys using Fernet symmetric encryption."""

    def __init__(self):
        """Initialize encryptor with key from settings."""
        settings = get_settings()
        secret = settings.API_KEY_ENCRYPTION_SECRET

        # Ensure key is exactly 32 bytes
        key = base64.urlsafe_b64encode(secret.encode().ljust(32)[:32])
        self.cipher = Fernet(key)

    def encrypt(self, api_key: str) -> str:
        """
        Encrypt an API key.

        Args:
            api_key: Plain text API key

        Returns:
            str: Encrypted API key (base64 encoded)
        """
        encrypted_bytes = self.cipher.encrypt(api_key.encode())
        return encrypted_bytes.decode()

    def decrypt(self, encrypted_key: str) -> str:
        """
        Decrypt an API key.

        Args:
            encrypted_key: Encrypted API key (base64 encoded)

        Returns:
            str: Plain text API key
        """
        decrypted_bytes = self.cipher.decrypt(encrypted_key.encode())
        return decrypted_bytes.decode()

    def test_encryption(self) -> bool:
        """
        Test encryption/decryption roundtrip.

        Returns:
            bool: True if test passes
        """
        try:
            test_key = "sk-test-1234567890"
            encrypted = self.encrypt(test_key)
            decrypted = self.decrypt(encrypted)
            return test_key == decrypted
        except Exception as e:
            print(f"Encryption test failed: {e}")
            return False
