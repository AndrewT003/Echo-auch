# core/crypto_utils.py
import json
import base64
from Crypto.Cipher import AES
from Crypto.Random import get_random_bytes


def _encode_bytes(o):
    """Конвертує bytes у UTF-8 string для JSON-серіалізації."""
    if isinstance(o, bytes):
        return o.decode("utf-8")  # Можна змінити на base64.b64encode(o).decode()
    raise TypeError(f"Object of type {type(o)} is not JSON serializable")


def encrypt_config(data: dict):
    """
    Шифрує JSON-словник AES-256-EAX.
    У файл записуємо тільки: nonce + tag + ciphertext.
    Повертає кортеж: (blob_bytes, aes_key_base64).
    """
    aes_key = get_random_bytes(32)
    cipher = AES.new(aes_key, AES.MODE_EAX)

    payload = json.dumps(
        data,
        ensure_ascii=False,
        indent=2,
        default=_encode_bytes      # ✅ критично необхідно
    ).encode("utf-8")

    ciphertext, tag = cipher.encrypt_and_digest(payload)

    blob = cipher.nonce + tag + ciphertext
    return blob, base64.b64encode(aes_key).decode("utf-8")


def decrypt_config_with_key(blob: bytes, aes_key: bytes):
    """
    Розшифрувати blob (nonce|tag|ciphertext) за заданим aes_key (bytes).
    Повертає dict.
    """
    if len(blob) < 48:
        raise ValueError("Blob занадто короткий або пошкоджений")

    nonce = blob[:16]
    tag = blob[16:32]
    ciphertext = blob[32:]

    cipher = AES.new(aes_key, AES.MODE_EAX, nonce=nonce)
    data = cipher.decrypt_and_verify(ciphertext, tag)

    return json.loads(data.decode("utf-8"))
