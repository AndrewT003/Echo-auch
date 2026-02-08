#/ui/theme.py

from PySide6.QtWidgets import QApplication

def apply_theme(light: bool, theme_toggle_widget=None):
    if light:
        bg, panel, text = "#f0f0f0", "#ffffff", "#000000"
        btn_bg, btn_hover, border = "#e0e0e0", "#d5d5d5", "#ccc"
        highlight = "#ffde66"
    else:
        bg, panel, text = "#2b2b2b", "#323232", "#e6e6e6"
        btn_bg, btn_hover, border = "#444", "#555", "#4a4a4a"
        highlight = "#64b5f6"

    app = QApplication.instance()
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

    if theme_toggle_widget is not None:
        theme_toggle_widget.set_theme_state(light)
