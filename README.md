# meeting-stt-app

Ứng dụng chuyển giọng nói thành văn bản hỗ trợ ghi biên bản cuộc họp
(Đồ án học phần 2, đề tài 8141560).

## Cài đặt nhanh

1. Cài Python 3.13 và **ffmpeg** (đưa vào PATH).
2. Tạo môi trường ảo và cài thư viện:

   ```bash
   python -m venv venv
   # Windows PowerShell:  venv\Scripts\Activate.ps1
   # macOS/Linux:         source .venv/bin/activate
   pip install -r requirements.txt
   ```
3. Chạy từ thư mục gốc dự án:

   ```bash
   python -m app.main
   ```
4. Chạy kiểm thử: `pytest`

## Cấu trúc

- `app/core/` - logic xử lý, **không** import PySide6
- `app/ui/` - giao diện PySide6
- `app/utils/` - cấu hình và tiện ích âm thanh
- `evaluation/` - đo WER
- `tests/sample_audio/` - các file âm thanh thử nghiệm
- `docs/` - báo cáo, slide, hướng dẫn cài đặt
