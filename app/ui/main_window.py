
"""Cửa sổ chính: Sidebar + QStackedWidget."""

from datetime import datetime
from pathlib import Path
from PySide6.QtWidgets import QInputDialog

from PySide6.QtWidgets import (
    QMainWindow,
    QMessageBox,
    QWidget,
    QHBoxLayout,
    QVBoxLayout,
    QPushButton,
    QLabel,
    QFrame,
    QStackedWidget
)
from PySide6.QtCore import Qt, QSize

from PySide6.QtWidgets import QApplication, QMessageBox
from app.core import account
from app.ui import i18n, theme
from app.ui.icons import load_fonts, nav_icon, pixmap

from app.ui.views.home_view import HomeView
from app.ui.views.record_view_live import RecordView
from app.ui.views.result_view import ResultView
from app.ui.views.history_view import HistoryView
from app.ui.views.settings_view import SettingsView
#from app.ui.views.upload_view import UploadView
from app.ui.views.upload_view import UploadView
from app.ui.workers import TranscriptionWorker
from app.core.models import Meeting
from app.core.participants import clone_participants
from app.core.stats import meeting_records
from app.core.storage import Storage



class MainWindow(QMainWindow):

    def __init__(self):
        super().__init__()
        load_fonts()
        theme.apply()

        self.setWindowTitle("GhiHọp AI - Trợ lý cuộc họp")
        self.setMinimumSize(1000, 640)
        self.resize(1280, 800)

        self.worker = None          # giữ tham chiếu để QThread không bị thu gom
        self.pending_title = ""
        self.pending_audio = ""
        # Người tham gia đã nhập lúc bấm Phiên âm (gắn vào cuộc họp khi xong)
        self.pending_participants = []

        self.setup_ui()
        i18n.start(self)

    def setup_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        self.create_sidebar(main_layout)
        self.create_content(main_layout)

    def create_sidebar(self, main_layout):
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(228)

        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(14, 22, 14, 18)
        sidebar_layout.setSpacing(10)

        # Logo
        brand = QHBoxLayout()
        brand.setSpacing(10)
        mark = QLabel()
        mark.setObjectName("brandMark")
        mark.setFixedSize(34, 34)
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark.setPixmap(pixmap("mic", "#FFFFFF"))
        names = QVBoxLayout()
        names.setSpacing(0)
        for text, object_name in (("GhiHọp AI", "brandName"),
                                  ("Trợ lý cuộc họp", "brandSub")):
            label = QLabel(text)
            label.setObjectName(object_name)
            names.addWidget(label)
        brand.addWidget(mark)
        brand.addLayout(names, 1)
        sidebar_layout.addLayout(brand)
        sidebar_layout.addSpacing(14)

        # Các mục điều hướng chính
        self.nav_buttons = []

        navigation = [
            ("Trang chủ", 0, "home"),
            ("Ghi âm", 1, "mic"),
            ("Lịch sử", 2, "hist"),
            ("Tóm tắt", 3, "doc"),
            ("Cài đặt", 4, "set")
        ]

        for name, page_index, icon in navigation:
            button = QPushButton("  " + name)
            button.setIcon(nav_icon(icon))
            button.icon_name = icon
            button.setIconSize(QSize(18, 18))
            button.setObjectName("navButton")
            button.setCheckable(True)
            button.setCursor(
                Qt.CursorShape.PointingHandCursor
            )

            button.clicked.connect(
                lambda checked=False, i=page_index:
                self.change_page(i)
            )

            sidebar_layout.addWidget(button)
            self.nav_buttons.append(button)

        sidebar_layout.addStretch()

        # Chân thanh bên: thông tin app và nút đổi sáng/tối
        footer = QHBoxLayout()
        label = QLabel()
        self.user_label = label
        self.show_profile()
        label.setObjectName("sidebarFooter")
        self.theme_button = QPushButton("☾")
        self.theme_button.setObjectName("themeButton")
        self.theme_button.setFixedSize(32, 32)
        self.theme_button.setToolTip("Chuyển chế độ sáng/tối")
        self.theme_button.clicked.connect(
            lambda: self.set_theme(dark=not theme.dark()))
        footer.addWidget(label, 1)
        footer.addWidget(self.theme_button)
        sidebar_layout.addLayout(footer)
        sidebar.setFixedWidth(228)

        main_layout.addWidget(sidebar)

    def create_content(self, main_layout):
        self.stack = QStackedWidget()
        self.stack.setObjectName("mainContent")

        # Khởi tạo các màn hình
        self.home_view = HomeView()

        # Khởi tạo UploadView trước, sau đó đưa vào RecordView
        self.upload_view = UploadView()
        self.record_view = RecordView(self.upload_view)

        self.history_view = HistoryView()
        self.result_view = ResultView()
        self.settings_view = SettingsView()
        self.settings_view.bind(self.upload_view)
        self.settings_view.data_changed.connect(self.on_data_changed)
        self.settings_view.profile_changed.connect(self.show_profile)
        self.settings_view.theme_requested.connect(self.set_theme)

    # Thêm 5 trang vào QStackedWidget
        self.stack.addWidget(self.home_view)       # Index 0
        self.stack.addWidget(self.record_view)     # Index 1
        self.stack.addWidget(self.history_view)    # Index 2
        self.stack.addWidget(self.result_view)     # Index 3
        self.stack.addWidget(self.settings_view)   # Index 4

        content = QWidget()
        content.setObjectName("contentArea")
        column = QVBoxLayout(content)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        column.addWidget(self.stack, 1)
        main_layout.addWidget(content)

        # Nút thao tác nhanh trên Trang chủ
        self.home_view.open_record_requested.connect(
            lambda: self.change_page(1)
        )

        self.home_view.open_upload_requested.connect(
            self.open_upload_page
        )

        self.home_view.open_history_requested.connect(
        lambda: self.change_page(2)
        )

        # Kết nối cả hai nguồn âm thanh với chức năng phiên âm
        self.upload_view.transcribe_requested.connect(
            self.start_transcription
        )

        self.upload_view.cancel_requested.connect(self.cancel_transcription)
        self.record_view.cancel_requested.connect(self.cancel_transcription)
        self.record_view.transcribe_requested.connect(
            self.start_transcription
        )

        # Kết nối chức năng Lịch sử
        self.history_view.upload_button.clicked.connect(self.open_upload_page)
        self.history_view.record_button.clicked.connect(lambda: self.change_page(1))
        self.home_view.todo_toggled.connect(self.toggle_todo)
        self.result_view.delete_requested.connect(self.delete_history_meeting)
        self.history_view.open_meeting_requested.connect(
            self.open_history_meeting
        )

        self.history_view.rename_meeting_requested.connect(
            self.rename_history_meeting
        )

        self.history_view.delete_meeting_requested.connect(
            self.delete_history_meeting
        )

        # Bản chỉnh sửa ở trang Tóm tắt được đồng bộ sang trang Ghi âm
        self.result_view.meeting_saved.connect(
            self.on_meeting_saved
        )

        # Tải dữ liệu
        self.refresh_home_data()

        # Hiển thị Trang chủ
        self.change_page(0)


    def open_upload_page(self):
        """Mở trang Ghi âm và chọn tab Tải tệp lên."""

        self.change_page(1)
        self.record_view.open_upload_tab()


    def create_placeholder(self, title, description):
        """Tạo trang tạm thời cho các chức năng chưa xây dựng."""

        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(15)

        title_label = QLabel(title)
        title_label.setObjectName("pageTitle")

        description_label = QLabel(description)
        description_label.setObjectName("pageSubtitle")
        description_label.setWordWrap(True)

        layout.addWidget(title_label)
        layout.addWidget(description_label)
        layout.addStretch()

        return page


    def change_page(self, index):
        """Chuyển trang và cập nhật Sidebar."""

        if index < 0 or index >= self.stack.count():
            return

        self.stack.setCurrentIndex(index)

        # Ánh xạ 5 trang sang 5 nút Sidebar
        nav_mapping = {
            0: 0,  # Trang chủ
            1: 1,  # Ghi âm (bao gồm cả tải tệp)
            2: 2,  # Lịch sử
            3: 3,  # Tóm tắt / Kết quả
            4: 4   # Cài đặt
        }

        active_nav = nav_mapping.get(index, 0)

        for i, button in enumerate(self.nav_buttons):
            button.setChecked(i == active_nav)

    
    
    def refresh_home_data(self):
        """Đọc dữ liệu từ Storage và cập nhật Trang chủ."""

        try:
            meetings = Storage.load_all()

        except Exception as error:
            QMessageBox.warning(
                self,
                "Lỗi đọc dữ liệu",
                f"Không thể tải lịch sử cuộc họp:\n{error}"
            )
            return

        # 1. Tính tổng thời lượng tất cả cuộc họp (giây)
        total_seconds = sum(
            max(0, int(meeting.duration or 0))
            for meeting in meetings
        )

        hours, remainder = divmod(total_seconds, 3600)
        minutes = remainder // 60

        total_duration = f"{hours}h{minutes:02d}"

        # 2. Đếm số cuộc họp đã có nội dung phiên âm
        transcribed_count = sum(
            1 for meeting in meetings
            if meeting.segments
        )

        # 3. Cập nhật các thẻ thống kê
        self.home_view.update_stats(
            meetings=len(meetings),
            duration=total_duration,
            transcribed=transcribed_count,
            todos=sum(not a.get("done") for m in meetings for a in m.action_items)
        )
        todos = [(m.id, i, a, m.title) for m in meetings
                 for i, a in enumerate(m.action_items)]
        self.home_view.set_todos(sorted(todos, key=lambda t: bool(t[2].get("done"))))

        # 3b. Biểu đồ thời lượng họp 7 ngày gần nhất
        self.home_view.set_weekly_chart(meeting_records(meetings))

        # 4. Chuẩn bị dữ liệu cho danh sách cuộc họp gần đây
        recent_meetings = []

        for meeting in meetings[:5]:

            # Chuyển ngày ISO sang định dạng ngày/tháng/năm
            try:
                meeting_date = datetime.fromisoformat(
                    meeting.created_at
                ).strftime("%d/%m/%Y")

            except (ValueError, TypeError):
                meeting_date = ""

            # Chuyển thời lượng sang phút:giây
            seconds = int(meeting.duration or 0)

            if seconds >= 3600:
                duration_text = (
                    f"{seconds // 3600}:"
                    f"{(seconds % 3600) // 60:02d}"
                )
            else:
                duration_text = (
                    f"{seconds // 60:02d}:"
                    f"{seconds % 60:02d}"
                )

            recent_meetings.append({
                "title": meeting.title,
                "date": meeting_date,
                "duration": duration_text,
                "status": (
                    "Đã phiên âm"
                    if meeting.segments
                    else "Chưa phiên âm"
                )
            })  

        # 5. Hiển thị danh sách trên Trang chủ
        self.home_view.set_recent_meetings(recent_meetings)

        # 6. Cập nhật màn hình Lịch sử
        self.history_view.set_meetings(meetings)

    def open_history_meeting(self, meeting_id):
        """Mở nội dung một cuộc họp từ Lịch sử."""

        meetings = Storage.load_all()

        meeting = next(
               (m for m in meetings if m.id == meeting_id),
            None
        )

        if meeting is None:
            QMessageBox.warning(
                self,
                "Không tìm thấy",
                "Cuộc họp này không còn tồn tại."
            )
            self.refresh_home_data()
            return

        self.result_view.set_meeting(meeting)
        self.change_page(3)


    
    def rename_history_meeting(self, meeting_id, old_title):
        """Đổi tên cuộc họp và lưu lại JSON."""

        new_title, accepted = QInputDialog.getText(
            self,
            "Đổi tên cuộc họp",
            "Nhập tên mới:",
            text=old_title
        )

        if not accepted:
            return

        new_title = new_title.strip()

        if not new_title:
            QMessageBox.warning(
                self,
                "Tên không hợp lệ",
                "Tên cuộc họp không được để trống."
            )
            return

        try:
            meetings = Storage.load_all()

            meeting = next(
                (m for m in meetings if str(m.id) == str(meeting_id)),
                None
            )

            if meeting is None:
                QMessageBox.warning(
                    self,
                    "Không tìm thấy",
                    "Cuộc họp này không còn tồn tại."
                )
                self.refresh_home_data()
                return

            # Cập nhật tên cuộc họp
            meeting.title = new_title

            # Lưu lại vào đúng file JSON theo ID
            Storage.save(meeting)

            # Tải lại dữ liệu để cập nhật giao diện
            self.refresh_home_data()

            QMessageBox.information(
                self,
                "Thành công",
                f"Đã đổi tên cuộc họp thành:\n{new_title}"
            )

        except Exception as error:
            QMessageBox.warning(
                self,
                "Lỗi đổi tên",
                f"Không thể đổi tên cuộc họp:\n{error}"
            )


    def set_theme(self, dark=None, accent=None):
        """Đổi chế độ sáng/tối hoặc màu chủ đạo, lưu lại."""
        if dark is not None:
            theme.store.setValue("dark", dark)
        if accent is not None:
            theme.store.setValue("accent", accent)
        theme.apply()
        for button in self.nav_buttons:
            button.setIcon(nav_icon(button.icon_name))
        self.theme_button.setText("☀" if theme.dark() else "☾")
        self.settings_view.sync_theme()
        self.result_view.refresh_theme()
        self.refresh_home_data()

    def show_profile(self):
        self.user_label.setText("{}\n{}".format(
            account.get("name") or "GhiHọp AI", account.get("email") or "Dữ liệu lưu trên máy"))

    def toggle_todo(self, meeting_id, index, done):
        """Đánh dấu hoàn thành một việc và lưu lại."""
        current = self.result_view.meeting
        for meeting in Storage.load_all():
            if meeting.id == meeting_id and index < len(meeting.action_items):
                meeting.action_items[index]["done"] = done
                Storage.save(meeting)
                if current is not None and current.id == meeting_id:
                    current.action_items = meeting.action_items
                    self.result_view.render_tasks()
        self.refresh_home_data()

    def on_data_changed(self):
        """Sau khi khôi phục hoặc xóa: bỏ cuộc họp đang mở để không ghi đè."""
        self.result_view.meeting = None
        self.result_view.setEnabled(False)
        self.refresh_home_data()

    def delete_history_meeting(self, meeting_id):
        """Xóa cuộc họp sau khi người dùng xác nhận."""

        answer = QMessageBox.question(
            self,
            "Xác nhận xóa",
            "Bạn có chắc chắn muốn xóa cuộc họp này không?",
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        try:
            Storage.delete(meeting_id)
            current = self.result_view.meeting
            if current is not None and current.id == meeting_id:
                self.result_view.meeting = None
                self.result_view.setEnabled(False)
                self.change_page(2)
            self.refresh_home_data()

            QMessageBox.information(
                self,
                "Đã xóa",
                "Cuộc họp đã được xóa khỏi lịch sử."
            )

        except Exception as error:
            QMessageBox.warning(
                self,
                "Lỗi xóa cuộc họp",
                f"Không thể xóa cuộc họp:\n{error}"
            )


    # ------------------------------------------------------------------
    # PHIÊN ÂM
    # ------------------------------------------------------------------
    
    
    def start_transcription(self, audio_path, title, language,
                            model_size, speaker_count):
        """Khởi chạy phiên âm cho tệp tải lên hoặc bản ghi micro."""

        from pathlib import Path

        # Kiểm tra worker cũ
        if self.worker is not None and self.worker.isRunning():
            QMessageBox.information(
                self,
                "Đang phiên âm",
                "Vui lòng đợi tác vụ phiên âm hiện tại kết thúc."
            )
            return

        # Kiểm tra tệp âm thanh
        audio_file = Path(audio_path)

        if not audio_file.is_file():
            QMessageBox.warning(
                self,
                "Không tìm thấy tệp",
                f"Không tìm thấy tệp âm thanh:\n{audio_path}"
            )
            return

        if audio_file.stat().st_size == 0:
            QMessageBox.warning(
                self,
                "Tệp âm thanh rỗng",
                "Tệp âm thanh không có dữ liệu."
            )
            return

        self.pending_title = title
        self.pending_audio = str(audio_file.resolve())
        is_recording = self._is_current_recording(str(audio_file))
        self.pending_source = self.record_view if is_recording else self.upload_view
        self.pending_tag = (
            "" if is_recording else self.upload_view.tag_combo.currentText().strip()
        )
        # Tệp tải lên không dùng danh sách người tham gia của trang ghi âm.
        self.pending_participants = (
            self.record_view.current_participants() if is_recording else []
        )
        
        print("\n========== CẤU HÌNH PHIÊN ÂM ==========")
        print(f"Tên cuộc họp: {title}")
        print(f"Tệp âm thanh: {self.pending_audio}")
        print(f"Model được chọn: {model_size}")
        print(f"Ngôn ngữ được chọn: {language or 'Tự động'}")
        print("Thiết bị: CUDA")
        print("Compute type: float16")
        print("=======================================\n")

        # Khóa nút trong khi phiên âm
        self.upload_view.transcribe_button.setEnabled(False)
        self.record_view.transcribe_button.setEnabled(False)

        # Tạo worker mới
        self.worker = TranscriptionWorker(
            self.pending_audio,
            model_size=model_size,
            language=language,
            parent=self
        )

        self.worker.status_changed.connect(
            self.update_transcription_status
        )

        self.worker.transcription_completed.connect(
            self.on_transcription_done
        )

        self.worker.error_occurred.connect(
            self.on_transcription_error
        )

        # Quan trọng: đợi QThread kết thúc hoàn toàn
        self.worker.finished.connect(
            self.on_transcription_worker_finished
        )

        self.pending_source.set_busy(True)
        self.worker.start()

    def cancel_transcription(self):
        """Hủy: bỏ qua kết quả. Luồng nền tự chạy nốt rồi kết thúc."""
        worker = self.worker
        if worker is None:
            return
        for signal in (worker.status_changed, worker.transcription_completed,
                       worker.error_occurred, worker.finished):
            signal.disconnect()
        worker.finished.connect(worker.deleteLater)
        source = self.pending_source
        self.on_transcription_worker_finished()
        source.set_processing_finished("Đã hủy phiên âm.")

    def on_transcription_worker_finished(self):
        """Khôi phục trạng thái sau khi QThread kết thúc."""

        self.worker = None
        self.pending_source.set_busy(False)

        # Cho phép phiên âm bản ghi micro tiếp theo
        if self.record_view.recording_path:
            self.record_view.transcribe_button.setEnabled(
                self.record_view.recording_state == "stopped"
            )

        # Cho phép phiên âm tệp tải lên
        self.upload_view.transcribe_button.setEnabled(
            bool(self.upload_view.selected_file)
        )


    def on_transcription_error(self, message):
        """Xử lý lỗi phiên âm."""

        self.pending_source.set_processing_error(message)

        print("Lỗi phiên âm:", message)
        
        

    def update_transcription_status(self, message):
    #    """Cập nhật trạng thái phiên âm."""
    
        self.pending_source.status_label.setText(message)

    #def on_transcription_done(self, segments, duration):
    #    """Xử lý khi phiên âm hoàn tất."""

    #    meeting = Meeting(
    #    title=self.pending_title,
    #    audio_path=self.pending_audio
    #    )

    #    meeting.duration = duration

    #    for segment in segments:
    #        meeting.add_segment(segment)

    #    # Lưu cuộc họp vào JSON
    #    try:
    #        saved_path = Storage.save(meeting)
    #        print(f"Đã lưu cuộc họp tại: {saved_path}")

    #    except Exception as error:
    #        QMessageBox.warning(
    #        self,
    #        "Lỗi lưu cuộc họp",
    #        f"Không thể lưu lịch sử cuộc họp:\n{error}"
    #    )
        
    #    # Cập nhật lại thống kê và danh sách cuộc họp
    #    self.refresh_home_data()

    #    # Hiển thị kết quả phiên âm
    #    self.upload_view.set_processing_finished()
    #    self.record_view.set_processing_finished()

    #    self.result_view.set_meeting(meeting)
    #    self.change_page(3)
        
    #    #nút phiên âm chỉ được bật lại khi worker thực sự kết thúc
    #    self.refresh_home_data()

    #    self.upload_view.set_processing_finished()
    #    self.record_view.set_processing_finished()

    #    # Tạm khóa nút đến khi QThread kết thúc hoàn toàn
    #    self.upload_view.transcribe_button.setEnabled(False)
    #    self.record_view.transcribe_button.setEnabled(False)

    #    self.result_view.set_meeting(meeting)
    #    self.change_page(3)
    
    def on_transcription_done(self, segments, duration):
        """Xử lý khi phiên âm hoàn tất."""

        meeting = Meeting(
            title=self.pending_title,
            audio_path=self.pending_audio
        )

        meeting.duration = duration
        meeting.tag = self.pending_tag
        meeting.participants = clone_participants(
            self.pending_participants
        )

        for segment in segments:
            meeting.add_segment(segment)

        try:
            Storage.save(meeting)

        except Exception as error:
            QMessageBox.warning(
                self,
                "Lỗi lưu cuộc họp",
                f"Không thể lưu lịch sử cuộc họp:\n{error}"
            )
            return

        self.refresh_home_data()

        self.pending_source.set_processing_finished()

        self.result_view.set_meeting(meeting)
        self.change_page(3)

        # Bản ghi micro vừa phiên âm xong: thay bản nháp ở trang Ghi âm
        # bằng đúng nội dung mà trang Tóm tắt đang hiển thị.
        if self._is_current_recording(meeting.audio_path):
            self.record_view.show_final_transcript(meeting)

    def on_meeting_saved(self, meeting):
        """Người dùng vừa lưu thay đổi ở trang Tóm tắt (chữ, người tham gia,
        người nói): đồng bộ sang trang Ghi âm nếu cùng một bản ghi."""

        self.refresh_home_data()

        if self._is_current_recording(meeting.audio_path):
            self.record_view.show_final_transcript(meeting)
            self.record_view.sync_participants(meeting)

    def _is_current_recording(self, audio_path):
        """True nếu audio_path chính là bản ghi đang giữ ở trang Ghi âm."""

        current = self.record_view.recording_path

        if not audio_path or not current:
            return False

        try:
            return Path(audio_path).resolve() == Path(current).resolve()
        except OSError:
            return False

    # ------------------------------------------------------------------
    # ĐIỀU HƯỚNG
    # ------------------------------------------------------------------
    NAV_ITEMS = [("Trang chủ", 0), ("Ghi âm", 1), ("Lịch sử", 3),
             ("Tóm tắt", 4), ("Cài đặt", 5)]
    NAV_FOR_PAGE = {0: 0, 1: 1, 2: 1, 3: 3, 4: 4, 5: 5}   # trang 2 (upload) sáng mục Ghi âm