#/ui/units_groupbox.py

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFrame, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QTreeWidget
)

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
        header.addWidget(self.btn_add)

        self.btn_remove = QPushButton("−")
        self.btn_remove.setFixedSize(28, 24)
        header.addWidget(self.btn_remove)

        outer.addLayout(header)

        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        outer.addWidget(self.tree, stretch=1)

        # пробросимо кліки далі у MainWindow
        self.btn_add.clicked.connect(self.addClicked.emit)
        self.btn_remove.clicked.connect(self.removeClicked.emit)
