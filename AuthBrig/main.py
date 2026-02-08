# main.py
from PySide6.QtWidgets import QApplication, QMessageBox
from ui.main_window import MainWindow
from core.auth_loader import load_brigade_auth_config
import sys


def main():
    app = QApplication(sys.argv)

    cfg = None

    # 🔁 цикл авторизації
    while cfg is None:
        cfg = load_brigade_auth_config()  # якщо неправильний ключ → поверне None

        if cfg is None:
            retry = QMessageBox.question(
                None,
                "Авторизація",
                "Ключ не підходить або авторизацію скасовано.\n"
                "Спробувати ще раз?",
                QMessageBox.Yes | QMessageBox.No
            )

            if retry == QMessageBox.No:
                QMessageBox.information(None, "Вихід", "Авторизацію скасовано.")
                sys.exit(0)  # <-- програма закривається
            # якщо Yes → цикл повторюється

    # ✅ Коли cfg валідний — відкриваємо UI
    w = MainWindow(cfg)
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
