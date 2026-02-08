#/core/auth_loader.py
import json
import base64
from Crypto.Cipher import AES
from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox, QLineEdit

from core.hw import get_gpu_guids


def load_brigade_auth_config():
    # вибір файлу
    path, _ = QFileDialog.getOpenFileName(
        None,
        "Виберіть конфігураційний файл від корпусу (.bin)",
        "",
        "Config files (*.bin)"
    )
    if not path:
        return None

    with open(path, "rb") as f:
        blob = f.read()

    if len(blob) < 64:
        QMessageBox.critical(None, "Помилка", "Файл пошкоджено або невалідний.")
        return None

    # ✅ примусове введення AES ключа
    aes_b64, ok = QInputDialog.getText(
        None,
        "Авторизація",
        "Введіть AES ключ (Base64):",
        QLineEdit.Password
    )
    if not ok or not aes_b64.strip():
        return None

    try:
        aes_key = base64.b64decode(aes_b64.strip())
    except Exception:
        QMessageBox.critical(None, "Помилка", "Невірний формат AES ключа.")
        return None

    # ✅ розшифрування
    nonce = blob[:16]
    tag = blob[16:32]
    ciphertext = blob[32:]

    try:
        cipher = AES.new(aes_key, AES.MODE_EAX, nonce=nonce)
        cfg = json.loads(cipher.decrypt_and_verify(ciphertext, tag).decode("utf-8"))
    except Exception:
        QMessageBox.critical(None, "❌ Невірний ключ", "Файл не розшифровано.")
        return None

    # ✅ перевірка GUID GPU (якщо конфіг привʼязаний)
    cfg_guid = cfg.get("gpu_guid")
    if cfg_guid:
        normalized_expected = cfg_guid.replace("\\", "").lower()
        found = [g.replace("\\", "").lower() for g in get_gpu_guids()]

        if normalized_expected not in found:
            QMessageBox.critical(None, "❌ Конфіг не для цього ПК", "GUID не співпадає.")
            return None

    # ✅ запис у реєстр
    from core.registry import load_registry, save_registry

    reg = load_registry()

    # ❗ перетворюємо gpu_guid з set → list (JSON не вміє set)
    gpu_guid_json = cfg.get("gpu_guid")
    if isinstance(gpu_guid_json, set):
        gpu_guid_json = list(gpu_guid_json)

    unit_name = cfg.get("unit_name", "Бригада")

    reg[unit_name] = {
        "unit_id": cfg.get("unit_id"),
        "config_file": path,
        "aes_key_base64": aes_b64.strip(),
        "valid_until": cfg.get("valid_until"),
        "public_key_pem": cfg.get("public_key_pem"),
        "parent_public_key_pem": cfg.get("parent_public_key_pem"),
        "signature": cfg.get("signature"),
        "issued_by_unit_id": cfg.get("issued_by_unit_id"),
        "issued_at": cfg.get("issued_at"),
        "gpu_guid": gpu_guid_json
    }

    save_registry(reg)

    QMessageBox.information(None, "Авторизація успішна", f"✅ Підрозділ: {unit_name}")

    return cfg  # 👈 повертаємо конфіг назад у main.py
