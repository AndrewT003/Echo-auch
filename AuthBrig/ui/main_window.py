# ui/main_window.py
import os
import json
import base64
import uuid
from datetime import datetime, timedelta

from PySide6.QtGui import QCursor
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QGroupBox, QLabel, QLineEdit, QPlainTextEdit, QComboBox,
    QMessageBox, QStatusBar, QInputDialog, QTreeWidgetItem, QMenu,
    QFileDialog
)
from Crypto.Cipher import AES

from core.logic import generate_config
from core.registry import load_registry, save_registry
from core.organisation import Unit, load_tree_from_file, save_tree_to_file
from ui.units_groupbox import UnitsGroupBox
from ui.theme_toggle import ThemeToggle
from ui.theme import apply_theme
from core.paths import load_saved_path, choose_and_save_path

TREE_DIR = "resources/tree"
os.makedirs(TREE_DIR, exist_ok=True)
from core.hw import get_gpu_guids



class MainWindow(QMainWindow):
    """Головне вікно бригадного аутентифікатора"""

    @property
    def registry_path(self):
        if self.save_dir:
            return os.path.join(self.save_dir, "key_registry.json")
        return os.path.join("resources", "configs", "key_registry.json")

    def __init__(self, cfg: dict | None = None):
        super().__init__()
        self.light_mode = False
        self.cfg = cfg or {}
        self.setWindowTitle(f"Аутентифікатор бригади — {self.cfg.get('unit_name', 'Бригада')}")
        self.current_registry_name = None
        self.resize(1200, 720)

        # ✅ СПОЧАТКУ ініціалізуємо змінні
        self.units: dict[str, Unit] = {}
        self.registry = {}
        self.file_to_decrypt: str | None = None
        self.save_dir = load_saved_path()
        print("DEBUG >> self.save_dir loaded:", self.save_dir)

        # --- ТЕПЕР завантажуємо дерево ---
        root_on_disk = load_tree_from_file()
        if root_on_disk is None:
            # якщо cfg не передали з main.py — питаємо файл і ключ тут
            if not self.cfg:
                cfg_file, _ = QFileDialog.getOpenFileName(
                    self, "Оберіть файл конфігу корпусу", "", "BIN файли (*.bin)"
                )
                if not cfg_file:
                    QMessageBox.critical(self, "Помилка авторизації", "Файл конфігу не вибрано.")
                    raise SystemExit()

                aes_b64, ok = QInputDialog.getText(
                    self, "Авторизація", "Введіть AES ключ (Base64):", echo=QLineEdit.Password
                )
                if not ok or not aes_b64.strip():
                    QMessageBox.critical(self, "Помилка авторизації", "Ключ не введено.")
                    raise SystemExit()

                try:
                    aes_key = base64.b64decode(aes_b64.strip())
                    with open(cfg_file, "rb") as f:
                        blob = f.read()

                    # Спроба 1: новий формат (ключ вшитий наприкінці)
                    try:
                        if len(blob) < 64:
                            raise ValueError("Файл пошкоджено або надто короткий.")
                        n, t = blob[:16], blob[16:32]
                        k = blob[-32:]
                        ct = blob[32:-32]
                        dec = AES.new(k, AES.MODE_EAX, nonce=n)
                        data = dec.decrypt_and_verify(ct, t)
                        self.cfg = json.loads(data.decode("utf-8"))
                    except Exception:
                        # Спроба 2: старий формат (ключ із поля)
                        n, t = blob[:16], blob[16:32]
                        ct = blob[32:]
                        dec = AES.new(aes_key, AES.MODE_EAX, nonce=n)
                        data = dec.decrypt_and_verify(ct, t)
                        self.cfg = json.loads(data.decode("utf-8"))

                except Exception as e:
                    QMessageBox.critical(self, "Помилка авторізації", f"Неможливо розшифрувати конфіг:\n{e}")
                    raise SystemExit()

            # створюємо корінь із конфігу
            root_unit = Unit(
                name=self.cfg.get("unit_name", "Невідома бригада"),
                unit_id=self.cfg.get("unit_id", "BRIG-UNKNOWN"),
                parent=None
            )
            root_unit.public_key = self.cfg.get("public_key_pem", "")
            root_unit.private_key = self.cfg.get("private_key_pem", "")

            # ✅ Індексуємо root_unit
            self.units[root_unit.unit_id] = root_unit

            save_tree_to_file(root_unit)
        else:
            # ✅ Якщо дерево завантажилось — індексуємо його
            self._index_units(root_on_disk)

        # --- Завантажуємо реєстр ---
        self.registry = load_registry(self.registry_path)

        # === UI ===
        central = QWidget()
        self.setCentralWidget(central)
        root_layout = QVBoxLayout(central)

        # Верхня панель
        toolbar = QHBoxLayout()
        root_layout.addLayout(toolbar)

        self.theme_toggle = ThemeToggle(start_light=self.light_mode)
        toolbar.addWidget(self.theme_toggle)

        self.btn_gen_one = QPushButton("Згенерувати конфіг")
        self.btn_gen_all = QPushButton("Згенерувати для всіх")
        self.btn_reload = QPushButton("Оновити/Перевірити реєстр")
        self.btn_check_expired = QPushButton("Перевірити термін дії")

        for b in [self.btn_gen_one, self.btn_gen_all, self.btn_reload, self.btn_check_expired]:
            toolbar.addWidget(b)
        toolbar.addStretch()

        # Центральна частина
        middle = QHBoxLayout()
        root_layout.addLayout(middle, stretch=1)

        # Ліва колонка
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
        reg_layout = QVBoxLayout()
        reg_group.setLayout(reg_layout)
        self.registry_view = QPlainTextEdit()
        self.registry_view.setReadOnly(True)
        reg_layout.addWidget(self.registry_view)

        # Права колонка
        right_col = QVBoxLayout()
        middle.addLayout(right_col, stretch=1)

        dec_group = QGroupBox("Декриптор — розшифрувати конфіг")
        right_col.addWidget(dec_group)
        dec_layout = QVBoxLayout()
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

        # ===== Ініціалізація UI з даними =====
        self.refresh_tree()
        self.sync_tree_and_registry()

        # === Перевіряємо, чи є конфіг бригади в registry ===
        if not self.registry or not any(info.get("unit_id", "").startswith("BRIG-") for info in self.registry.values()):
            try:
                from core.auth_loader import load_brigade_auth_config
                cfg = load_brigade_auth_config()
                self.cfg = cfg
                self.registry = load_registry(self.registry_path)
                print("✅ Конфіг бригади додано в реєстр.")
            except Exception as e:
                print("❌ Не вдалося додати конфіг бригади:", e)

        self.refresh_registry()
        self.refresh_combo()
        apply_theme(self.light_mode, self.theme_toggle)

        # ===== Події =====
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

    # ------------------------------ SERVICE ------------------------------
    def ensure_save_dir_or_abort(self, caption: str) -> bool:
        if self.save_dir and os.path.isdir(self.save_dir):
            print("DEBUG >> save_dir exists:", self.save_dir)
            return True

        print("DEBUG >> save_dir NOT SET, opening dialog")

        chosen = choose_and_save_path(self)
        if not chosen:
            QMessageBox.information(self, caption, "Дію скасовано — каталог не вибрано.")
            return False
        self.save_dir = chosen
        self.status.showMessage(f"Каталог збереження: {self.save_dir}")
        return True

    def _index_units(self, root_unit: Unit | None):
        def walk(u: Unit):
            self.units[u.unit_id] = u
            for c in u.children:
                walk(c)
        if root_unit:
            walk(root_unit)

    def _get_root_unit(self) -> Unit | None:
        for u in self.units.values():
            if u.parent is None and u.unit_id.startswith("BRIG-"):
                return u
        return None

    # ------------------------------ THEME ------------------------------
    def on_theme_toggled(self, is_light: bool):
        self.light_mode = is_light
        apply_theme(is_light, self.theme_toggle)
        self.status.showMessage("Тема змінена")

    # ------------------------------ TREE ------------------------------

    def sync_tree_and_registry(self):
        """
        Синхронізує детектор (UI), tree.json і key_registry.json:
        - видаляє з tree.json підрозділи, яких немає в UI
        - видаляє з реєстру конфіги підрозділів, яких немає в UI
        """
        print("🔄 SYNC: запускаю синхронізацію дерева та реєстру...")

        root = load_tree_from_file()
        if not root:
            return

        # ---- 1. Синхронізація дерева ----
        existing_ids = set(self.units.keys())

        def prune(node):
            """Рекурсивно видаляє дітей, яких немає в UI"""
            node.children = [c for c in node.children if c.unit_id in existing_ids]
            for child in node.children:
                prune(child)

        prune(root)
        save_tree_to_file(root)

        # ---- 2. Синхронізація реєстру ----
        reg = load_registry(self.registry_path)
        removed = []
        for name, entry in list(reg.items()):
            if entry.get("unit_id") not in existing_ids:
                removed.append(name)
                reg.pop(name)

        if removed:
            print("🗑 Видалено з реєстру:", removed)
            save_registry(reg, self.registry_path)

        # --- Оновити UI ---
        self.registry = reg
        self.refresh_tree()
        self.refresh_registry()
        self.refresh_combo()

        print("✅ SYNC завершено")

    def refresh_tree(self):
        t = self.units_box.tree
        t.clear()
        root = self._get_root_unit()
        if not root:
            return
        root_item = QTreeWidgetItem([f"{root.name} ({root.unit_id})"])
        t.addTopLevelItem(root_item)

        def add_children(u: Unit, parent_item: QTreeWidgetItem):
            for c in u.children:
                node = QTreeWidgetItem([f"{c.name} ({c.unit_id})"])
                parent_item.addChild(node)
                add_children(c, node)

        add_children(root, root_item)
        t.expandAll()

    def on_unit_selected(self):
        unit = self.get_selected_unit()
        if unit and unit.parent is None:  # це бригада (root)
            self.btn_gen_one.setEnabled(False)
        else:
            self.btn_gen_one.setEnabled(True)

    def get_selected_unit(self) -> Unit | None:
        sel = self.units_box.tree.selectedItems()
        if not sel:
            return None
        txt = sel[0].text(0)
        if "(" not in txt:
            return None
        uid = txt.split("(")[-1].strip(")")
        return self.units.get(uid)

    # ------------------------------ ADD / REMOVE ------------------------------

    def _validate_unit_name(self, name: str) -> bool:
        """Валідація назви підрозділу — мінімум правил для чистоти даних."""
        restricted = set('/\\:*?"<>|')

        if not name or not name.strip():
            QMessageBox.warning(self, "Помилка назви", "Назва не може бути порожньою.")
            return False

        name = name.strip()

        if len(name) < 3:
            QMessageBox.warning(self, "Помилка назви", "Назва повинна містити не менше 3 символів.")
            return False

        if any(ch in restricted for ch in name):
            QMessageBox.warning(self, "Помилка назви", 'Назва містить заборонені символи: / \\ : * ? " < > |')
            return False

        # перевірка на дубль назви (всередині поточного дерева)
        for u in self.units.values():
            if u.name.lower() == name.lower():
                QMessageBox.warning(self, "Помилка", f"Підрозділ з назвою «{name}» вже існує.")
                return False

        return True

    def on_add_clicked(self):
        parent = self.get_selected_unit() or self._get_root_unit()
        if not parent:
            QMessageBox.warning(self, "Помилка", "Не знайдено кореневий підрозділ (бригада).")
            return
        # заборона вкладеності підрозділів нижче батальйону
        if parent.unit_id.startswith("BN-"):
            QMessageBox.warning(self, "Обмеження", "Неможливо створити підрозділ всередині батальйону.")
            return

        name, ok = QInputDialog.getText(self, "Новий підрозділ", "Назва батальйону:")
        if not ok:
            return

        if not self._validate_unit_name(name):
            return

        uid = f"BN-{uuid.uuid4().hex[:6]}"
        new_unit = Unit(name.strip(), uid, parent)
        new_unit.generate_keys()
        parent.children.append(new_unit)
        self.units[uid] = new_unit

        save_tree_to_file(self._get_root_unit())
        self.refresh_tree()
        self.status.showMessage(f"✅ Додано батальйон: {name.strip()}")

    def on_remove_clicked(self):
        sel = self.units_box.tree.selectedItems()
        if not sel:
            QMessageBox.warning(self, "Видалення", "Оберіть підрозділ.")
            return
        txt = sel[0].text(0)
        if "(" not in txt:
            return
        uid = txt.split("(")[-1].strip(")")
        u = self.units.get(uid)
        if not u or u.parent is None:
            QMessageBox.warning(self, "Видалення", "Неможливо видалити бригаду.")
            return
        if QMessageBox.question(self, "Підтвердження", f"Видалити {u.name}?") != QMessageBox.Yes:
            return

        if u.parent and u in u.parent.children:
            u.parent.children.remove(u)
        self.units.pop(uid, None)

        save_tree_to_file(self._get_root_unit())
        self.refresh_tree()
        self.status.showMessage(f"❌ Видалено підрозділ: {u.name}")

    # ------------------------------ CONTEXT MENU ------------------------------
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

        # ✅ бригаду не даємо змінювати
        if unit.parent is None:
            return

        from PySide6.QtWidgets import QMenu
        menu = QMenu(self)

        edit_action = menu.addAction("✏️ Редагувати назву")
        bind_guid = menu.addAction("🔗 Прив’язати GUID відеокарти")

        action = menu.exec(QCursor.pos())

        if action == edit_action:
            self.rename_unit(unit)

        elif action == bind_guid:
            self.bind_guid_to_unit(unit)

    def rename_unit(self, unit: Unit):
        old = unit.name
        new, ok = QInputDialog.getText(self, "Редагування", "Нова назва:", text=old)
        if not ok:
            return

        if new.strip() == old:
            return  # нічого не змінилось

        if not self._validate_unit_name(new):
            return

        unit.name = new.strip()
        save_tree_to_file(self._get_root_unit())
        reg = load_registry(self.registry_path)
        if old in reg:
            reg[new] = reg.pop(old)
            save_registry(reg, self.registry_path)
        self.refresh_tree()
        self.refresh_registry()
        self.refresh_combo()
        self.status.showMessage(f"Змінено назву: {old} → {new}")

    # ------------------------------ CONFIG GENERATION ------------------------------
    def _generate_cfg(self, unit: Unit, days_valid=30, overwrite=True):
        return generate_config(unit, self.save_dir, self.registry_path, days_valid, overwrite)

    def gen_one(self):
        if not self.ensure_save_dir_or_abort("Генерація конфігу"):
            return

        unit = self.get_selected_unit()

        if not unit or unit.parent is None:
            QMessageBox.warning(self, "Помилка", "Оберіть батальйон (не бригаду).")
            return

        days, ok = QInputDialog.getInt(self, "Термін дії", "На скільки днів дійсний конфіг?", 30, 1, 3650)
        if not ok:
            return

        msg = self._generate_cfg(unit, days, overwrite=True)
        self.sync_tree_and_registry()
        QMessageBox.information(self, "Готово", msg)
        self.refresh_registry()
        self.refresh_combo()
        self.status.showMessage("✅ Конфіг створено")

    def gen_all(self):
        if not self.ensure_save_dir_or_abort("Генерація всіх конфігів"):
            return
        days, ok = QInputDialog.getInt(self, "Термін дії", "На скільки днів дійсні всі конфіги?", 30, 1, 3650)
        if not ok:
            return
        msgs = []
        for uid, unit in self.units.items():
            if unit.parent is None:
                continue
            msgs.append(self._generate_cfg(unit, days))
        text = "\n".join(msgs) if msgs else "✅ Усі конфіги вже існують."
        QMessageBox.information(self, "Генерація завершена", text)
        self.refresh_registry()
        self.refresh_combo()
        self.status.showMessage("✅ Генерація завершена")

    def update_config(self):
        if not self.ensure_save_dir_or_abort("Оновлення конфігу"):
            return
        u = self.get_selected_unit()
        if not u or u.parent is None:
            QMessageBox.warning(self, "Оновлення", "Оберіть батальйон.")
            return
        days, ok = QInputDialog.getInt(self, "Термін дії", "Новий термін дії (днів):", 30, 1, 3650)
        if not ok:
            return
        msg = self._generate_cfg(u, days, overwrite=True)
        QMessageBox.information(self, "Оновлено", msg)
        self.refresh_registry()
        self.refresh_combo()
        self.status.showMessage("♻️ Конфіг оновлено")

    # ------------------------------ REGISTRY ------------------------------
    def reload_registry(self):
        if not self.ensure_save_dir_or_abort("Оновлення / перевірка реєстру"):
            return

        reg = load_registry(self.registry_path)
        existing_ids = set(self.units.keys())
        removed = []
        added = []

        # 🗑️ Видаляємо записи, яких більше немає в дереві
        for name, entry in list(reg.items()):
            if entry.get("unit_id") not in existing_ids:
                removed.append(name)
                reg.pop(name)

        # ✅ Генеруємо відсутні конфіги
        for uid, unit in self.units.items():
            if unit.parent is None:
                continue  # пропускаємо бригаду
            if unit.name not in reg or not os.path.exists(reg[unit.name]["config_file"]):
                msg = self._generate_cfg(unit, overwrite=True)
                added.append(msg)

        save_registry(reg, self.registry_path)

        # 🔄 Оновлення UI
        self.registry = reg
        self.refresh_registry()
        self.refresh_combo()

        text = ""
        if removed:
            text += "🗑 Видалено з реєстру:\n" + "\n".join(removed) + "\n\n"
        if added:
            text += "➕ Створено конфіги:\n" + "\n".join(added)

        if not text:
            text = "✅ Реєстр в актуальному стані."

        QMessageBox.information(self, "Оновлення реєстру", text)
        self.status.showMessage("🔄 Реєстр синхронізовано")

    def check_expired_configs(self):
        reg = load_registry(self.registry_path)
        if not reg:
            QMessageBox.information(self, "Перевірка", "Реєстр порожній.")
            return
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

    # ------------------------------ DECRYPT ------------------------------
    def decrypt(self):
        print("DEBUG >>> decrypt() called")
        if not self.file_to_decrypt:
            QMessageBox.warning(self, "Розшифрування", "Оберіть підрозділ.")
            return

        try:
            with open(self.file_to_decrypt, "rb") as f:
                print("DEBUG >>> file loaded:", self.file_to_decrypt)
                blob = f.read()

            if len(blob) < 64:
                raise ValueError("Файл пошкоджено або має невалідний формат.")

            # ==== Спроба розшифрувати новим форматом (AES ключ в кінці файла) ====
            try:
                nonce = blob[:16]
                tag = blob[16:32]
                aes_key = blob[-32:]
                ciphertext = blob[32:-32]

                dec = AES.new(aes_key, AES.MODE_EAX, nonce=nonce)
                data = dec.decrypt_and_verify(ciphertext, tag)
                cfg = json.loads(data.decode("utf-8"))

            except Exception:
                # ==== Спроба старого формату (AES ключ вводиться вручну) ====
                aes_b64 = self.aes_input.text().strip()
                if not aes_b64:
                    raise ValueError("Не вдалося розшифрувати вбудованим ключем. Вкажіть AES ключ (Base64).")

                aes_key = base64.b64decode(aes_b64)
                nonce = blob[:16]
                tag = blob[16:32]
                ciphertext = blob[32:]

                dec = AES.new(aes_key, AES.MODE_EAX, nonce=nonce)
                data = dec.decrypt_and_verify(ciphertext, tag)
                cfg = json.loads(data.decode("utf-8"))

            # =====================================================================
            #            АНТИПІДРОБКА — перевірка RSA-підпису (signature)
            # =====================================================================
            from Crypto.PublicKey import RSA
            from Crypto.Signature import pkcs1_15
            from Crypto.Hash import SHA256

            sig_b64 = cfg.get("signature")
            if not sig_b64:
                QMessageBox.critical(self, "❌ Конфіг пошкоджено", "Відсутнє поле signature.")
                return

            cfg_for_hash = cfg.copy()
            cfg_for_hash.pop("signature", None)

            payload = json.dumps(cfg_for_hash, sort_keys=True, separators=(",", ":")).encode("utf-8")

            verify_key = None
            key_source = None  # 🟢 для логування звідки ключ

            # 1️⃣ спроба: підпис від батьківського підрозділу (parent_public_key_pem)
            if cfg.get("parent_public_key_pem"):
                verify_key = cfg.get("parent_public_key_pem")
                key_source = "parent_public_key_pem (старший начальник у cfg)"

            # 2️⃣ fallback: якщо немає, то підпис самого файлу
            elif cfg.get("public_key_pem"):
                verify_key = cfg.get("public_key_pem")
                key_source = "public_key_pem (цей конфіг підписав себе — root level)"

            # 3️⃣ якщо немає ключа у cfg → беремо з registry
            if not verify_key:
                entry = None
                if getattr(self, "current_registry_name", None):
                    entry = self.registry.get(self.current_registry_name)

                if entry:
                    verify_key = entry.get("parent_public_key_pem") or entry.get("public_key_pem")
                    key_source = f"registry → selected entry ({self.current_registry_name})"

            # 4️⃣ fallback: шукаємо в реєстрі за issued_by_unit_id
            if not verify_key:
                issuer = cfg.get("issued_by_unit_id")
                if issuer:
                    for name, rec in self.registry.items():
                        if rec.get("unit_id") == issuer:
                            verify_key = rec.get("public_key_pem") or rec.get("parent_public_key_pem")
                            key_source = f"registry → matched by unit_id = {issuer}"
                            break

            # 5️⃣ якщо ключа все ще немає — немає чим перевіряти
            if not verify_key:
                print("DEBUG >>> verify_key NOT FOUND")
                QMessageBox.critical(
                    self,
                    "❌ Підпис не перевірено",
                    "Не знайдено публічного ключа для валідації підпису."
                )
                return

            # 🟢 ЛОГУВАННЯ ЯКИЙ КЛЮЧ БУДЕ ВИКОРИСТАНО
            print("DEBUG >>> SIGNATURE VERIFY SOURCE:", key_source)
            print("DEBUG >>> verify_key (first 80 chars):", verify_key[:80])

            QMessageBox.information(
                self,
                "🔍 Підпис знайдено",
                f"Використовується ключ з джерела:\n\n✅ {key_source}"
            )

            # ✅ перевірка підпису
            try:
                pub_key = RSA.import_key(verify_key)
                digest = SHA256.new(payload)
                pkcs1_15.new(pub_key).verify(digest, base64.b64decode(sig_b64))
            except Exception as e:
                print("DEBUG >>> SIGNATURE VERIFY FAILED:", e)
                QMessageBox.critical(
                    self,
                    "❌ Конфіг підроблено",
                    f"Підпис не збігається.\nФайл змінено або підроблено.\n\n{e}"
                )
                return

            # === Якщо всі перевірки пройдені — виводимо конфіг ===
            self.dec_output.setPlainText(json.dumps(cfg, indent=2, ensure_ascii=False))
            QMessageBox.information(self, "✅ Успіх", "Конфіг валідний та оригінальний.")

        except Exception as e:
            QMessageBox.critical(self, "Помилка", f"{type(e).__name__}: {e}")

    def select_registry_unit(self):
        name = self.combo_units.currentData()
        if not name:
            self.file_to_decrypt = None
            self.aes_input.clear()
            self.current_registry_name = None
            return
        entry = self.registry.get(name)
        if not entry:
            QMessageBox.warning(self, "Помилка", "Запис у реєстрі не знайдено.")
            return
        self.file_to_decrypt = entry.get("config_file")
        self.aes_input.setText(entry.get("aes_key_base64", ""))
        self.current_registry_name = name  # ← зберігаємо
        self.status.showMessage(f"🔓 Обрано: {name}")

    def refresh_registry(self):
        """Оновлює текст реєстру в UI + ComboBox зі списком конфігів."""

        reg = load_registry(self.registry_path)
        self.registry = reg  # оновлюємо локальний кеш

        if not reg:
            self.registry_view.setPlainText("Реєстр порожній.")
            self.refresh_combo()
            return

        lines = []

        for name, info in reg.items():
            unit_id = info.get("unit_id")
            unit = self.units.get(unit_id)

            if not unit:
                # підрозділ відсутній у дереві → не показуємо в UI
                continue

            aes_key = info.get("aes_key_base64", "—")
            exp = info.get("valid_until", "")

            # ✅ Статус GUID (є чи немає)
            guid_status = "✅ GUID" if getattr(unit, "gpu_guid", None) else "⚠ без GUID"

            # Формуємо рядок для відображення
            line = f"{unit.name} — AES: {aes_key} — {guid_status}"
            if exp:
                line += f" — до {exp[:10]}"

            lines.append(line)

        # Виводимо текст у textarea
        self.registry_view.setPlainText("\n".join(lines))

        # Обновляємо комбобокс
        self.refresh_combo()

    def bind_guid_to_unit(self, unit):
        import re

        pattern = r"^PCI\\VEN_[0-9A-F]{4}&DEV_[0-9A-F]{4}(&SUBSYS_[0-9A-F]{8})?(&REV_[0-9A-F]{2})?\\.+$"

        while True:
            guid, ok = QInputDialog.getText(
                self,
                "Прив’язати GUID відеокарти",
                "Вставте GUID відеокарти (рядок від Windows):\n\n"
                "PCI\\VEN_10DE&DEV_2520&SUBSYS_1FDF1043&REV_A1\\4&5176E4&0&0009"
            )
            if not ok:
                return

            guid = guid.strip()
            if re.match(pattern, guid, re.IGNORECASE):
                break

            QMessageBox.warning(
                self,
                "Невірний формат GUID",
                "❌ Некоректний формат GUID.\nПриклад:\n\n"
                "PCI\\VEN_10DE&DEV_2520&SUBSYS_1FDF1043&REV_A1\\4&5176E4&0&0009"
            )

        unit.gpu_guid = guid
        save_tree_to_file(self._get_root_unit())

        # автоматичне оновлення конфігу батальйону
        if self.ensure_save_dir_or_abort("Оновлення конфігу"):
            msg = self._generate_cfg(unit, overwrite=True)
            self.status.showMessage(msg, 3000)

        self.refresh_registry()
        self.refresh_tree()

        QMessageBox.information(
            self,
            "GUID додано",
            f"✅ GUID прив’язано до підрозділу: {unit.name}"
        )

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
