# main.py  (CORPS AUTHENTICATOR)
from PySide6.QtWidgets import QApplication
from ui.main_window import MainWindow
import sys

if __name__ == "__main__":
    app = QApplication(sys.argv)
    w = MainWindow()  # <--- корпус не отримує cfg згори
    w.show()

    sys.exit(app.exec())
