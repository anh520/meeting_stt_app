from app.core.models import Meeting, Segment
from app.core.exporter import Exporter


def make_meeting():
    m = Meeting(title="Họp nhóm dự án X", audio_path="tests/sample_audio/test.wav",
                duration=15.0)
    m.add_segment(Segment(0, 5.5, "Xin chào mọi người"))
    m.add_segment(Segment(5.5, 10.0, "Hôm nay chúng ta họp về dự án", speaker="Văn A"))
    return m


def test_format_time():
    assert Exporter.format_time(0) == "00:00:00,000"
    assert Exporter.format_time(3661.5) == "01:01:01,500"


def test_export_srt(tmp_path):
    path = Exporter.export_srt(make_meeting(), tmp_path / "m.srt")
    text = path.read_text(encoding="utf-8-sig")
    assert "00:00:00,000 --> 00:00:05,500" in text
    assert "Văn A: Hôm nay chúng ta họp về dự án" in text


def test_export_docx(tmp_path):
    from docx import Document
    path = Exporter.export_docx(make_meeting(), tmp_path / "m.docx")
    body = "\n".join(p.text for p in Document(str(path)).paragraphs)