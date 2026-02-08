import os
import json
from Crypto.PublicKey import RSA

# 📂 Каталог для структури підрозділів
TREE_DIR = "resources/tree"
ORG_FILE = os.path.join(TREE_DIR, "organisation.json")
os.makedirs(TREE_DIR, exist_ok=True)


# ==========================================================
#   🔹 Клас Unit — базова одиниця структури
# ==========================================================
class Unit:
    """
    Представляє підрозділ (корпус, бригаду, батальйон, інше).
    Зберігає назву, ID, ключі, зв’язок із батьком і дітьми.
    """

    def __init__(self, name, unit_id, parent=None):
        self.name = name
        self.unit_id = unit_id
        self.parent = parent
        self.children = []
        self.public_key = None
        self.private_key = None
        self.gpu_guid = None

    # ------------------------------------------------------
    #   Генерація ключів RSA (2048 біт)
    # ------------------------------------------------------
    def generate_keys(self, persist_dir="resources/keys"):
        """
        Генерує RSA-2048 ключі для підрозділу та зберігає у resources/keys/
        """
        key = RSA.generate(2048)
        priv = key.export_key()
        pub = key.publickey().export_key()
        self.private_key = priv
        self.public_key = pub

        os.makedirs(persist_dir, exist_ok=True)
        priv_path = os.path.join(persist_dir, f"{self.unit_id}_priv.pem")
        pub_path = os.path.join(persist_dir, f"{self.unit_id}.pub.pem")

        with open(priv_path, "wb") as f:
            f.write(priv)
        with open(pub_path, "wb") as f:
            f.write(pub)

        # захист приватного ключа
        try:
            os.chmod(priv_path, 0o600)
        except Exception:
            pass

    # ------------------------------------------------------
    #   Отримання публічного ключа батьківського підрозділу
    # ------------------------------------------------------
    def get_parent_public_key(self):
        return self.parent.public_key if self.parent else None

    # ------------------------------------------------------
    #   Серіалізація у словник (для JSON)
    # ------------------------------------------------------
    def to_dict(self):
        return {
            "name": self.name,
            "unit_id": self.unit_id,
            "gpu_guid": self.gpu_guid,  # ✅ додано
            "children": [child.to_dict() for child in self.children],
            "has_keys": bool(self.public_key and self.private_key)
        }


# ==========================================================
#   🔹 Функції збереження / завантаження дерева
# ==========================================================

def save_tree_to_file(root_unit):
    """Зберігає ієрархію підрозділів у organisation.json (включно з gpu_guid)."""

    def serialize(u: Unit):
        return {
            "name": u.name,
            "unit_id": u.unit_id,
            "gpu_guid": u.gpu_guid,     # ✅ ЗБЕРІГАЄМО GUID
            "children": [serialize(c) for c in u.children]
        }

    os.makedirs(TREE_DIR, exist_ok=True)
    with open(ORG_FILE, "w", encoding="utf-8") as f:
        json.dump(serialize(root_unit), f, indent=2, ensure_ascii=False)




def load_tree_from_file():
    """Завантажує ієрархію підрозділів (включно з gpu_guid)."""

    def create_default_root():
        root = Unit("Корпус", "CORPS-001")
        root.generate_keys()
        save_tree_to_file(root)
        return root

    if not os.path.exists(ORG_FILE) or os.stat(ORG_FILE).st_size == 0:
        return create_default_root()

    try:
        with open(ORG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return create_default_root()

    def build_tree(node, parent=None):
        u = Unit(node["name"], node["unit_id"], parent)
        u.gpu_guid = node.get("gpu_guid")            # ✅ ВІДНОВЛЮЄМО GUID

        for c in node.get("children", []):
            u.children.append(build_tree(c, u))
        return u

    return build_tree(data)


    def build_tree(node_data, parent=None):
        u = Unit(node_data["name"], node_data["unit_id"], parent)
        # ❗ Не генеруємо ключі тут; їх згенерує логіка під час створення конфігу, якщо треба
        u.gpu_guid = node_data.get("gpu_guid")
        for c in node_data.get("children", []):
            child = build_tree(c, u)
            u.children.append(child)
        return u

    return build_tree(data)



# ==========================================================
#   🔹 Утиліти для зручності (опціонально)
# ==========================================================

def print_structure(root_unit, level=0):
    """Виводить дерево у консоль для діагностики."""
    indent = "  " * level
    print(f"{indent}- {root_unit.name} ({root_unit.unit_id})")
    for c in root_unit.children:
        print_structure(c, level + 1)


def export_public_keys(root_unit, target_dir="resources/public_keys"):
    """
    Експортує публічні ключі всіх підрозділів у файли.
    Зручно для флешки або перевірки ключів на нижчих рівнях.
    """
    os.makedirs(target_dir, exist_ok=True)

    def export_recursive(u):
        path = os.path.join(target_dir, f"{u.unit_id}.pub.pem")
        with open(path, "wb") as f:
            f.write(u.public_key or b"")
        for c in u.children:
            export_recursive(c)

    export_recursive(root_unit)
    print(f"[INFO] Публічні ключі експортовано у {target_dir}")
