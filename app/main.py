"""Điểm khởi chạy. Chạy từ thư mục gốc dự án:  python -m app.main"""

import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from app.ui.main_window import MainWindow


def main():

    # Khoi tao ung dung
    app = QApplication(sys.argv)

    # Tai giao dien QSS
    style_path = (
        Path(__file__).resolve().parent
        / "ui"
        / "styles.qss"
    )

    if style_path.exists():
        with open(
            style_path,
            "r",
            encoding="utf-8"
        ) as file:
            app.setStyleSheet(file.read())

    # Khoi tao cua so chinh
    window = MainWindow()
    window.showMaximized()

    # Chay vong lap su kien
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
