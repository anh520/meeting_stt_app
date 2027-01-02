"""Thông tin người dùng, lưu trên máy này."""
from PySide6.QtCore import QSettings

FIELDS = (("name", "Họ và tên"), ("email", "Email"), ("unit", "Đơn vị / lớp"))


def _store():
    return QSettings("GhiHopAI", "meeting-stt-app")


def get(key):
    return _store().value(f"account/{key}", "")


def put(key, value):
    _store().setValue(f"account/{key}", value)
