
from app.core.transcriber import Transcriber


# Đường dẫn âm thanh kiểm thử
audio_path = "tests/sample_audio/test.wav"


# Khởi tạo bộ phiên âm
transcriber = Transcriber(
    model_size="base",
    device="cpu",
    compute_type="int8"
)


# Tiến hành phiên âm
segments, duration = transcriber.transcribe_file(
    audio_path,
    language="vi"
)


# Hiển thị kết quả
print("\n========== KẾT QUẢ PHIÊN ÂM ==========")

print("Thời lượng:", duration, "giây")

print("Số đoạn hội thoại:", len(segments))

for index, segment in enumerate(segments, start=1):

    print(f"\nĐoạn {index}")

    print("Bắt đầu:", segment.start)

    print("Kết thúc:", segment.end)

    print("Nội dung:", segment.text)


print("\nPHIÊN ÂM HOÀN TẤT!")
