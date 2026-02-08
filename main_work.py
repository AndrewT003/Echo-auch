import os
import json
import base64
import uuid
from datetime import datetime

from Crypto.PublicKey import RSA
from Crypto.Cipher import AES
from Crypto.Random import get_random_bytes

from PySide6.QtCore import Qt, QRectF, QEasingCurve, Property, QPropertyAnimation, Signal
from PySide6.QtGui import QColor, QPalette, QPainter, QBrush, QPen, QFont
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QTreeWidget, QTreeWidgetItem, QGroupBox, QLabel, QLineEdit, QPlainTextEdit,
    QComboBox, QMessageBox, QStatusBar, QInputDialog, QFrame
)

SAVE_DIR = "configs"
TREE_DIR = "tree"
ORG_FILE = os.path.join(TREE_DIR, "organisation.json")
KEY_REGISTRY = os.path.join(SAVE_DIR, "key_registry.json")
os.makedirs(SAVE_DIR, exist_ok=True)
os.makedirs(TREE_DIR, exist_ok=True)


def safe_filename(name: str) -> str:
    invalid = ["/", "\\", ":", "*", "?", '"', "<", ">", "|"]
    s = name.strip()
    for ch in invalid:
        s = s.replace(ch, "-")
    s = s.replace(" ", "_")
    return s


def load_registry() -> dict:
    if os.path.exists(KEY_REGISTRY):
        try:
            with open(KEY_REGISTRY, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def save_registry(reg: dict):
    with open(KEY_REGISTRY, "w", encoding="utf-8") as f:
        json.dump(reg, f, indent=2, ensure_ascii=False)


# ======================== КЛАСИ ==============================

class Unit:
    def __init__(self, name, unit_id, parent=None):
        self.name = name
        self.unit_id = unit_id
        self.parent = parent
        self.children = []
        self.public_key = None
        self.private_key = None

    def generate_keys(self):
        key = RSA.generate(2048)
        self.private_key = key.export_key()
        self.public_key = key.publickey().export_key()

    def get_parent_public_key(self):
        return self.parent.public_key if self.parent else None


class ThemeToggle(QFrame):
    toggled = Signal(bool)

    def __init__(self, parent=None, start_light=False):
        super().__init__(parent)
        self.setFixedSize(72, 32)
        self._light_mode = start_light
        self._pos = 1.0 if start_light else 0.0
        self.anim = QPropertyAnimation(self, b"pos", self)
        self.anim.setDuration(180)
        self.anim.setEasingCurve(QEasingCurve.InOutQuad)
        self.setCursor(Qt.PointingHandCursor)

    def mousePressEvent(self, event):
        self._light_mode = not self._light_mode
        self.anim.stop()
        self.anim.setStartValue(self._pos)
        self.anim.setEndValue(1.0 if self._light_mode else 0.0)
        self.anim.start()
        self.toggled.emit(self._light_mode)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        r = h / 2
        if self._light_mode:
            track = QColor("#eee")
            knob = QColor("#FFD83B")
            text = "☀"
        else:
            track = QColor("#444")
            knob = QColor("#999")
            text = "☾"
        p.setBrush(QBrush(track))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(QRectF(0, 0, w, h), r, r)
        x = 2 + (w - h - 4) * self._pos
        p.setBrush(QBrush(knob))
        rect = QRectF(x, 2, h - 4, h - 4)
        p.drawEllipse(rect)
        p.setPen(QPen(Qt.black if self._light_mode else Qt.white))
        font = QFont()
        font.setPointSizeF(h * 0.45)
        p.setFont(font)
        p.drawText(rect, Qt.AlignCenter, text)
        p.end()

    def get_pos(self): return self._pos
    def set_pos(self, v: float): self._pos = v; self.update()
    pos = Property(float, get_pos, set_pos)
    def set_theme_state(self, light: bool): self._light_mode = light; self._pos = 1.0 if light else 0.0; self.update()


class UnitsGroupBox(QFrame):
    addClicked = Signal()
    removeClicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        header = QHBoxLayout()
        header.setContentsMargins(8, 6, 8, 6)
        header.setSpacing(6)
        self.title_label = QLabel("Підрозділи")
        header.addWidget(self.title_label)
        header.addStretch()
        self.btn_add = QPushButton("+")
        self.btn_add.setFixedSize(28, 24)
        self.btn_add.clicked.connect(self.addClicked.emit)
        header.addWidget(self.btn_add)
        self.btn_remove = QPushButton("−")
        self.btn_remove.setFixedSize(28, 24)
        self.btn_remove.clicked.connect(self.removeClicked.emit)
        header.addWidget(self.btn_remove)
        outer.addLayout(header)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        outer.addWidget(self.tree, stretch=1)


# ======================== ГОЛОВНЕ ВІКНО ==============================

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.light_mode = False
        self.setWindowTitle("Аутентифікатор підрозділів")
        self.resize(1200, 720)

        self.units = {}
        self.registry = load_registry()
        self.file_to_decrypt = None

        central = QWidget()
        self.setCentralWidget(central)
        root_layout = QVBoxLayout()
        central.setLayout(root_layout)

        toolbar = QHBoxLayout()
        root_layout.addLayout(toolbar)
        self.theme_toggle = ThemeToggle(start_light=self.light_mode)
        toolbar.addWidget(self.theme_toggle)

        self.btn_gen_one = QPushButton("Згенерувати конфіг")
        self.btn_gen_all = QPushButton("Згенерувати для всіх")
        self.btn_reload = QPushButton("Оновити/Перевірити реєстр")
        self.btn_update_cfg = QPushButton("Оновити конфіг")
        for b in [self.btn_gen_one, self.btn_gen_all, self.btn_reload, self.btn_update_cfg]:
            toolbar.addWidget(b)
        toolbar.addStretch()

        middle = QHBoxLayout()
        root_layout.addLayout(middle, stretch=1)

        left_col = QVBoxLayout()
        middle.addLayout(left_col, stretch=1)
        self.units_box = UnitsGroupBox()
        left_col.addWidget(self.units_box, stretch=3)

        reg_group = QGroupBox("Реєстр (key_registry.json)")
        left_col.addWidget(reg_group, stretch=2)
        reg_layout = QVBoxLayout()
        reg_group.setLayout(reg_layout)
        self.registry_view = QPlainTextEdit()
        self.registry_view.setReadOnly(True)
        reg_layout.addWidget(self.registry_view)

        right_col = QVBoxLayout()
        middle.addLayout(right_col, stretch=1)
        dec_group = QGroupBox("Декриптор — Розшифрувати конфіг")
        right_col.addWidget(dec_group)
        dec_layout = QVBoxLayout()
        dec_group.setLayout(dec_layout)
        dec_layout.addWidget(QLabel("AES ключ (Base64):"))
        self.aes_input = QLineEdit()
        dec_layout.addWidget(self.aes_input)
        dec_layout.addWidget(QLabel("Або вибрати підрозділ з реєстру:"))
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

        # === Load tree from file ===
        self.load_tree_from_file()
        self.refresh_tree()
        self.refresh_registry()
        self.refresh_combo()
        self.apply_theme(self.light_mode)

        # ==== Події ====
        self.theme_toggle.toggled.connect(self.on_theme_toggled)
        self.units_box.addClicked.connect(self.on_add_clicked)
        self.units_box.removeClicked.connect(self.on_remove_clicked)
        self.btn_gen_one.clicked.connect(self.gen_one)
        self.btn_gen_all.clicked.connect(self.gen_all)
        self.btn_reload.clicked.connect(self.reload_registry)
        self.btn_update_cfg.clicked.connect(self.update_config)
        self.btn_dec.clicked.connect(self.decrypt)
        self.btn_clear.clicked.connect(self.clear_dec)
        self.combo_units.currentIndexChanged.connect(self.select_registry_unit)

    # ================= TREE LOAD/SAVE =================
   
        # ================= TREE LOAD/SAVE =================
    def save_tree_to_file(self):
        def serialize(unit):
            return {
                "name": unit.name,
                "unit_id": unit.unit_id,
                "children": [serialize(c) for c in unit.children]
            }
        root = self.units.get("CORPS-001")
        if root:
            with open(ORG_FILE, "w", encoding="utf-8") as f:
                json.dump(serialize(root), f, indent=2, ensure_ascii=False)

    def load_tree_from_file(self):
        def create_default_root():
            root = Unit("Корпус", "CORPS-001")
            root.generate_keys()
            self.units[root.unit_id] = root
            self.save_tree_to_file()
            return root

        # Якщо файл не існує або порожній — створюємо новий
        if not os.path.exists(ORG_FILE) or os.stat(ORG_FILE).st_size == 0:
            create_default_root()
            return

        try:
            with open(ORG_FILE, "r", encoding="utf-8") as f:
                content = f.read().strip()
                if not content:
                    raise ValueError("organisation.json is empty")
                data = json.loads(content)
        except Exception as e:
            print(f"[WARN] Проблема з organisation.json: {e}. Відновлюємо файл...")
            create_default_root()
            return

        # Відновлення дерева підрозділів
        try:
            def build_tree(d, parent=None):
                u = Unit(d["name"], d["unit_id"], parent)
                u.generate_keys()
                self.units[u.unit_id] = u
                for c in d.get("children", []):
                    child = build_tree(c, u)
                    u.children.append(child)
                return u

            build_tree(data)
        except Exception as e:
            print(f"[WARN] Неможливо побудувати дерево: {e}. Відновлюємо файл...")
            create_default_root()


    # ================== ТЕМА ==================

    def apply_theme(self, light: bool):
        app = QApplication.instance()
        if light:
            bg, panel, text = "#f0f0f0", "#ffffff", "#000000"
            btn_bg, btn_hover, border = "#e0e0e0", "#d5d5d5", "#ccc"
            highlight = "#ffde66"
        else:
            bg, panel, text = "#2b2b2b", "#323232", "#e6e6e6"
            btn_bg, btn_hover, border = "#444", "#555", "#4a4a4a"
            highlight = "#64b5f6"
        app.setStyleSheet(f"""
            QWidget {{
                background-color: {bg};
                color: {text};
                font-family: 'Segoe UI';
                font-size: 13px;
            }}
            QPushButton {{
                background-color: {btn_bg};
                border: 1px solid {border};
                border-radius: 5px;
                padding: 5px 10px;
            }}
            QPushButton:hover {{ background-color: {btn_hover}; }}
            QPushButton:pressed {{ background-color: {highlight}; color: black; }}
            QGroupBox {{
                border: 1px solid {border};
                border-radius: 4px;
                margin-top: 8px;
                padding-top: 10px;
            }}
            QLineEdit, QPlainTextEdit, QComboBox {{
                background-color: {panel};
                color: {text};
                border: 1px solid {border};
                border-radius: 4px;
                padding: 4px;
            }}
            QTreeWidget {{
                background-color: {panel};
                border: 1px solid {border};
            }}
            QStatusBar {{
                background-color: {panel};
                border-top: 1px solid {border};
            }}
        """)
        self.theme_toggle.set_theme_state(light)

    def on_theme_toggled(self, is_light: bool):
        self.light_mode = is_light
        self.apply_theme(is_light)
        self.status.showMessage("Тема змінена")

    # ================== ІЄРАРХІЯ ==================

    def init_root_unit(self):
        if "CORPS-001" not in self.units:
            root = Unit("Корпус", "CORPS-001")
            root.generate_keys()
            self.units[root.unit_id] = root

    def refresh_tree(self):
        t = self.units_box.tree
        t.clear()
        root = self.units["CORPS-001"]
        root_item = QTreeWidgetItem([f"{root.name} ({root.unit_id})"])
        t.addTopLevelItem(root_item)

        def add_children(u, parent_item):
            for c in u.children:
                node = QTreeWidgetItem([f"{c.name} ({c.unit_id})"])
                parent_item.addChild(node)
                add_children(c, node)

        add_children(root, root_item)
        t.expandAll()

    def get_selected_unit(self):
        sel = self.units_box.tree.selectedItems()
        if not sel:
            return None
        txt = sel[0].text(0)
        if "(" not in txt:
            return None
        uid = txt.split("(")[-1].strip(")")
        return self.units.get(uid)

    # =============== ДОДАВАННЯ / ВИДАЛЕННЯ ===================

    def on_add_clicked(self):
        parent = self.get_selected_unit() or self.units["CORPS-001"]
        if parent.unit_id == "CORPS-001":
            box = QMessageBox(self)
            box.setWindowTitle("Тип підрозділу")
            box.setText("Оберіть тип нового підрозділу:")
            brig_btn = box.addButton("Бригада", QMessageBox.ActionRole)
            batt_btn = box.addButton("Батальйон", QMessageBox.ActionRole)
            box.addButton("Скасувати", QMessageBox.RejectRole)
            box.exec()
            if box.clickedButton() == brig_btn:
                prefix, title = "BRIG-", "Бригада"
            elif box.clickedButton() == batt_btn:
                prefix, title = "BATT-", "Батальйон"
            else:
                return
        else:
            prefix, title = "UNIT-", "Підрозділ"

        name, ok = QInputDialog.getText(self, title, "Назва:")
        if not ok or not name:
            return
        uid = f"{prefix}{uuid.uuid4().hex[:6]}"
        u = Unit(name, uid, parent)
        u.generate_keys()
        parent.children.append(u)
        self.units[uid] = u
        self.refresh_tree()
        self.save_tree_to_file()
        self.status.showMessage(f"Додано {title}: {name}")

    def on_remove_clicked(self):
        u = self.get_selected_unit()
        if not u or u.unit_id == "CORPS-001":
            QMessageBox.warning(self, "Видалення", "Оберіть підрозділ (крім корпусу).")
            return
        if QMessageBox.question(self, "Підтвердження", f"Видалити {u.name}?") != QMessageBox.Yes:
            return
        reg = load_registry()

        def rec_del(x):
            for c in list(x.children):
                rec_del(c)
            e = reg.pop(x.name, None)
            if e and os.path.exists(e["config_file"]):
                os.remove(e["config_file"])
            self.units.pop(x.unit_id, None)
            if x.parent and x in x.parent.children:
                x.parent.children.remove(x)

        rec_del(u)
        save_registry(reg)
        self.refresh_tree()
        self.refresh_registry()
        self.refresh_combo()
        self.save_tree_to_file()
        self.status.showMessage(f"Видалено {u.name}")

    # ================== ГЕНЕРАЦІЯ / РЕЄСТР ==================

    def _generate_cfg(self, unit, overwrite=True):
        if not unit.public_key:
            unit.generate_keys()
        parent_key = unit.get_parent_public_key()
        cfg = {
            "public_key": unit.public_key.decode(),
            "private_key": unit.private_key.decode(),
            "parent_public_key": parent_key.decode() if parent_key else None,
            "creator_unit_id": unit.parent.unit_id if unit.parent else None,
            "target_unit_id": unit.unit_id,
            "config_id": str(uuid.uuid4()),
            "timestamp": datetime.utcnow().isoformat()
        }
        data = json.dumps(cfg).encode()
        aes = get_random_bytes(32)
        c = AES.new(aes, AES.MODE_EAX)
        ct, tag = c.encrypt_and_digest(data)
        blob = c.nonce + tag + ct
        reg = load_registry()
        name = safe_filename(unit.name)
        e = reg.get(unit.name)
        fpath = e["config_file"] if e and overwrite else f"{SAVE_DIR}/{name}_{cfg['config_id']}.bin"
        with open(fpath, "wb") as f:
            f.write(blob)
        reg[unit.name] = {
            "unit_id": unit.unit_id,
            "config_file": fpath,
            "aes_key_base64": base64.b64encode(aes).decode(),
            "timestamp": cfg["timestamp"]
        }
        save_registry(reg)
        return f"✅ {unit.name}"

    def gen_one(self):
        u = self.get_selected_unit()
        if not u:
            QMessageBox.warning(self, "Помилка", "Оберіть підрозділ.")
            return
        msg = self._generate_cfg(u)
        QMessageBox.information(self, "Готово", msg)
        self.refresh_registry()
        self.refresh_combo()

    def gen_all(self):
        msgs = [self._generate_cfg(u) for u in self.units.values()]
        QMessageBox.information(self, "Генерація завершена", "\n".join(msgs))
        self.refresh_registry()
        self.refresh_combo()

    def reload_registry(self):
        reg = load_registry()
        msgs = []
        for u in self.units.values():
            e = reg.get(u.name)
            if not e or not os.path.exists(e["config_file"]):
                msgs.append(self._generate_cfg(u))
        if msgs:
            QMessageBox.information(self, "Оновлено", "\n".join(msgs))
        self.refresh_registry()
        self.refresh_combo()

    def update_config(self):
        u = self.get_selected_unit()
        if not u:
            QMessageBox.warning(self, "Оновлення", "Оберіть підрозділ.")
            return
        msg = self._generate_cfg(u)
        QMessageBox.information(self, "Оновлено", msg)
        self.refresh_registry()
        self.refresh_combo()

    def refresh_registry(self):
        self.registry = load_registry()
        if not self.registry:
            self.registry_view.setPlainText("Реєстр порожній.")
            return

        lines = []
        for name, info in self.registry.items():
            key = info.get("aes_key_base64", "—")
            lines.append(f"{name} — AES ключ: {key}")
        text = "\n".join(lines)
        self.registry_view.setPlainText(text)


    def refresh_combo(self):
        self.combo_units.blockSignals(True)
        self.combo_units.clear()
        self.combo_units.addItem("— вибрати —", None)
        for name in self.registry.keys():
            self.combo_units.addItem(name, name)
        self.combo_units.blockSignals(False)

    # ================== ДЕКРИПТОР ==================

    def select_registry_unit(self):
        keyname = self.combo_units.currentData()
        if not keyname:
            self.file_to_decrypt = None
            return
        e = self.registry.get(keyname)
        if not e:
            return
        self.file_to_decrypt = e["config_file"]
        self.aes_input.setText(e["aes_key_base64"])

    def decrypt(self):
        if not self.file_to_decrypt:
            QMessageBox.warning(self, "Розшифрування", "Оберіть підрозділ.")
            return
        try:
            aes = base64.b64decode(self.aes_input.text().strip())
            with open(self.file_to_decrypt, "rb") as f:
                d = f.read()
            n, t, ciph = d[:16], d[16:32], d[32:]
            c = AES.new(aes, AES.MODE_EAX, nonce=n)
            data = c.decrypt_and_verify(ciph, t)
            cfg = json.loads(data.decode())
            self.dec_output.setPlainText(json.dumps(cfg, indent=2, ensure_ascii=False))
            QMessageBox.information(self, "OK", "Розшифровано успішно.")
        except Exception as e:
            QMessageBox.critical(self, "Помилка", str(e))

    def clear_dec(self):
        self.aes_input.clear()
        self.dec_output.clear()
        self.file_to_decrypt = None
        self.status.showMessage("Очищено")


if __name__ == "__main__":
    app = QApplication([])
    w = MainWindow()
    w.show()
    app.exec()
