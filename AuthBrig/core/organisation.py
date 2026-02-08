# core/organisation.py
import json
import os
from Crypto.PublicKey import RSA

# ✅ Визначення шляху до дерева
TREE_DIR = os.path.join("resources", "tree")
os.makedirs(TREE_DIR, exist_ok=True)


def _to_str_if_bytes(value):
    """Конвертує bytes → str"""
    if isinstance(value, bytes):
        return value.decode("utf-8")
    return value


class Unit:
    def __init__(self, name, unit_id, parent=None):
        self.name = name
        self.unit_id = unit_id
        self.parent = parent
        self.children = []
        self.public_key = None
        self.private_key = None
        self.gpu_guid = None  # ✅ GUID відеокарти

    def to_dict(self):
        return {
            "name": self.name,
            "unit_id": self.unit_id,
            "public_key": _to_str_if_bytes(self.public_key),
            "private_key": _to_str_if_bytes(self.private_key),
            "gpu_guid": getattr(self, "gpu_guid", None),
            "children": [c.to_dict() for c in self.children],
        }

    @staticmethod
    def from_dict(data, parent=None):
        u = Unit(data["name"], data["unit_id"], parent)
        u.public_key = data.get("public_key")
        u.private_key = data.get("private_key")
        u.gpu_guid = data.get("gpu_guid")
        for ch in data.get("children", []):
            child = Unit.from_dict(ch, u)
            u.children.append(child)
        return u

    def generate_keys(self):
        """Генерація пари RSA-ключів"""
        key = RSA.generate(2048)
        self.private_key = key.export_key()
        self.public_key = key.publickey().export_key()

    def get_parent_public_key(self):
        if not self.parent:
            return None
        key = self.parent.public_key
        return key.decode() if isinstance(key, bytes) else key


def save_tree_to_file(root_unit: Unit, path: str = None):
    """Зберігає дерево підрозділів у JSON"""
    if path is None:
        path = os.path.join(TREE_DIR, "tree.json")

    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(root_unit.to_dict(), f, indent=2, ensure_ascii=False)


def load_tree_from_file(tree_path: str = None) -> Unit | None:
    """Завантажує дерево підрозділів із JSON"""
    if tree_path is None:
        tree_path = os.path.join(TREE_DIR, "tree.json")

    if not os.path.exists(tree_path):
        print("⚠️ tree.json не існує, повертаємо None")
        return None

    try:
        with open(tree_path, "r", encoding="utf-8") as f:
            content = f.read().strip()

            # ✅ Перевірка на порожній файл
            if not content:
                print("⚠️ tree.json порожній, повертаємо None")
                return None

            data = json.loads(content)

        if not data:
            print("⚠️ tree.json не містить даних")
            return None

        return Unit.from_dict(data)

    except json.JSONDecodeError as e:
        print(f"❌ Помилка парсингу tree.json: {e}")
        return None
    except Exception as e:
        print(f"❌ Помилка завантаження дерева: {e}")
        return None