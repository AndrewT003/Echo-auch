# core/paths.py
import os
import json
from PySide6.QtWidgets import QFileDialog, QMessageBox
import sys

USER_PATH_FILE = os.path.expanduser("~/.auth_config_path.json")

def load_saved_path():
    if os.path.exists(USER_PATH_FILE):
        try:
            with open(USER_PATH_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            path = data.get("path")
            if path and os.path.isdir(path):
                return path
        except Exception as e:
            print(f"[paths.py] Помилка читання шляху: {e}")
    return None

def choose_and_save_path(parent=None):
    print("[DEBUG] Відкриваю діалог вибору папки...")  # ← ДЛЯ ТЕСТУ
    path = QFileDialog.getExistingDirectory(
        parent,
        "Оберіть папку для збереження конфігів",
        os.path.expanduser("~/Desktop")
    )
    print(f"[DEBUG] Вибрано: {path}")  # ← ДЛЯ ТЕСТУ

    if not path:
        QMessageBox.warning(parent, "Вибір каталогу", "Каталог не вибрано — дію скасовано.")
        return None

    # Зберігаємо
    try:
        with open(USER_PATH_FILE, "w", encoding="utf-8") as f:
            json.dump({"path": path}, f, indent=2, ensure_ascii=False)
        print(f"[DEBUG] Шлях збережено: {USER_PATH_FILE}")
    except Exception as e:
        QMessageBox.critical(parent, "Помилка", f"Не вдалося зберегти шлях:\n{e}")
        return None

    return path


def get_default_config_dir():
    """Повертає шлях до папки configs поруч із виконуваним файлом."""
    if getattr(sys, 'frozen', False):
        # Якщо .exe (PyInstaller)
        exe_dir = os.path.dirname(sys.executable)
    else:
        exe_dir = os.path.dirname(os.path.abspath(__file__))

    return os.path.join(exe_dir, "configs")


