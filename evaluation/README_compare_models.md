# So sánh Whisper Base, Small và Medium — GhiHọp AI

## 1. Mục tiêu

Chạy ba mô hình Faster-Whisper trên cùng tập âm thanh và cùng bản phiên âm tham chiếu, sau đó tính WER và thời gian xử lý.

Script gọi `app.core.transcriber.Transcriber` hiện có của dự án. Vì thế cả ba mô hình dùng chung pipeline giải mã, lọc VAD và làm sạch transcript mà dự án đang cấu hình.

## 2. Chuẩn bị references.csv

Cần có `evaluation/references.csv` với đúng hai cột:

    filename,reference
    sample_02.wav,"Nội dung chính xác được nghe trong file"
    sample_04.wav,"Nội dung chính xác được nghe trong file"
    ...

Tệp âm thanh hiện có trong bộ tests.zip:
- sample_02.wav
- sample_04.wav
- sample_05.wav
- sample_06.wav
- test.wav

Hãy nghe từng file và tự chép lại đầy đủ vào cột `reference`. Không dùng đầu ra Whisper làm bản chuẩn. Script sẽ dừng nếu một file thiếu reference hoặc reference để trống.

## 3. Cài dependencies

Tại thư mục gốc và trong môi trường `.venv`:

    python -m pip install -r requirements.txt

Đảm bảo có `faster-whisper` và các dependency ứng dụng hiện dùng.

## 4. Cấu hình chạy khuyến nghị cho máy có RTX 2050 4 GB

Để so sánh tốc độ công bằng trên cùng thiết bị và cùng kiểu tính toán, hãy chạy cả ba model bằng CPU int8:

    python evaluation/compare_models.py --device cpu --compute-type int8 --language vi

Model Medium được OpenAI ước tính cần khoảng 5 GB VRAM, nên có khả năng không vừa GPU 4 GB. Nếu chạy Base/Small trên GPU và Medium trên CPU, hãy ghi rõ khác biệt thiết bị; không so sánh thời gian như cùng điều kiện.

Nếu muốn chạy cả ba trên GPU và GPU đủ bộ nhớ:

    python evaluation/compare_models.py --device cuda --compute-type float16 --language vi

Có thể chọn compute type khác được CTranslate2 hỗ trợ, nhưng phải dùng cùng cấu hình cho cả ba nếu so sánh tốc độ.

## 5. Chạy kiểm tra WER helper

    python -m pytest tests/test_wer_eval.py -v

## 6. Tệp đầu ra

Mỗi lần chạy tạo các tệp có dấu thời gian trong `evaluation/results/`:

- `model_comparison_details_*.csv`: từng file, từng model, reference, hypothesis, S/D/I, WER, thời gian.
- `model_comparison_summary_*.csv`: một dòng cho mỗi model, gồm corpus WER, WER trung bình mỗi file, thời gian và số file thành công/thất bại.
- `model_comparison_*.json`: toàn bộ kết quả chi tiết và cấu hình.
- `model_comparison_report_*.md`: báo cáo Markdown có bảng tổng hợp và lưu ý phương pháp.

CSV được ghi UTF-8-BOM để hiển thị tiếng Việt thuận tiện trong Excel.

## 7. Công thức và cách diễn giải

    WER (%) = (S + D + I) / N * 100

- S: từ bị thay thế.
- D: từ bị bỏ sót.
- I: từ bị chèn thêm.
- N: số token trong bản tham chiếu.

`corpus_wer_percent` gộp lỗi và số từ tham chiếu của tất cả tệp thành một tỷ lệ tổng thể. Đây là chỉ số chính để so sánh corpus. `mean_file_wer_percent` là trung bình không trọng số của WER từng file, chỉ nên dùng bổ sung.

**Lưu ý tiếng Việt:** Script hiện tính token theo khoảng trắng sau khi chuẩn hóa Unicode NFC, chữ hoa/thường, dấu câu và khoảng trắng. WER này là whitespace-token WER, không phải WER sau tách từ ngữ học tiếng Việt. Giữ cùng quy tắc cho cả ba model và ghi rõ trong báo cáo.

Tốc độ `audio_seconds_per_processing_second` = tổng thời lượng âm thanh / tổng thời gian phiên âm. Giá trị lớn hơn 1 là xử lý nhanh hơn thời lượng thực; nhỏ hơn 1 là chậm hơn thời gian thực.

Thời gian nạp model được ghi riêng, không tính vào thời gian phiên âm. Lần chạy đầu có thể chậm hơn do tải model xuống thư mục `models/`.

## 8. Mẫu kết luận cho báo cáo đồ án

Không điền trước model chiến thắng. Sau khi chạy, dựa vào kết quả thật để nhận xét:
- Model nào có corpus WER thấp nhất?
- Model nào xử lý nhanh nhất trên cùng thiết bị?
- Có model nào lỗi/không chạy đủ tất cả file không?
- Chất lượng có khác nhau theo file nhiễu, tốc độ nói hoặc độ dài không?

Nên nghe lại các trường hợp có nhiều lỗi S/D/I để xác định nguyên nhân, thay vì chỉ dựa vào một con số WER.
