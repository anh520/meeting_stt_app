"""Một dòng việc cần làm: ô tích + chữ, gạch ngang khi đã làm."""
from html import escape

from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QVBoxLayout, QWidget

UNKNOWN = "Chưa xác định"


def todo_row(item, on_toggle, source=""):
    row = QWidget()
    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, 4, 0, 4)
    box = QCheckBox()
    done = bool(item.get("done"))
    box.setChecked(done)
    box.clicked.connect(on_toggle)
    layout.addWidget(box)
    column = QVBoxLayout()
    column.setSpacing(1)
    text = escape(str(item.get("task") or UNKNOWN))
    task = QLabel(f"<s>{text}</s>" if done else f"<span>{text}</span>")
    task.setWordWrap(True)
    column.addWidget(task)
    detail = QLabel("Người phụ trách: {}   ·   Thời hạn: {}".format(
        item.get("assignee") or UNKNOWN, item.get("deadline") or UNKNOWN))
    detail.setObjectName("pageSubtitle")
    detail.setWordWrap(True)
    column.addWidget(detail)
    if source:
        name = QLabel(source)
        name.setObjectName("pageSubtitle")
        column.addWidget(name)
    layout.addLayout(column, 1)
    return row
