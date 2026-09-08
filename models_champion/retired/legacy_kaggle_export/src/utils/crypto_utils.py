import os
import logging

logger = logging.getLogger("CryptoUtils")

_fernet = None

def get_fernet():
    global _fernet
    if _fernet is None:
        try:
            # try to load dotenv if available
            try:
                from dotenv import load_dotenv
                project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
                env_path = os.path.join(project_root, ".env")
                load_dotenv(env_path)
            except ImportError:
                pass

            secret_key = os.getenv("SECRET_KEY", "")
            from cryptography.fernet import Fernet
            # Fernet key needs to be 32 url-safe base64-encoded bytes.
            if secret_key:
                _fernet = Fernet(secret_key.encode('utf-8'))
            else:
                logger.warning("SECRET_KEY not found. Fallback to session key.")
                _fernet = Fernet(Fernet.generate_key())
        except Exception as e:
            logger.error(f"Failed to load SECRET_KEY: {e}")
            from cryptography.fernet import Fernet
            _fernet = Fernet(Fernet.generate_key())
    return _fernet

def encrypt_value(value: str) -> str:
    if not value:
        return value
    # Avoid double encryption
    if value.startswith("gAAAAA"):
        return value
    try:
        return get_fernet().encrypt(value.encode('utf-8')).decode('utf-8')
    except Exception as e:
        logger.error(f"Encrypt error: {e}")
        return value

def decrypt_value(value: str) -> str:
    if not value:
        return value
    if not value.startswith("gAAAAA"):
        return value
    try:
        from cryptography.fernet import InvalidToken
        return get_fernet().decrypt(value.encode('utf-8')).decode('utf-8')
    except Exception as e:
        logger.error(f"Decrypt error: {e}")
        return value
