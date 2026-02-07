"""
API key encryption utilities using Fernet symmetric encryption.
"""
import base64
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.backends import default_backend
from backend.config import get_settings


class APIKeyEncryptor:
    """Encrypts and decrypts API keys using Fernet symmetric encryption."""

    def __init__(self):
        """
        Initialize encryptor with key derived from settings secret.

        Uses PBKDF2 key derivation function to convert the user-provided
        secret into a proper Fernet encryption key.
        """
        settings = get_settings()
        secret = settings.API_KEY_ENCRYPTION_SECRET

        # Validate secret strength (already validated in Settings, but double-check)
        if len(secret) < 32:
            raise ValueError(
                f"API_KEY_ENCRYPTION_SECRET too short: {len(secret)} < 32 chars"
            )

        # Use PBKDF2 to derive proper 32-byte key from secret
        # Salt is fixed (not secret) to ensure deterministic key derivation
        # This allows the same secret to decrypt keys across restarts
        salt = b"versus_ai_encryption_salt_v1_2026"

        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=100000,  # OWASP recommendation
            backend=default_backend()
        )

        # Derive key and encode for Fernet
        key_bytes = kdf.derive(secret.encode())
        key = base64.urlsafe_b64encode(key_bytes)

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
