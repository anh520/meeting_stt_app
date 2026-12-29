from app.core.models import Meeting, Segment
from app.core.exporter import Exporter

meeting = Meeting(
    title="Họp nhóm dự án X",
    audio_path="tests/sample_audio/test.wav",
    duration=15
)

meeting.add_segment(
    Segment(
        0, 5,
        "Xin chào mọi người.",
        speaker="Người nói 1 (Nguyễn Ngọc Anh)"
    )
)

meeting.add_segment(
    Segment(
        5, 10,
        "Hôm nay chúng ta họp về dự án.",
        speaker="Người nói 1 (Nguyễn Ngọc Anh)"
    )
)

meeting.add_segment(
    Segment(
        10, 15,
        "Chúng ta bắt đầu buổi họp.",
        speaker="Người nói 2"
    )
)

path = Exporter.export_docx(
    meeting,
    "tests/output/bien_ban_cuoc_hop.docx"
)

print("Xuất DOCX thành công:", path)