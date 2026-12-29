# Báo cáo so sánh mô hình Whisper Base, Small và Medium

- Thời điểm chạy: 2026-12-29T20:11:55
- Thiết bị: cpu
- Compute type: int8
- Ngôn ngữ phiên âm: vi
- Số tệp âm thanh: 5
- Tệp tham chiếu: `C:\Users\MY PC\Documents\Zalo Received Files\đồ án học phần 2\meeting-stt-app\evaluation\references.csv`

## Kết quả tổng hợp

| Model | File đạt | Corpus WER (%) | WER trung bình/file (%) | Thời gian phiên âm (s) | Tốc độ (giây âm thanh / giây xử lý) |
|---|---:|---:|---:|---:|---:|
| base | 5 | 59.647 | 66.527 | 11.939 | 12.94 |
| small | 5 | 59.868 | 59.622 | 28.648 | 5.393 |
| medium | 5 | 57.332 | 57.448 | 59.669 | 2.589 |

## Cách đọc kết quả

- Corpus WER được tính bằng `(tổng S + tổng D + tổng I) / tổng N × 100%`.
- WER càng thấp thì bản nhận dạng càng gần bản tham chiếu.
- `S` là từ thay thế; `D` là từ bị bỏ sót; `I` là từ chèn thêm.
- Tốc độ lớn hơn 1 nghĩa là xử lý nhanh hơn thời lượng âm thanh; nhỏ hơn 1 nghĩa là xử lý chậm hơn thời gian thực.

## Lưu ý phương pháp

- Các model được chạy trên cùng danh sách file, cùng reference, cùng ngôn ngữ và cùng cấu hình giải mã trong `app/core/transcriber.py`.
- Token WER ở đây tách token theo khoảng trắng sau khi chuẩn hóa Unicode NFC, chữ hoa/thường, dấu câu và khoảng trắng. Tiếng Việt có thể cần phương pháp tách từ ngữ học khác; vì vậy hãy ghi rõ đây là whitespace-token WER trong báo cáo.
- Với kết quả so sánh tốc độ, phải giữ cùng thiết bị và compute type cho cả ba model. Không so sánh trực tiếp thời gian CPU với GPU như cùng điều kiện.
- Thời gian nạp model được báo riêng, không cộng vào thời gian phiên âm từng file.
- File không chạy thành công được ghi trạng thái ERROR và không được tính vào corpus WER của model đó.
- Bản reference phải được con người nghe và chép lại độc lập; không dùng đầu ra Whisper làm reference.

## Nhận xét

Chưa tự động kết luận model tốt nhất. Hãy dựa trên corpus WER, thời gian xử lý, số file chạy thành công và kiểm tra thủ công các bản transcript để đưa ra kết luận.
