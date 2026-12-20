"""Tema visual oscuro estilo estudio para Real Audio Restore."""

STUDIO_DARK_QSS = """
QMainWindow, QWidget {
    background-color: #111318;
    color: #E6E9F0;
    font-family: "Segoe UI", "SF Pro Text", "Inter", sans-serif;
    font-size: 13px;
}

QFrame#card {
    background-color: #1A1E27;
    border: 1px solid #2A3040;
    border-radius: 10px;
}

QFrame#dropZone {
    background-color: #161A22;
    border: 2px dashed #3A4660;
    border-radius: 12px;
}

QFrame#dropZone[dragActive="true"] {
    background-color: #1B2436;
    border: 2px dashed #5B9BFF;
}

QLabel#title {
    font-size: 20px;
    font-weight: 700;
    color: #F4F6FB;
}

QLabel#subtitle {
    color: #96A1B8;
    font-size: 12px;
}

QLabel#badge {
    background-color: #1E2D45;
    color: #8FC0FF;
    border: 1px solid #2E4870;
    border-radius: 8px;
    padding: 5px 10px;
    font-size: 11px;
    font-weight: 600;
}

QPushButton {
    background-color: #252C3B;
    color: #E6E9F0;
    border: 1px solid #353F54;
    border-radius: 7px;
    padding: 7px 14px;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #2F384B;
}

QPushButton:disabled {
    background-color: #191D26;
    color: #5C6578;
    border-color: #252A36;
}

QPushButton#primary {
    background-color: #2F6FEB;
    border-color: #3E7BF0;
    color: #FFFFFF;
}

QPushButton#primary:hover {
    background-color: #3B7AF2;
}

QPushButton#abActive {
    background-color: #1E7A55;
    border-color: #2BA070;
    color: #FFFFFF;
}

QLineEdit, QPlainTextEdit, QComboBox {
    background-color: #13161D;
    border: 1px solid #2E3648;
    border-radius: 6px;
    padding: 6px 8px;
    color: #E6E9F0;
}

QProgressBar {
    background-color: #13161D;
    border: 1px solid #2A3040;
    border-radius: 6px;
    height: 14px;
    text-align: center;
    font-size: 11px;
}

QProgressBar::chunk {
    background-color: #2F6FEB;
    border-radius: 5px;
}

QSlider::groove:horizontal {
    height: 5px;
    background: #2C3344;
    border-radius: 3px;
}

QSlider::handle:horizontal {
    background: #5B9BFF;
    width: 14px;
    margin: -5px 0;
    border-radius: 7px;
}

QTabWidget::pane {
    border: 1px solid #2A3040;
    border-radius: 8px;
    background: #141820;
}

QTabBar::tab {
    background: #1A1E27;
    color: #96A1B8;
    padding: 8px 14px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    margin-right: 4px;
}

QTabBar::tab:selected {
    background: #263044;
    color: #FFFFFF;
}

QTableWidget {
    background-color: #141820;
    gridline-color: #262C3A;
    border: none;
}

QHeaderView::section {
    background-color: #1F2533;
    color: #B9C2D4;
    padding: 6px;
    border: none;
    font-weight: 600;
}
"""
