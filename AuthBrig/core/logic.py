# core/logic.py
import os
import uuid
import base64
import json
from datetime import datetime, timedelta

from core.crypto_utils import encrypt_config
from core.registry import load_registry, save_registry

from Crypto.Signature import pkcs1_15
from Crypto.Hash import SHA256
from Crypto.PublicKey import RSA


def safe_filename(name: str) -> str:
    invalid = ["/", "\\", ":", "*", "?", '"', "<", ">", "|"]
    for ch in invalid:
        name = name.replace(ch, "-")
    return name.replace(" ", "_").strip()


def _to_str_if_bytes(value):
    """Конвертує bytes → str, якщо потрібно"""
    if isinstance(value, bytes):
        return value.decode("utf-8")
    return value


def _is_empty_key(key):
    """Перевіряє, чи ключ порожній (None, пустий рядок, або пусті bytes)"""
    if key is None:
        return True
    if isinstance(key, bytes):
        return len(key) == 0
    if isinstance(key, str):
        return not key.strip()
    return True


def generate_config(unit, save_dir: str, registry_path: str, days_valid=30, overwrite=True):
    """
    Генерує, підписує і шифрує конфіг.
    ✅ Правильний підпис: якщо є parent — підписує він, якщо ні — unit.
    ✅ Додає private_key_pem у конфіг.
    """

    print(f"🔧 Генерую конфіг для: {unit.name} ({unit.unit_id})")
    print(f"📁 Каталог збереження: {save_dir}")

    os.makedirs(save_dir, exist_ok=True)

    # === 1. Генеруємо ключі підрозділу, якщо їх немає ===
    if _is_empty_key(getattr(unit, "public_key", None)) or _is_empty_key(getattr(unit, "private_key", None)):
        print(f"⚠️ У {unit.name} немає ключів — генерую...")
        unit.generate_keys()

    parent = unit.parent

    # === 2. Визначаємо, хто підписує конфіг ===
    if parent:
        print(f"🔍 Батьківський підрозділ: {parent.name} ({parent.unit_id})")

        # ✅ Перевіряємо, чи є у батька приватний ключ
        parent_priv = getattr(parent, "private_key", None)

        if _is_empty_key(parent_priv):
            print(f"⚠️ У батька {parent.name} немає приватного ключа — генерую...")
            parent.generate_keys()

            # ✅ ВАЖЛИВО: Зберігаємо оновлене дерево
            from core.organisation import save_tree_to_file
            root = parent
            while root.parent:
                root = root.parent
            save_tree_to_file(root)
            print(f"✅ Ключі батька {parent.name} збережено")

        issuer = parent
    else:
        print(f"🔐 Самопідписаний конфіг (root)")
        issuer = unit

    # === 3. Формуємо конфіг ===
    cfg = {
        "config_version": "1.0",
        "id": str(uuid.uuid4()),
        "unit_id": unit.unit_id,
        "unit_name": unit.name,
        "issued_by_unit_id": issuer.unit_id if parent else None,
        "issued_at": datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
        "valid_until": (datetime.utcnow() + timedelta(days=days_valid)).replace(microsecond=0).isoformat() + "Z",
        "public_key_pem": _to_str_if_bytes(unit.public_key),
        "private_key_pem": _to_str_if_bytes(unit.private_key),  # ✅ ДОДАНО
        "parent_public_key_pem": _to_str_if_bytes(parent.public_key) if parent else None,
        "gpu_guid": getattr(unit, "gpu_guid", None),
        "meta": {"note": ""}
    }

    # === 4. ПІДПИС ===
    cfg_to_sign = cfg.copy()
    cfg_to_sign.pop("signature", None)

    raw = json.dumps(
        cfg_to_sign,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False
    ).encode("utf-8")

    digest = SHA256.new(raw)

    # ✅ Перевірка приватного ключа issuer
    issuer_priv = getattr(issuer, "private_key", None)

    if _is_empty_key(issuer_priv):
        print(f"❌ КРИТИЧНА ПОМИЛКА: У {issuer.name} немає приватного ключа")
        print(f"   issuer.private_key = {repr(issuer_priv)}")
        raise ValueError(f"❌ Не знайдено приватного ключа у видавця {issuer.name}")

    # Конвертуємо bytes → str для RSA.import_key()
    issuer_priv_str = _to_str_if_bytes(issuer_priv)

    try:
        priv_key_obj = RSA.import_key(issuer_priv_str)
    except Exception as e:
        print(f"❌ Помилка імпорту ключа: {e}")
        raise ValueError(f"❌ Помилка імпорту приватного ключа {issuer.name}: {e}")

    signature = pkcs1_15.new(priv_key_obj).sign(digest)
    cfg["signature"] = base64.b64encode(signature).decode("utf-8")

    # === 5. Шифрування ===
    blob, aes_key_b64 = encrypt_config(cfg)

    filename = f"{safe_filename(unit.name)}.bin"
    path = os.path.join(save_dir, filename)

    print(f"💾 Зберігаю файл: {path}")

    with open(path, "wb") as f:
        f.write(blob)

    print(f"✅ Файл збережено: {path}")

    # === 6. Оновлюємо registry.json ===
    reg = load_registry(registry_path)
    reg[unit.name] = {
        "unit_id": unit.unit_id,
        "config_file": path,
        "aes_key_base64": aes_key_b64,
        "issued_at": cfg["issued_at"],
        "valid_until": cfg["valid_until"],
        "public_key_pem": cfg["public_key_pem"],
        "parent_public_key_pem": cfg["parent_public_key_pem"],
        "signature": cfg["signature"],
        "gpu_guid": cfg.get("gpu_guid")
    }
    save_registry(reg, registry_path)

    return f"✅ {unit.name} — конфіг збережено (до {cfg['valid_until'][:10]})"