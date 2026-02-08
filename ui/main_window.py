import os
import json
import uuid
import base64
from datetime import datetime, timedelta
from PySide6.QtGui import QCursor
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QGroupBox, QLabel, QLineEdit, QPlainTextEdit, QComboBox,
    QMessageBox, QStatusBar, QInputDialog, QTreeWidgetItem, QDialog,
    QVBoxLayout as QV, QRadioButton, QDialogButtonBox
)
from Crypto.Cipher import AES

from Crypto.Random import get_random_bytes
from core.logic import generate_config


from core.crypto_utils import encrypt_config, decrypt_config_with_key
from core.registry import load_registry, save_registry
from core.organisation import Unit, load_tree_from_file, save_tree_to_file
from ui.units_groupbox import UnitsGroupBox
from ui.theme_toggle import ThemeToggle
from ui.theme import apply_theme
from core.paths import load_saved_path, choose_and_save_path


TREE_DIR = "resources/tree"
os.makedirs(TREE_DIR, exist_ok=True)


def safe_filename(name: str) -> str:
    invalid = ["/", "\\", ":", "*", "?", '"', "<", ">", "|"]
    for ch in invalid:
        name = name.replace(ch, "-")
    return name.replace(" ", "_").strip()


class MainWindow(QMainWindow):

    @property
    def registry_path(self):
        """Шлях до реєстру залежно від обраного каталогу."""
        if self.save_dir:
            return os.path.join(self.save_dir, "key_registry.json")
        return os.path.join("resources", "configs", "key_registry.json")

    def __init__(self):
        super().__init__()
        self.light_mode = False
        self.setWindowTitle("Аутентифікатор корпусу")
        self.resize(1200, 720)

        self.units = {}
        self.registry = load_registry()
        self.file_to_decrypt = None
        self.save_dir = load_saved_path() or None

        # === UI ===
        central = QWidget()
        self.setCentralWidget(central)
        root_layout = QVBoxLayout(central)

        toolbar = QHBoxLayout()
        root_layout.addLayout(toolbar)

        self.theme_toggle = ThemeToggle(start_light=self.light_mode)
        toolbar.addWidget(self.theme_toggle)

        self.btn_gen_one = QPushButton("Згенерувати конфіг")
        self.btn_gen_all = QPushButton("Згенерувати для всіх")
        self.btn_reload = QPushButton("Оновити/Перевірити реєстр")
        self.btn_check_expired = QPushButton("Перевірити термін дії")

        for b in [
            self.btn_gen_one, self.btn_gen_all,
            self.btn_reload, self.btn_check_expired
        ]:
            toolbar.addWidget(b)

        toolbar.addStretch()

        middle = QHBoxLayout()
        root_layout.addLayout(middle, stretch=1)

        # ====== Ліва колонка ======
        left_col = QVBoxLayout()
        middle.addLayout(left_col, stretch=1)

        self.units_box = UnitsGroupBox()
        left_col.addWidget(self.units_box, stretch=3)
        tree = self.units_box.tree
        tree.setContextMenuPolicy(Qt.CustomContextMenu)
        tree.customContextMenuRequested.connect(self.open_context_menu)
        tree.itemSelectionChanged.connect(self.on_unit_selected)

        reg_group = QGroupBox("Реєстр конфігів (key_registry.json)")
        left_col.addWidget(reg_group, stretch=2)
        reg_layout = QV()
        reg_group.setLayout(reg_layout)
        self.registry_view = QPlainTextEdit()
        self.registry_view.setReadOnly(True)
        reg_layout.addWidget(self.registry_view)

        # ====== Права колонка ======
        right_col = QVBoxLayout()
        middle.addLayout(right_col, stretch=1)

        dec_group = QGroupBox("Декриптор — розшифрувати конфіг")
        right_col.addWidget(dec_group)
        dec_layout = QV()
        dec_group.setLayout(dec_layout)

        dec_layout.addWidget(QLabel("AES ключ (Base64):"))
        self.aes_input = QLineEdit()
        dec_layout.addWidget(self.aes_input)

        dec_layout.addWidget(QLabel("Або вибрати підрозділ:"))
        self.combo_units = QComboBox()
        dec_layout.addWidget(self.combo_units)

        dec_btns = QHBoxLayout()
        self.btn_dec = QPushButton("Розшифрувати")
        self.btn_clear = QPushButton("Очистити")
        dec_btns.addWidget(self.btn_dec)
        dec_btns.addWidget(self.btn_clear)
        dec_layout.addLayout(dec_btns)

        self.dec_output = QPlainTextEdit()
        self.dec_output.setReadOnly(True)
        dec_layout.addWidget(self.dec_output, stretch=1)

        self.status = QStatusBar()
        self.setStatusBar(self.status)

        # ====== Ініціалізація ======
        root_unit = load_tree_from_file()
        self._index_units(root_unit)
        self.refresh_tree()
        self.refresh_registry()
        self.refresh_combo()
        apply_theme(self.light_mode, self.theme_toggle)

        # ====== Події ======
        self.theme_toggle.toggled.connect(self.on_theme_toggled)
        self.units_box.addClicked.connect(self.on_add_clicked)
        self.units_box.removeClicked.connect(self.on_remove_clicked)
        self.btn_gen_one.clicked.connect(self.gen_one)
        self.btn_gen_all.clicked.connect(self.gen_all)
        self.btn_reload.clicked.connect(self.reload_registry)
        self.btn_dec.clicked.connect(self.decrypt)
        self.btn_clear.clicked.connect(self.clear_dec)
        self.combo_units.currentIndexChanged.connect(self.select_registry_unit)
        self.btn_check_expired.clicked.connect(self.check_expired_configs)

    def on_unit_selected(self):
        """Блокує кнопку 'Згенерувати конфіг', якщо вибрано Корпус."""
        unit = self.get_selected_unit()
        if unit and unit.unit_id == "CORPS-001":
            self.btn_gen_one.setEnabled(False)
        else:
            self.btn_gen_one.setEnabled(True)

    def _generate_cfg(self, unit, days_valid=30, overwrite=True):
        return generate_config(unit, self.save_dir, self.registry_path, days_valid, overwrite)

    # ==========================================================
    #   ДЕКРИПТОР
    # ==========================================================
    def decrypt(self):
        if not self.file_to_decrypt:
            QMessageBox.warning(self, "Розшифрування", "Оберіть підрозділ.")
            return

        try:
            # 1) зчитуємо blob
            with open(self.file_to_decrypt, "rb") as f:
                blob = f.read()

            if len(blob) < 64:
                raise ValueError("Файл пошкоджено або має невалідний формат (занадто короткий).")

            # --- Спроба №1: НОВИЙ формат (ключ усередині файлу) ---
            try:
                nonce = blob[:16]
                tag = blob[16:32]
                aes_key = blob[-32:]  # ключ з кінця
                ciphertext = blob[32:-32]  # чистий шифртекст без ключа

                dec = AES.new(aes_key, AES.MODE_EAX, nonce=nonce)
                data = dec.decrypt_and_verify(ciphertext, tag)
                cfg = json.loads(data.decode("utf-8"))

                self.dec_output.setPlainText(json.dumps(cfg, indent=2, ensure_ascii=False))
                QMessageBox.information(self, "OK", "Розшифровано (вбудований ключ).")
                return
            except Exception:
                # Падаємо у режим сумісності
                pass

            # --- Спроба №2: СТАРИЙ формат (ключ вводимо/беремо з реєстру) ---
            aes_b64 = self.aes_input.text().strip()
            if not aes_b64:
                raise ValueError("Не вдалося розшифрувати вбудованим ключем. Вкажіть AES ключ (Base64).")

            aes = base64.b64decode(aes_b64)
            nonce = blob[:16]
            tag = blob[16:32]
            ciphertext = blob[32:]  # у старому форматі в хвості немає ключа

            dec = AES.new(aes, AES.MODE_EAX, nonce=nonce)
            data = dec.decrypt_and_verify(ciphertext, tag)
            cfg = json.loads(data.decode("utf-8"))

            self.dec_output.setPlainText(json.dumps(cfg, indent=2, ensure_ascii=False))
            QMessageBox.information(self, "OK", "Розшифровано (ключ із поля).")

        except Exception as e:
            QMessageBox.critical(self, "Помилка", f"{type(e).__name__}: {e}")

    # ==========================================================
    #   РЕШТА ФУНКЦІЙ (без змін)
    # ==========================================================
    def ensure_save_dir_or_abort(self, caption: str) -> bool:
        if self.save_dir and os.path.isdir(self.save_dir):
            return True
        chosen = choose_and_save_path(self)
        if not chosen:
            QMessageBox.information(self, caption, "Дію скасовано — каталог не вибрано.")
            return False
        self.save_dir = chosen
        self.status.showMessage(f"Каталог збереження: {self.save_dir}")
        return True

    def _index_units(self, root_unit):
        def walk(u):
            self.units[u.unit_id] = u
            for c in u.children:
                walk(c)
        walk(root_unit)

    def _get_root_unit(self):
        return self.units.get("CORPS-001")

    def on_theme_toggled(self, is_light: bool):
        self.light_mode = is_light
        apply_theme(is_light, self.theme_toggle)
        self.status.showMessage("Тема змінена")

    def refresh_tree(self):
        t = self.units_box.tree
        t.clear()
        root = self._get_root_unit()
        if not root:
            return
        root_item = QTreeWidgetItem([f"{root.name} ({root.unit_id})"])
        t.addTopLevelItem(root_item)

        def add_children(u, parent_item):
            for c in u.children:
                node = QTreeWidgetItem([f"{c.name} ({c.unit_id})"])
                parent_item.addChild(node)
                add_children(c, node)

        add_children(root, root_item)
        t.expandAll()

    # ====== Отримання вибраного підрозділу ======
    def get_selected_unit(self):
        """Повертає об’єкт Unit для вибраного елемента у дереві."""
        sel = self.units_box.tree.selectedItems()
        if not sel:
            return None
        txt = sel[0].text(0)
        if "(" not in txt:
            return None
        uid = txt.split("(")[-1].strip(")")
        return self.units.get(uid)


    # ====== Додавання підрозділу ======
    def on_add_clicked(self):
        """Додає новий підрозділ + одразу генерує конфіг."""
        from PySide6.QtWidgets import QInputDialog, QMessageBox

        parent = self.get_selected_unit() or self._get_root_unit()

        # 🚫 Заборона створення дочірніх підрозділів всім, крім Корпусу
        if parent.unit_id != "CORPS-001":
            QMessageBox.warning(
                self,
                "Обмеження",
                f"Підрозділ «{parent.name}» ({parent.unit_id}) не може створювати дочірні підрозділи.\n"
                "Це дозволено тільки Корпусу."
            )
            return

        # Тип підрозділу
        options = ["Бригада", "Інше (підпорядкований підрозділ)"]
        choice, ok = QInputDialog.getItem(self, "Новий підрозділ", "Тип:", options, 0, False)
        if not ok:
            return

        name, ok = QInputDialog.getText(self, "Назва", f"Введіть назву {choice.lower()}:")
        if not ok or not name.strip():
            return

        # ✅ Перевірка унікальності назви
        for u in self.units.values():
            if u.name.lower() == name.strip().lower():
                QMessageBox.warning(
                    self,
                    "Помилка",
                    f"Підрозділ з назвою «{name.strip()}» вже існує.\n"
                    "Назва має бути унікальною."
                )
                return

        prefix = "BRIG-" if choice == "Бригада" else "UNIT-"
        from uuid import uuid4
        uid = f"{prefix}{uuid4().hex[:6]}"

        new_unit = Unit(name.strip(), uid, parent)

        # ✅ Генерація RSA ключів
        new_unit.generate_keys()

        parent.children.append(new_unit)
        self.units[uid] = new_unit

        # ✅ Автоматично генеруємо конфіг одразу при створенні
        if self.ensure_save_dir_or_abort("Генерація конфігу нового підрозділу"):
            msg = self._generate_cfg(new_unit, days_valid=30, overwrite=True)
            self.status.showMessage(msg, 3000)

        # ✅ Зберігаємо дерево
        save_tree_to_file(self._get_root_unit())

        # ✅ Оновлюємо UI (дерево + реєстр + combobox)
        self.refresh_tree()
        self.refresh_registry()
        self.refresh_combo()

        QMessageBox.information(self, "✅ Підрозділ створено",
                                f"Назва: {new_unit.name}\nID: {new_unit.unit_id}\nКонфіг згенеровано.")

    # ====== Видалення підрозділу ======
    def on_remove_clicked(self):
        """Видаляє вибраний підрозділ з дерева."""
        from PySide6.QtWidgets import QMessageBox

        sel = self.units_box.tree.selectedItems()
        if not sel:
            QMessageBox.warning(self, "Видалення", "Оберіть підрозділ.")
            return

        txt = sel[0].text(0)
        if "(" not in txt:
            return
        uid = txt.split("(")[-1].strip(")")
        u = self.units.get(uid)
        if not u or u.unit_id == "CORPS-001":
            QMessageBox.warning(self, "Видалення", "Неможливо видалити Корпус.")
            return

        if QMessageBox.question(self, "Підтвердження", f"Видалити {u.name}?") != QMessageBox.Yes:
            return

        # Видаляємо з батька
        if u.parent and u in u.parent.children:
            u.parent.children.remove(u)
        self.units.pop(uid, None)

        from core.organisation import save_tree_to_file
        save_tree_to_file(self._get_root_unit())

        self.refresh_tree()
        self.status.showMessage(f"❌ Видалено підрозділ: {u.name}")

    # ====== Вибір підрозділу у списку (для розшифрування) ======
    def select_registry_unit(self):
        """Автоматично підставляє AES-ключ та шлях до файлу при виборі підрозділу."""
        name = self.combo_units.currentData()
        if not name:
            self.file_to_decrypt = None
            self.aes_input.clear()
            return

        entry = self.registry.get(name)
        if not entry:
            QMessageBox.warning(self, "Помилка", "Запис у реєстрі не знайдено.")
            return

        self.file_to_decrypt = entry.get("config_file")
        self.aes_input.setText(entry.get("aes_key_base64", ""))
        self.status.showMessage(f"🔓 Обрано: {name}")

    # ====== Перевірка терміну дії конфігів ======
    def check_expired_configs(self):
        """Перевіряє термін дії конфігів у реєстрі."""
        reg = load_registry(self.registry_path)
        if not reg:
            QMessageBox.information(self, "Перевірка", "Реєстр порожній.")
            return

        from datetime import datetime
        now = datetime.utcnow()
        expired, valid = [], []

        for name, info in reg.items():
            exp = info.get("valid_until")
            if not exp:
                continue
            try:
                dt = datetime.fromisoformat(exp.replace("Z", ""))
                if dt < now:
                    expired.append(f"❌ {name} — сплив {dt.strftime('%Y-%m-%d')}")
                else:
                    valid.append(f"✅ {name} — дійсний до {dt.strftime('%Y-%m-%d')}")
            except Exception:
                continue

        text = "\n".join(expired or ["✅ Усі конфіги дійсні"])
        if valid:
            text += "\n\n" + "\n".join(valid)

        QMessageBox.information(self, "Стан конфігів", text)


    def reload_registry(self):
        """Перевіряє реєстр:
           ✅ створює конфіги для нових підрозділів
           ❌ видаляє записи, яких нема в дереві
        """
        if not self.ensure_save_dir_or_abort("Оновлення / перевірка реєстру"):
            return

        reg = load_registry(self.registry_path)
        removed = []  # список записів, які будуть видалені
        created = []  # повідомлення про створені конфіги

        # === 1. Видаляємо записи підрозділів, яких немає в дереві ===
        for unit_name, entry in list(reg.items()):
            unit_id = entry.get("unit_id")

            # Підрозділ відсутній у дереві?
            if unit_id not in self.units:
                removed.append(unit_name)
                reg.pop(unit_name)
                continue

            # Файл існує, але назва підрозділу змінилась (ми перейменували unit)?
            actual_unit = self.units[unit_id]
            if actual_unit.name != unit_name:
                # переносимо запис під новою назвою
                reg.pop(unit_name)
                reg[actual_unit.name] = entry

        # === 2. Генеруємо конфіги тим, хто їх не має ===
        for uid, unit in self.units.items():
            if unit.unit_id == "CORPS-001":
                continue  # корпус не чіпаємо

            entry = reg.get(unit.name)
            if not entry or not os.path.exists(entry.get("config_file", "")):
                created.append(self._generate_cfg(unit, overwrite=True))

        save_registry(reg, self.registry_path)

        # === 3. Оновлюємо UI ===
        self.refresh_registry()
        self.refresh_combo()

        msg = ""
        if removed:
            msg += "❌ Видалено з реєстру:\n" + "\n".join(f"• {x}" for x in removed) + "\n\n"
        if created:
            msg += "✅ Створено конфіги:\n" + "\n".join(created)
        if not msg:
            msg = "✅ Реєстр актуальний. Немає змін."

        QMessageBox.information(self, "Оновлено", msg)
        self.status.showMessage("♻️ Реєстр синхронізовано")

    # ====== Генерація конфігу для одного підрозділу ======
    def gen_one(self):
        """Генерує новий конфіг тільки для вибраного підрозділу."""
        if not self.ensure_save_dir_or_abort("Генерація конфігу"):
            return

        unit = self.get_selected_unit()
        if not unit:
            QMessageBox.warning(self, "Помилка", "Оберіть підрозділ.")
            return

        # 🚫 Забороняємо генерацію корпуса окремо
        if unit.unit_id == "CORPS-001":
            QMessageBox.warning(self, "Заборонено", "Корпус генерується тільки через «Згенерувати для всіх».")
            return

        days, ok = QInputDialog.getInt(self, "Термін дії", "На скільки днів дійсний конфіг?", 30, 1, 3650)
        if not ok:
            return

        # ✅ Використовуємо актуальний parent_public_key (вже згенерований корпусом)
        msg = self._generate_cfg(unit, days, overwrite=True)

        QMessageBox.information(self, "Готово", msg)
        self.refresh_registry()
        self.refresh_combo()
        self.status.showMessage("✅ Конфіг створено")

    # ====== Генерація конфігів для всіх підрозділів ======
    def gen_all(self):
        """Генерує конфіг корпусу і ВСІХ підпорядкованих."""
        if not self.ensure_save_dir_or_abort("Генерація всіх конфігів"):
            return

        days, ok = QInputDialog.getInt(self, "Термін дії", "На скільки днів дійсні всі конфіги?", 30, 1, 3650)
        if not ok:
            return

        msgs = []

        # ✅ 1. Генеруємо конфіг корпусу
        corps = self.units.get("CORPS-001")
        msgs.append(self._generate_cfg(corps, days, overwrite=True))

        # ✅ 2. Генеруємо усі дочірні
        for uid, unit in self.units.items():
            if unit.unit_id != "CORPS-001":
                msgs.append(self._generate_cfg(unit, days, overwrite=True))

        QMessageBox.information(self, "Генерація завершена", "\n".join(msgs))
        self.refresh_registry()
        self.refresh_combo()
        self.status.showMessage("✅ Генерація завершена")

    # ====== Контекстне меню для редагування вузлів ======
    def open_context_menu(self, pos):
        item = self.units_box.tree.itemAt(pos)
        if not item:
            return

        txt = item.text(0)
        if "(" not in txt:
            return

        uid = txt.split("(")[-1].strip(")")
        unit = self.units.get(uid)
        if not unit:
            return
        # ✅ Забороняємо контекст-меню на Корпусі
        if unit.unit_id == "CORPS-001":
            return

        from PySide6.QtWidgets import QMenu
        menu = QMenu(self)

        edit_action = menu.addAction("✏️ Редагувати назву")
        bind_guid = menu.addAction("🔗 Прив’язати GUID відеокарти")

        action = menu.exec(QCursor.pos())

        if action == edit_action:
            self.rename_unit(unit)

        elif action == bind_guid:

            import re
            pattern = r"^PCI\\VEN_[0-9A-F]{4}&DEV_[0-9A-F]{4}(&SUBSYS_[0-9A-F]{8})?(&REV_[0-9A-F]{2})?\\.+$"

            while True:
                guid, ok = QInputDialog.getText(
                    self,
                    "Прив’язати GUID відеокарти",
                    "Вставте GUID відеокарти (рядок від Windows, наприклад):\n"
                    "PCI\\VEN_10DE&DEV_2520&SUBSYS_1FDF1043&REV_A1\\4&5176E4&0&0009"
                )

                if not ok:
                    return  # користувач натиснув Cancel

                guid = guid.strip()

                if re.match(pattern, guid, re.IGNORECASE):
                    break  # ✅ валідний

                QMessageBox.warning(
                    self,
                    "Невірний формат GUID",
                    "❌ Некоректний формат GUID.\n"
                    "Приклад правильного GUID:\n\n"
                    "PCI\\VEN_10DE&DEV_2520&SUBSYS_1FDF1043&REV_A1\\4&5176E4&0&0009"
                )

            # === сюди потрапляємо тільки з валідним GUID ===
            unit.gpu_guid = guid

            save_tree_to_file(self._get_root_unit())

            if self.ensure_save_dir_or_abort("Оновлення конфігу"):
                msg = self._generate_cfg(unit, overwrite=True)
                self.status.showMessage(msg, 3000)

            self.refresh_registry()
            self.refresh_tree()

            QMessageBox.information(
                self,
                "GUID додано",
                f"✅ GUID збережено і конфіг оновлено для підрозділу:\n{unit.name}"
            )

    def rename_unit(self, unit: Unit):
        new_name, ok = QInputDialog.getText(self, "Перейменувати підрозділ", "Нова назва:", text=unit.name)
        if not ok or not new_name.strip():
            return

        new_name = new_name.strip()

        # ✅ Перевірка унікальності назви
        for u in self.units.values():
            # якщо є інший підрозділ з такою ж назвою
            if u is not unit and u.name.lower() == new_name.lower():
                QMessageBox.warning(
                    self,
                    "Помилка",
                    f"Підрозділ з назвою «{new_name}» вже існує.\n"
                    "Назва має бути унікальною."
                )
                return

        # ✅ змінюємо назву в моделі
        unit.name = new_name

        # ✅ змінюємо текст у UI
        selected_item = self.units_box.tree.currentItem()
        if selected_item:
            selected_item.setText(0, f"{unit.name} ({unit.unit_id})")

        # ✅ зберігаємо дерево
        save_tree_to_file(self._get_root_unit())

        # ✅ оновлюємо реєстр (перевіряє та оновлює ключі в registry.json)
        self.refresh_registry()
        self.refresh_combo()

        self.status.showMessage("✅ Підрозділ перейменовано", 3000)

    def refresh_registry(self):
        reg = load_registry(self.registry_path)
        self.registry = reg  # оновлюємо локальний кеш

        if not reg:
            self.registry_view.setPlainText("Реєстр порожній.")
            self.refresh_combo()
            return

        lines = []

        for name, i in reg.items():
            unit_id = i.get("unit_id")
            unit = self.units.get(unit_id)

            if not unit:
                continue

            aes_key = i.get("aes_key_base64", "—")
            exp = i.get("valid_until", "")

            # ✅ НЕ показуємо GUID для корпусу
            if unit.unit_id == "CORPS-001":
                guid_status = ""  # нічого
            else:
                guid_status = "✅ GUID" if unit.gpu_guid else "⚠️ без GUID"

            line = f"{unit.name} — AES: {aes_key}"
            if guid_status:
                line += f" — {guid_status}"
            if exp:
                line += f" — до {exp[:10]}"

            lines.append(line)

        self.registry_view.setPlainText("\n".join(lines))

        # оновлюємо список у ComboBox
        self.refresh_combo()

    def refresh_combo(self):
        self.combo_units.blockSignals(True)
        self.combo_units.clear()
        self.combo_units.addItem("— вибрати —", None)
        for n in self.registry.keys():
            self.combo_units.addItem(n, n)
        self.combo_units.blockSignals(False)

    def clear_dec(self):
        self.aes_input.clear()
        self.dec_output.clear()
        self.file_to_decrypt = None
        self.status.showMessage("Очищено")
