"""Authenticated encryption for merchant platform credentials.

Only ciphertext is stored. Every helper raises a stable Chinese error and never
includes plaintext, ciphertext or key material in the exception message.
"""

from cryptography.fernet import Fernet, InvalidToken

from .contracts import DouyinError

PREFIX = "CREDENTIAL_"


def _key(settings):
    primary = getattr(settings, "credential_encryption_key", None)
    fallback = getattr(settings, "model_config_encryption_key", None)
    secret = primary or fallback
    name = "CREDENTIAL_ENCRYPTION_KEY" if primary else "MODEL_CONFIG_ENCRYPTION_KEY"
    if not secret:
        raise DouyinError("CREDENTIAL_KEY_MISSING", f"管理员尚未配置凭据加密密钥 {name}")
    try:
        return Fernet(secret.get_secret_value().encode())
    except (TypeError, ValueError) as exc:
        raise DouyinError("CREDENTIAL_KEY_INVALID", f"{name} 不是合法的 Fernet 密钥") from exc


def encrypt_secret(settings, value):
    if not isinstance(value, str) or not value:
        raise DouyinError("CREDENTIAL_EMPTY", "平台凭据为空，不能保存")
    return _key(settings).encrypt(value.encode()).decode()


def decrypt_secret(settings, ciphertext):
    if not isinstance(ciphertext, str) or not ciphertext:
        raise DouyinError("CREDENTIAL_DECRYPT_FAILED", "平台凭据缺失，请重新授权")
    try:
        return _key(settings).decrypt(ciphertext.encode()).decode()
    except (InvalidToken, TypeError, ValueError) as exc:
        raise DouyinError("CREDENTIAL_DECRYPT_FAILED", "平台凭据无法解密，请重新授权或检查加密主密钥") from exc