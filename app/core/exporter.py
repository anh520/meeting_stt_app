
"""
exporter.py

Xuất biên bản cuộc họp thành DOCX
và phụ đề thành SRT.

Không import PySide6.
"""

from pathlib import Path
import math

from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from app.core.models import Meeting, Segment
from app.core.transcript_utils import format_timestamp, transcript_entries


class Exporter:
    """Xử lý xuất dữ liệu cuộc họp thành file."""

    @staticmethod
    def format_time(seconds):
        """
        Chuyển giây thành định dạng SRT:
        HH:MM:SS,mmm
        """

        try:
            seconds = float(seconds)
        except (TypeError, ValueError):
            raise ValueError("Thời gian không hợp lệ.")

        if not math.isfinite(seconds) or seconds < 0:
            raise ValueError("Thời gian phải là số không âm và hữu hạn.")

        milliseconds = round(seconds * 1000)

        hours = milliseconds // 3600000
        milliseconds %= 3600000

        minutes = milliseconds // 60000
        milliseconds %= 60000

        secs = milliseconds // 1000
        milliseconds %= 1000

        return (
            f"{hours:02d}:"
            f"{minutes:02d}:"
            f"{secs:02d},"
            f"{milliseconds:03d}"
        )
    
    
    @staticmethod
    def format_display_time(seconds):
        """Định dạng thời gian hiển thị trong DOCX."""

        seconds = max(0, round(float(seconds)))

        hours = seconds // 3600
        minutes = (seconds % 3600) // 60
        secs = seconds % 60

        if hours > 0:
            return f"{hours:02d}:{minutes:02d}:{secs:02d}"

        return f"{minutes:02d}:{secs:02d}"

    @staticmethod
    def set_cell_shading(cell, fill):
        """Tô màu nền cho ô trong bảng."""

        shading = OxmlElement("w:shd")
        shading.set(qn("w:fill"), fill)

        cell._tc.get_or_add_tcPr().append(shading)

    @staticmethod
    def set_cell_margins(cell, top=100, start=120,
                         bottom=100, end=120):
        """Thiết lập khoảng cách bên trong ô."""

        tc = cell._tc
        tc_pr = tc.get_or_add_tcPr()

        margins = OxmlElement("w:tcMar")

        for margin, value in [
            ("top", top),
            ("start", start),
            ("bottom", bottom),
            ("end", end)
        ]:
            node = OxmlElement(f"w:{margin}")
            node.set(qn("w:w"), str(value))
            node.set(qn("w:type"), "dxa")
            margins.append(node)

        tc_pr.append(margins)

    @staticmethod
    def set_table_borders(table):
        """Thiết lập đường viền bảng."""

        tbl_pr = table._tbl.tblPr

        borders = OxmlElement("w:tblBorders")

        for edge in ["top", "left", "bottom",
                     "right", "insideH", "insideV"]:

            tag = OxmlElement(f"w:{edge}")
            tag.set(qn("w:val"), "single")
            tag.set(qn("w:sz"), "5")
            tag.set(qn("w:color"), "D9E2F3")

            borders.append(tag)

        tbl_pr.append(borders)

    @staticmethod
    def add_title_bottom_border(paragraph):
        """Tạo đường kẻ dưới tiêu đề."""

        p_pr = paragraph._p.get_or_add_pPr()

        p_bdr = OxmlElement("w:pBdr")

        bottom = OxmlElement("w:bottom")
        bottom.set(qn("w:val"), "single")
        bottom.set(qn("w:sz"), "18")
        bottom.set(qn("w:space"), "6")
        bottom.set(qn("w:color"), "24527A")

        p_bdr.append(bottom)
        p_pr.append(p_bdr)


    @staticmethod
    def add_participants_section(document, participants, navy, light_blue):
        """
        Thêm mục "THÀNH PHẦN THAM DỰ" (STT, họ tên, vai trò) vào biên bản.

        Cột "Vai trò" chỉ xuất hiện khi có ít nhất một người được ghi vai trò.
        """

        heading = document.add_paragraph()

        heading.paragraph_format.space_before = Pt(5)
        heading.paragraph_format.space_after = Pt(10)
        heading.paragraph_format.keep_with_next = True

        heading_run = heading.add_run("THÀNH PHẦN THAM DỰ")

        heading_run.bold = True
        heading_run.font.name = "Arial"
        heading_run.font.size = Pt(16)
        heading_run.font.color.rgb = RGBColor(36, 82, 122)

        has_role = any(person.role for person in participants)

        headers = ["STT", "Họ và tên"]
        widths = [Cm(1.6), Cm(15.4)]

        if has_role:
            headers.append("Vai trò")
            widths = [Cm(1.6), Cm(7.4), Cm(8.0)]

        table = document.add_table(
            rows=1,
            cols=len(headers)
        )

        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.autofit = False

        for index, text in enumerate(headers):

            cell = table.rows[0].cells[index]

            cell.width = widths[index]

            cell.vertical_alignment = (
                WD_CELL_VERTICAL_ALIGNMENT.CENTER
            )

            Exporter.set_cell_shading(cell, navy)

            Exporter.set_cell_margins(
                cell,
                top=110,
                bottom=110
            )

            paragraph = cell.paragraphs[0]

            paragraph.paragraph_format.space_after = Pt(0)

            run = paragraph.add_run(text)

            run.bold = True
            run.font.name = "Arial"
            run.font.size = Pt(11)
            run.font.color.rgb = RGBColor(255, 255, 255)

        # Lặp lại hàng tiêu đề khi sang trang
        tr_pr = table.rows[0]._tr.get_or_add_trPr()

        repeat = OxmlElement("w:tblHeader")
        repeat.set(qn("w:val"), "true")

        tr_pr.append(repeat)

        for number, person in enumerate(participants, start=1):

            cells = table.add_row().cells

            values = [str(number), person.name]

            if has_role:
                values.append(person.role)

            for index, value in enumerate(values):

                cell = cells[index]

                cell.width = widths[index]

                cell.vertical_alignment = (
                    WD_CELL_VERTICAL_ALIGNMENT.CENTER
                )

                Exporter.set_cell_margins(
                    cell,
                    top=90,
                    bottom=90
                )

                if number % 2 == 0:
                    Exporter.set_cell_shading(cell, light_blue)

                paragraph = cell.paragraphs[0]

                paragraph.paragraph_format.space_after = Pt(0)

                run = paragraph.add_run(value)

                run.font.name = "Arial"
                run.font.size = Pt(10.5)

                # Họ tên in đậm
                if index == 1:
                    run.bold = True

        Exporter.set_table_borders(table)

        # Đoạn đệm: tách bảng này với tiêu đề mục kế tiếp
        spacer = document.add_paragraph()
        spacer.paragraph_format.space_after = Pt(6)

    @staticmethod
    def _srt_segments(meeting):
        """Các đoạn để xuất SRT: ưu tiên bản toàn văn người dùng đã sửa."""
        if meeting.edited_transcript is None:
            return meeting.segments

        entries = transcript_entries(meeting)
        times = []
        for entry in entries:
            seconds = 0
            for part in (entry.timestamp or "0").split(":"):
                seconds = seconds * 60 + int(part)
            times.append(seconds)

        remaining = list(meeting.segments)
        result = []
        for i, entry in enumerate(entries):
            match = next(
                (s for s in remaining
                 if format_timestamp(s.start) == entry.timestamp),
                None
            )
            if match is not None:
                remaining.remove(match)
                start, end = match.start, match.end
            else:
                start = times[i]
                later = [t for t in times[i + 1:] if t > start]
                end = later[0] if later else max(meeting.duration, start + 3)
            result.append(Segment(start, end, entry.text, entry.speaker or None))
        return result

    @staticmethod
    def export_srt(meeting, output_path):
        """
        Xuất các Segment thành file SRT.
        """

        output_path = Path(output_path)

        output_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        with open(
            output_path,
            "w",
            encoding="utf-8-sig"
        ) as file:

            index = 1

            for segment in Exporter._srt_segments(meeting):

                text = segment.text.strip()

                # Bỏ qua đoạn hội thoại rỗng
                if not text:
                    continue

                start = Exporter.format_time(segment.start)
                end = Exporter.format_time(segment.end)

                # Thêm tên người nói nếu có
                if segment.speaker:
                    text = f"{segment.speaker}: {text}"

                file.write(f"{index}\n")
                file.write(f"{start} --> {end}\n")
                file.write(f"{text}\n\n")

                index += 1

        return output_path


    @staticmethod
    def export_docx(meeting, output_path):
        """
        Xuất biên bản cuộc họp thành DOCX
        theo phong cách GhiHọp AI.
        """

        output_path = Path(output_path)

        output_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        document = Document()

        # ==================================
        # 1. CẤU HÌNH TRANG
        # ==================================

        section = document.sections[0]

        section.page_width = Cm(21)
        section.page_height = Cm(29.7)

        section.top_margin = Cm(1.5)
        section.bottom_margin = Cm(1.5)
        section.left_margin = Cm(2)
        section.right_margin = Cm(2)

        # Màu chủ đạo
        navy = "24527A"
        light_blue = "EAF0F8"
        white = "FFFFFF"

        # ==================================
        # 2. CẤU HÌNH FONT
        # ==================================

        styles = document.styles

        normal = styles["Normal"]
        normal.font.name = "Arial"
        normal.font.size = Pt(11)
        normal.font.color.rgb = RGBColor(45, 45, 45)

        normal._element.rPr.rFonts.set(
            qn("w:eastAsia"), "Arial"
        )

        normal.paragraph_format.space_after = Pt(4)

        # ==================================
        # 3. TIÊU ĐỀ CUỘC HỌP
        # ==================================

        title = document.add_paragraph()

        title.paragraph_format.space_after = Pt(8)

        title_run = title.add_run(
            meeting.title.upper()
        )

        title_run.bold = True
        title_run.font.name = "Arial"
        title_run.font.size = Pt(25)
        title_run.font.color.rgb = RGBColor(36, 82, 122)

        title.paragraph_format.keep_with_next = True

        Exporter.add_title_bottom_border(title)

        # ==================================
        # 4. THÔNG TIN CUỘC HỌP
        # ==================================

        info_id = document.add_paragraph()

        info_id.paragraph_format.space_before = Pt(5)
        info_id.paragraph_format.space_after = Pt(2)

        run = info_id.add_run("Mã cuộc họp: ")
        run.bold = True

        info_id.add_run(str(meeting.id))

        # Định dạng ngày tạo
        try:
            from datetime import datetime

            created = datetime.fromisoformat(
                meeting.created_at
            )

            created_text = created.strftime(
                "%d/%m/%Y (%H:%M)"
            )

        except (ValueError, TypeError):
            created_text = str(meeting.created_at)

        # Thông tin ngày tạo
        info = document.add_paragraph()

        info.paragraph_format.space_after = Pt(12)

        run = info.add_run("Ngày tạo: ")
        run.bold = True

        info.add_run(created_text)

        info.add_run("   |   ")

        run = info.add_run("Thời lượng: ")
        run.bold = True

        minutes = int(meeting.duration // 60)
        seconds = int(meeting.duration % 60)

        info.add_run(
            f"{minutes} phút {seconds} giây"
        )

        info.add_run("   |   ")

        run = info.add_run("Nguồn âm thanh: ")
        run.bold = True

        info.add_run(
            meeting.audio_path or "Không có"
        )

        # ==================================
        # 4b. THÀNH PHẦN THAM DỰ
        # ==================================

        if meeting.participants:

            Exporter.add_participants_section(
                document,
                meeting.participants,
                navy,
                light_blue
            )

        # ==================================
        # 5. TIÊU ĐỀ NỘI DUNG PHIÊN ÂM
        # ==================================

        heading = document.add_paragraph()

        heading.paragraph_format.space_before = Pt(5)
        heading.paragraph_format.space_after = Pt(10)
        heading.paragraph_format.keep_with_next = True

        heading_run = heading.add_run(
            "NỘI DUNG PHIÊN ÂM"
        )

        heading_run.bold = True
        heading_run.font.name = "Arial"
        heading_run.font.size = Pt(16)
        heading_run.font.color.rgb = RGBColor(36, 82, 122)

        # ==================================
        # 6. TẠO BẢNG PHIÊN ÂM
        # ==================================

        table = document.add_table(
            rows=1,
            cols=3
        )

        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.autofit = False

        # Độ rộng các cột
        column_widths = [
            Cm(3.2),
            Cm(5.0),
            Cm(8.8)
        ]

        for row in table.rows:

            for index, width in enumerate(column_widths):

                row.cells[index].width = width

        # ==================================
        # 7. TIÊU ĐỀ BẢNG
        # ==================================

        headers = [
            "Thời gian",
            "Người nói",
            "Nội dung"
        ]

        header_cells = table.rows[0].cells

        for index, text in enumerate(headers):

            cell = header_cells[index]

            cell.width = column_widths[index]

            cell.vertical_alignment = (
                WD_CELL_VERTICAL_ALIGNMENT.CENTER
            )

            Exporter.set_cell_shading(
                cell,
                navy
            )

            Exporter.set_cell_margins(
                cell,
                top=130,
                bottom=130
            )

            paragraph = cell.paragraphs[0]

            paragraph.paragraph_format.space_after = Pt(0)

            run = paragraph.add_run(text)

            run.bold = True
            run.font.name = "Arial"
            run.font.size = Pt(11)
            run.font.color.rgb = RGBColor(255, 255, 255)

        # Lặp lại hàng tiêu đề khi sang trang
        tr_pr = table.rows[0]._tr.get_or_add_trPr()

        repeat = OxmlElement("w:tblHeader")
        repeat.set(qn("w:val"), "true")

        tr_pr.append(repeat)

        # ==================================
        # 8. THÊM DỮ LIỆU PHIÊN ÂM
        # ==================================

        if meeting.edited_transcript is not None:

            cells = table.add_row().cells
            merged = cells[0].merge(cells[2])

            # Nội dung đã chỉnh sửa được hiển thị trong một ô lớn
            merged.text = ""

            for line in meeting.edited_transcript.splitlines():
                paragraph = merged.add_paragraph(line)
        
                paragraph.paragraph_format.space_after = Pt(4)

            Exporter.set_cell_shading(merged, light_blue)

            Exporter.set_cell_margins(
                merged,
                top=150,
                bottom=150
            )

        elif not meeting.segments:

            cells = table.add_row().cells
            merged = cells[0].merge(cells[2])

            merged.text = "Chưa có nội dung phiên âm."

            Exporter.set_cell_shading(
                merged,
                light_blue
            )

        else:

            for index, segment in enumerate(meeting.segments):

                cells = table.add_row().cells

                # Mốc thời gian
                start = Exporter.format_display_time(segment.start)
                end = Exporter.format_display_time(segment.end)

                cells[0].text = f"{start} - {end}"
        
                # Người nói
                speaker = segment.speaker or "Chưa xác định"
        
                speaker_paragraph = cells[1].paragraphs[0]
                speaker_paragraph.clear()

                run = speaker_paragraph.add_run(speaker)
                run.bold = True
        
                # Nội dung
                cells[2].text = segment.text.strip()

                # Định dạng từng ô
                for cell_index, cell in enumerate(cells):

                    cell.width = column_widths[cell_index]

                    cell.vertical_alignment = (
                        WD_CELL_VERTICAL_ALIGNMENT.CENTER
                    )

                    Exporter.set_cell_margins(
                        cell,
                        top=110,
                        bottom=110
                    )

                    if index % 2 == 1:
                        Exporter.set_cell_shading(
                            cell,
                            light_blue
                        )

                    for paragraph in cell.paragraphs:

                        paragraph.paragraph_format.space_after = Pt(0)

                        for run in paragraph.runs:

                            run.font.name = "Arial"
                            run.font.size = Pt(10.5)

        # ==================================
        # 9. ĐƯỜNG VIỀN BẢNG
        # ==================================

        Exporter.set_table_borders(table)

        # ==================================
        # 10. LƯU FILE
        # ==================================

        document.save(output_path)

        return output_path

    
    #@staticmethod
    #def export_docx(meeting, output_path):
    #    """
    #    Xuất thông tin cuộc họp thành file Word.
    #    """
    #
    #   output_path = Path(output_path)
    #
    #    output_path.parent.mkdir(
    #        parents=True,
    #        exist_ok=True
    #    )
    #
    #   document = Document()
    #
    #   # 1. Cấu hình khổ giấy và lề trang
    #   section = document.sections[0]
    #
    #    section.top_margin = Cm(2)
    #    section.bottom_margin = Cm(2)
    #    section.left_margin = Cm(2.5)
    #    section.right_margin = Cm(2)
    #
    #    # 2. Tiêu đề
    #    title = document.add_heading(
    #        "BIÊN BẢN CUỘC HỌP",
    #        level=0
    #    )

    #    title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    #    subtitle = document.add_paragraph()
    #
    #   subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER

    #    run = subtitle.add_run(meeting.title)
    #    run.bold = True
    #    run.font.size = Pt(14)

        # 3. Thông tin cuộc họp
    #    document.add_heading(
    #        "1. Thông tin cuộc họp",
    #        level=1
    #    )

    #   document.add_paragraph(
    #        f"Mã cuộc họp: {meeting.id}"
    #    )

    #    document.add_paragraph(
    #        f"Ngày tạo: {meeting.created_at[:16].replace('T', ' ')}"
    #    )

    #    minutes = int(meeting.duration // 60)
    #    seconds = int(meeting.duration % 60)

    #    document.add_paragraph(
    #        f"Thời lượng: {minutes} phút {seconds} giây"
    #    )

    #    document.add_paragraph(
    #        f"Tệp âm thanh: {meeting.audio_path or 'Không có'}"
    #    )

        # 4. Nội dung phiên âm
    #    document.add_heading(
    #        "2. Nội dung phiên âm",
    #        level=1
    #    )

    #    if not meeting.segments:

    #        document.add_paragraph(
    #            "Chưa có nội dung phiên âm."
    #        )

    #    else:

    #        for index, segment in enumerate(
    #            meeting.segments, 1
    #        ):

    #            paragraph = document.add_paragraph()

    #            # Số thứ tự đoạn
    #            number = paragraph.add_run(
    #                f"{index}. "
    #            )
    #            number.bold = True

                # Mốc thời gian
    #            start = Exporter.format_time(segment.start)
    #            end = Exporter.format_time(segment.end)

    #            time_run = paragraph.add_run(
    #                f"[{start} - {end}] "
    #            )
    #            time_run.bold = True

                # Người nói
    #            if segment.speaker:

    #                speaker = paragraph.add_run(
    #                    f"{segment.speaker}: "
    #                )
    #                speaker.bold = True

                # Nội dung hội thoại
    #            paragraph.add_run(segment.text.strip())

        # 5. Định dạng font chữ
    #    normal_style = document.styles["Normal"]

    #    normal_style.font.name = "Arial"
    #    normal_style.font.size = Pt(11)

        # 6. Lưu file
    #    document.save(output_path)

    #    return output_path
