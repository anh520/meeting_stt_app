"""Xuất PDF, sao lưu và khôi phục dữ liệu."""
import json
import re
from html import escape

from PySide6.QtGui import QPageSize, QPdfWriter, QTextDocument

from app.core.models import Meeting
from app.core.storage import Storage


def export_pdf(meeting, path):
    parts = [f"<h2>BIÊN BẢN CUỘC HỌP</h2><h3>{escape(meeting.title)}</h3>",
             f"<p>Thời gian: {escape(meeting.created_at[:16].replace('T', ' '))}</p>"]
    people = ", ".join(escape(f"{p.name} ({p.role})" if p.role else p.name)
                       for p in meeting.participants)
    if people:
        parts.append(f"<p>Thành phần: {people}</p>")
    if meeting.summary:
        parts.append(f"<h3>Tóm tắt</h3><p>{escape(meeting.summary)}</p>")
    if meeting.key_points:
        parts.append("<h3>Ý chính</h3><ul>" + "".join(
            f"<li>{escape(str(x))}</li>" for x in meeting.key_points) + "</ul>")
    if meeting.action_items:
        parts.append("<h3>Việc cần làm</h3><ul>" + "".join(
            "<li>" + escape(" - ".join(str(a.get(k)) for k in ("task", "assignee", "deadline")
                                       if a.get(k))) + "</li>"
            for a in meeting.action_items) + "</ul>")
    parts.append("<h3>Nội dung</h3>")
    if meeting.edited_transcript:
        parts.append("<p>" + escape(meeting.edited_transcript).replace("\n", "<br>") + "</p>")
    else:
        for s in meeting.segments:
            who = f"<b>{escape(s.speaker)}:</b> " if s.speaker else ""
            m, sec = divmod(int(s.start), 60)
            parts.append(f"<p>[{m:02d}:{sec:02d}] {who}{escape(s.text)}</p>")
    writer = QPdfWriter(str(path))
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    document = QTextDocument()
    document.setHtml("".join(parts))
    document.print_(writer)


def backup(path):
    data = [m.to_dict() for m in Storage.load_all()]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return len(data)


def restore(path):
    with open(path, encoding="utf-8") as f:
        meetings = [Meeting.from_dict(x) for x in json.load(f)]
    # Kiểm tra hết trước khi ghi; mã lạ có thể ghi ra ngoài thư mục dữ liệu
    if not all(re.fullmatch(r"[A-Za-z0-9_-]+", str(m.id)) for m in meetings):
        raise ValueError("Tệp sao lưu có mã cuộc họp không hợp lệ.")
    for m in meetings:
        Storage.save(m)
    return len(meetings)
