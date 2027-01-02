
"""
Phân tích nội dung cuộc họp bằng Google Gemini API.
Không import PySide6.
"""

import os
import json
import time
import time
import random

from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from app.core.participants import build_analysis_prompt


class ActionItem(BaseModel):
    task: str = Field(description="Công việc cần thực hiện")
    assignee: str = Field(
        description="Người phụ trách; để chuỗi rỗng nếu không xác định"
    )
    deadline: str = Field(
        description="Thời hạn; để chuỗi rỗng nếu không xác định"
    )


class MeetingAnalysis(BaseModel):
    summary: str = Field(description="Nội dung tóm tắt cuộc họp")
    key_points: list[str] = Field(description="Các ý chính")
    action_items: list[ActionItem] = Field(
        description="Danh sách công việc cần làm"
    )


class MeetingSummarizer:

    def __init__(self):
        load_dotenv()

        api_key = os.getenv("GEMINI_API_KEY")
        self.model = os.getenv(
            "GEMINI_MODEL",
            "gemini-3.8-flash"
        )

        if not api_key or api_key == "YOUR_API_KEY":
            raise ValueError(
                "Chưa cấu hình GEMINI_API_KEY trong file .env."
            )

        if not api_key.isascii():
            raise ValueError(
                "GEMINI_API_KEY chứa ký tự không hợp lệ."
            )

        self.client = genai.Client(api_key=api_key)

    def analyze(self, transcript, participants=None, language="vi"):
        """
        Phân tích bản phiên âm. `participants` (không bắt buộc) là danh sách
        người tham gia; khi có, AI được dặn dùng đúng tên trong danh sách
        khi ghi người phụ trách công việc.
        """

        if not isinstance(transcript, str) or not transcript.strip():
            raise ValueError(
                "Nội dung phiên âm đang trống."
            )

        instructions = """
Bạn là trợ lý AI chuyên phân tích nội dung cuộc họp.

Nhiệm vụ:

1. TÓM TẮT:
- Viết ngắn gọn, dễ hiểu bằng tiếng Việt.
- Giữ lại chủ đề và nội dung quan trọng.
- Không thêm thông tin không xuất hiện trong bản ghi.

2. ĐIỂM CHÍNH:
- Liệt kê các chủ đề, thông tin và quyết định quan trọng.
- Mỗi ý ngắn gọn, rõ ràng.
- Không tự suy diễn thành quyết định đã thống nhất.

3. VIỆC CẦN LÀM:
- Chỉ trích xuất công việc được đề cập rõ ràng.
- Không tự tạo nhiệm vụ mới.
- Người phụ trách không được nêu thì để chuỗi rỗng.
- Thời hạn không được nêu thì để chuỗi rỗng.

Toàn bộ kết quả sử dụng tiếng Việt.
Không bịa đặt thông tin.
"""

        
        # Ngôn ngữ của bản tóm tắt đi theo ngôn ngữ giao diện.
        if language == "en":
            instructions = instructions.replace("bằng tiếng Việt", "bằng tiếng Anh")
            instructions = instructions.replace(
                "Toàn bộ kết quả sử dụng tiếng Việt.",
                "Write the summary, key points, tasks and deadlines entirely "
                "in English, even if the transcript is in another language. "
                "Keep people's names unchanged."
            )

        response = None
        max_attempts = 4

        for attempt in range(max_attempts):
            try:
                response = self.client.models.generate_content(
                    model=self.model,
                    contents=build_analysis_prompt(transcript, participants),
                    config=types.GenerateContentConfig(
                        system_instruction=instructions,
                        response_mime_type="application/json",
                        response_schema=MeetingAnalysis,
                        temperature=0.2
                    )
                )

                # Gửi thành công thì dừng vòng lặp.
                break

            except Exception as error:
                error_code = getattr(error, "code", None)

                is_overloaded = (
                    error_code == 503
                    or "503" in str(error)
                    or "UNAVAILABLE" in str(error)
                )

                # Các lỗi khác không tự động thử lại.
                if not is_overloaded:
                    raise

                # Đã hết số lần thử.
                if attempt == max_attempts - 1:
                    raise RuntimeError(
                        "Gemini đang quá tải sau 4 lần thử. "
                        "Vui lòng thử lại sau vài phút."
                    ) from error

                # Chờ tăng dần: khoảng 2, 4, 8 giây.
                wait_seconds = (2 ** (attempt + 1)) + random.uniform(0, 1)

                print(
                    f"Gemini đang quá tải. "
                    f"Thử lại lần {attempt + 2}/{max_attempts} "
                    f"sau {wait_seconds:.1f} giây..."
                )
        
                time.sleep(wait_seconds)

        if response is None:
            raise RuntimeError("Gemini không trả về kết quả.")

        # Đổi JSON của Gemini thành dict cho giao diện sử dụng.
        if not response.text:
            raise RuntimeError("Gemini trả về nội dung rỗng.")

        return MeetingAnalysis.model_validate_json(response.text).model_dump()
