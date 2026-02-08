# core/crypto_utils.py
import json
import base64
from Crypto.Cipher import AES
from Crypto.Random import get_random_bytes


def encrypt_config(data: dict):
    """
    Шифрує JSON-словник AES-256-EAX.
    У blob записуємо: [nonce][tag][ciphertext][aes_key]
    Повертає (blob_bytes, aes_key_base64)
    """
    aes_key = get_random_bytes(32)
    cipher = AES.new(aes_key, AES.MODE_EAX)
    payload = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
    ciphertext, tag = cipher.encrypt_and_digest(payload)

    # порядок важливий: nonce + tag + ciphertext + key
    blob = cipher.nonce + tag + ciphertext + aes_key
    return blob, base64.b64encode(aes_key).decode("utf-8")


def decrypt_config(blob: bytes):
    """
    Розшифровує blob, у якому AES-ключ збережено наприкінці файлу.
    Очікує структуру: [nonce][tag][ciphertext][key]
    """
    if len(blob) < 64:
        raise ValueError("Blob занадто короткий або пошкоджений")

    nonce = blob[:16]
    tag = blob[16:32]
    aes_key = blob[-32:]           # останні 32 байти — AES-ключ
    ciphertext = blob[32:-32]      # усе між tag і ключем

    cipher = AES.new(aes_key, AES.MODE_EAX, nonce=nonce)
    data = cipher.decrypt_and_verify(ciphertext, tag)
    return json.loads(data.decode("utf-8"))
