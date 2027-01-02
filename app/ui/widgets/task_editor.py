"""Nhập việc cần làm theo từng dòng: công việc, người phụ trách, hạn hoàn thành."""
from PySide6.QtCore import QDate
from PySide6.QtWidgets import (QCalendarWidget, QHBoxLayout, QLineEdit, QMenu, QPushButton,
                               QVBoxLayout, QWidget, QWidgetAction)


class TaskEditor(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 6, 0)
        self.rows = QVBoxLayout()
        self.rows.setSpacing(12)
        layout.addLayout(self.rows)
        add = QPushButton("+ Thêm việc")
        add.clicked.connect(lambda: self.add_row({}))
        layout.addWidget(add)
        layout.addStretch()
        self.fields = []

    def load(self, items):
        for row, _ in self.fields:
            row.hide()
            row.deleteLater()
        self.fields = []
        for item in items or [{}]:
            self.add_row(item)

    def add_row(self, item):
        row = QWidget()
        column = QVBoxLayout(row)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(6)
        inputs = []
        for key, hint in (("task", "Công việc"), ("assignee", "Người phụ trách"),
                          ("deadline", "Hạn hoàn thành (dd/mm/yyyy)")):
            field = QLineEdit(str(item.get(key) or ""))
            field.setPlaceholderText(hint)
            inputs.append(field)
        column.addWidget(inputs[0])
        line = QHBoxLayout()
        line.addWidget(inputs[1], 1)
        line.addWidget(inputs[2], 1)
        pick = QPushButton("📅")
        menu = QMenu(pick)
        calendar = QCalendarWidget()
        calendar.setSelectedDate(QDate.currentDate())
        action = QWidgetAction(menu)
        action.setDefaultWidget(calendar)
        menu.addAction(action)
        calendar.clicked.connect(
            lambda day, f=inputs[2], m=menu: (f.setText(day.toString("dd/MM/yyyy")), m.close()))
        pick.setMenu(menu)
        line.addWidget(pick)
        remove = QPushButton("✕")
        line.addWidget(remove)
        column.addLayout(line)
        entry = (row, inputs)
        self.fields.append(entry)

        def drop():
            self.fields.remove(entry)
            row.hide()
            row.deleteLater()

        remove.clicked.connect(drop)
        self.rows.addWidget(row)

    def text(self):
        """Mỗi việc một dòng: công việc | người phụ trách | thời hạn."""
        lines = []
        for _, inputs in self.fields:
            values = [f.text().replace("|", "/").strip() for f in inputs]
            if values[0]:
                lines.append(" | ".join(values))
        return "\n".join(lines)
