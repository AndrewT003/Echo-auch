# core/paths.py
import os
import sys
import json
from pathlib import Path
from PySide6.QtWidgets import QFileDialog


def get_settings_path() -> Path:
    """
    ✅ Завжди використовуємо resources/settings.json
    — в IDE і в .exe однаково.
    """
    if getattr(sys, "frozen", False):
        # програма зібрана → resources поряд з .exe
        base = Path(sys.executable).parent / "resources"
    else:
        # запуск із Python → resources у проекті
        base = Path(__file__).parent.parent / "resources"

    base.mkdir(exist_ok=True)
    return base / "settings.json"


def load_saved_path() -> str | None:
    """Завантажує шлях до каталогу з settings.json"""
    settings_path = get_settings_path()

    if not settings_path.exists():
        print("⚠️ settings.json не знайдено:", settings_path)
        return None

    try:
        with open(settings_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            saved_path = data.get("save_dir")
            print("✅ Завантажено save_dir:", saved_path)
            return saved_path
    except Exception as e:
        print("❌ Помилка читання settings.json:", e)
        return None


def choose_and_save_path(parent=None) -> str | None:
    """Запитує каталог → зберігає settings.json"""
    folder = QFileDialog.getExistingDirectory(parent, "Оберіть каталог для збереження конфігів")

    if not folder:
        print("⚠️ Користувач не вибрав каталог")
        return None

    settings_path = get_settings_path()

    try:
        with open(settings_path, "w", encoding="utf-8") as f:
            json.dump({"save_dir": folder.replace("\\", "/")}, f, indent=2, ensure_ascii=False)

        print("✅ SAVE DIR збережено:", folder)
        print("✅ settings.json saved to:", settings_path)
        return folder.replace("\\", "/")
    except Exception as e:
        print("❌ Помилка збереження settings.json:", e)
        return None