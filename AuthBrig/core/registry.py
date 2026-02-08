# core/registry.py
import json
import os


def load_registry(path: str = "resources/configs/key_registry.json") -> dict:
    """
    Завантажує JSON-реєстр ключів із файлу.
    Якщо файл відсутній або пошкоджений — повертає порожній словник.
    """
    if not os.path.exists(path):
        return {}

    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_registry(data: dict, path: str = "resources/configs/key_registry.json"):
    """
    Зберігає словник як JSON у вказаний шлях.
    Створює директорію, якщо її не існує.
    """
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
