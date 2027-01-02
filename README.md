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

## Dữ liệu mẫu để kiểm thử (Testing)
Thư mục `samples/` đã có sẵn dữ liệu để test nhanh các tính năng:
- `samples/hop_mau.wav`: File ghi âm mẫu để test chức năng chuyển giọng nói thành văn bản (STT).
- `samples/hop_mau_ref.txt`: Văn bản chuẩn dùng để kiểm tra độ chính xác (WER).
- `samples/ket_qua_mau.docx`: Biên bản họp mẫu được xuất từ hệ thống.

### Cách chạy nhanh
1. Cài đặt thư viện: `pip install -r requirements.txt`
2. Chạy ứng dụng: `python main.py`
3. Chọn file `samples/hop_mau.wav` để thử nghiệm nhận diện và xuất báo cáo.