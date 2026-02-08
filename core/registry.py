import os
import json

# 📂 Стандартні шляхи
DEFAULT_SAVE_DIR = "resources/configs"
DEFAULT_REGISTRY = os.path.join(DEFAULT_SAVE_DIR, "key_registry.json")
os.makedirs(DEFAULT_SAVE_DIR, exist_ok=True)


# ==========================================================
#   🔹 Завантаження реєстру
# ==========================================================
def load_registry(path: str = None) -> dict:
    reg_file = path or DEFAULT_REGISTRY

    if not os.path.exists(reg_file):
        return {}

    try:
        with open(reg_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError as e:
        print(f"[ERROR] JSONDecodeError у {reg_file}: {e}")
        return {}
    except Exception as e:
        print(f"[ERROR] Не вдалося завантажити {reg_file}: {e}")
        return {}


# ==========================================================
#   🔹 Збереження реєстру
# ==========================================================
def _encode_bytes(o):
    """Допоміжна функція: конвертує bytes → utf-8 string"""
    if isinstance(o, bytes):
        return o.decode("utf-8")
    raise TypeError(f"Object of type {type(o)} is not JSON serializable")


def save_registry(reg: dict, path: str = None):
    reg_file = path or DEFAULT_REGISTRY
    os.makedirs(os.path.dirname(reg_file), exist_ok=True)

    try:
        with open(reg_file, "w", encoding="utf-8") as f:
            json.dump(
                reg,
                f,
                indent=2,
                ensure_ascii=False,
                default=_encode_bytes      # ✅ ГОЛОВНЕ FIX
            )
        return True
    except Exception as e:
        print(f"[ERROR] Не вдалося зберегти реєстр у {reg_file}: {e}")
        return False


# ==========================================================
#   🔹 Допоміжні функції
# ==========================================================
def get_unit_entry(reg: dict, unit_name: str):
    return reg.get(unit_name)


def get_aes_key(reg: dict, unit_name: str) -> str | None:
    entry = reg.get(unit_name)
    return entry.get("aes_key_base64") if entry else None


def remove_unit_entry(path: str, unit_name: str):
    reg = load_registry(path)
    if unit_name in reg:
        reg.pop(unit_name)
        save_registry(reg, path)
        return True
    return False


def list_units(reg: dict):
    return list(reg.keys())


def cleanup_registry(path: str):
    reg = load_registry(path)
    removed = []

    for name, info in list(reg.items()):
        file_path = info.get("config_file")
        if not file_path or not os.path.exists(file_path):
            removed.append(name)
            reg.pop(name)

    if removed:
        save_registry(reg, path)
        print(f"[INFO] Видалено з реєстру: {', '.join(removed)}")
    else:
        print("[INFO] Реєстр чистий.")

    return removed
