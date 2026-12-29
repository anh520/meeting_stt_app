
from app.core.models import Segment, Meeting


# 1. Tạo một đoạn hội thoại
segment1 = Segment(
    start=0,
    end=5,
    text="Xin chào mọi người."
)

segment2 = Segment(
    start=5,
    end=10,
    text="Chúng ta bắt đầu cuộc họp."
)


# 2. Tạo một cuộc họp
meeting = Meeting(
    title="Cuộc họp kiểm thử"
)

# 3. Thêm các đoạn hội thoại
meeting.add_segment(segment1)
meeting.add_segment(segment2)


# 4. Kiểm tra nội dung
print("Tên cuộc họp:", meeting.title)

print("Mã cuộc họp:", meeting.id)

print("Tổng số đoạn:", len(meeting.segments))

print("Toàn văn:", meeting.transcript)


# 5. Kiểm tra chuyển sang dictionary
data = meeting.to_dict()

print("\nDữ liệu Dictionary:")
print(data)


# 6. Kiểm tra khôi phục dữ liệu
meeting2 = Meeting.from_dict(data)

print("\nKhôi phục thành công:")
print(meeting2.title)
print(meeting2.transcript)


# 7. Kiểm tra kết quả
assert len(meeting2.segments) == 2

assert meeting2.transcript == meeting.transcript

assert meeting2.id == meeting.id

print("\nTẤT CẢ KIỂM THỬ MODELS ĐÃ THÀNH CÔNG!")
