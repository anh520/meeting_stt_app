
from app.core.recorder import Recorder
import time

recorder = Recorder()

try:
    print("Bắt đầu ghi âm...")
    recorder.start("data/recordings/test_recording.wav")

    time.sleep(5)

    print("Tạm dừng...")
    recorder.pause()

    time.sleep(2)

    print("Tiếp tục ghi...")
    recorder.resume()

    time.sleep(5)

    print("Kết thúc ghi âm...")
    audio_path = recorder.stop()

    print("Đường dẫn:", audio_path)
    print("Thời lượng:", recorder.get_duration(), "giây")

except Exception as error:
    recorder.stop()
    print("Lỗi ghi âm:", error)
