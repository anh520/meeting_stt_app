"""Đo WER trên các file trong tests/sample_audio, ghi kết quả vào results.csv (bước 3)."""

"""
wer_eval.py

Đánh giá chất lượng phiên âm của Faster Whisper
bằng Word Error Rate (WER).

Reference: Văn bản chuẩn do người dùng cung cấp.
Hypothesis: Văn bản được Whisper nhận dạng.

Kết quả được lưu vào evaluation/results.csv.
"""

from pathlib import Path
import csv
import re
import unicodedata

from app.core.transcriber import Transcriber


# ==========================================
# 1. CẤU HÌNH ĐƯỜNG DẪN
# ==========================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

AUDIO_DIR = PROJECT_ROOT / "tests" / "sample_audio"

REFERENCE_DIR = PROJECT_ROOT / "evaluation" / "references"

RESULT_FILE = PROJECT_ROOT / "evaluation" / "results.csv"

SUPPORTED_EXTENSIONS = [
    ".wav",
    ".mp3",
    ".m4a",
    ".flac",
    ".ogg"
]


# ==========================================
# 2. CHUẨN HÓA VĂN BẢN
# ==========================================

def normalize_text(text):
    """
    Chuẩn hóa văn bản trước khi tính WER.

    - Chuyển thành chữ thường.
    - Chuẩn hóa Unicode tiếng Việt.
    - Loại bỏ dấu câu.
    - Loại bỏ khoảng trắng thừa.
    """

    text = unicodedata.normalize("NFC", text)

    text = text.lower()

    # Thay dấu gạch dưới bằng khoảng trắng
    text = text.replace("_", " ")

    # Loại bỏ dấu câu, giữ lại chữ cái,
    # chữ số và ký tự tiếng Việt.
    text = re.sub(
        r"[^\w\s]",
        " ",
        text,
        flags=re.UNICODE
    )

    # Chuẩn hóa khoảng trắng
    text = " ".join(text.split())

    return text


# ==========================================
# 3. TÍNH SỐ LỖI S D I
# ==========================================

def calculate_errors(reference, hypothesis):
    """
    Tính số từ:
    S: Substitution - thay thế
    D: Deletion - xóa
    I: Insertion - chèn thêm

    Sử dụng thuật toán Levenshtein
    với quy hoạch động.
    """

    ref = normalize_text(reference).split()

    hyp = normalize_text(hypothesis).split()

    n = len(ref)
    m = len(hyp)

    if n == 0:
        raise ValueError(
            "Văn bản chuẩn không được để trống."
        )

    # Tạo bảng quy hoạch động
    dp = [
        [0] * (m + 1)
        for _ in range(n + 1)
    ]

    # Khởi tạo hàng đầu tiên
    for j in range(m + 1):
        dp[0][j] = j

    # Khởi tạo cột đầu tiên
    for i in range(n + 1):
        dp[i][0] = i

    # Tính khoảng cách chỉnh sửa
    for i in range(1, n + 1):

        for j in range(1, m + 1):

            if ref[i - 1] == hyp[j - 1]:

                cost = 0

            else:

                cost = 1

            dp[i][j] = min(
                dp[i - 1][j] + 1,       # Xóa
                dp[i][j - 1] + 1,       # Chèn
                dp[i - 1][j - 1] + cost # Thay thế
            )

    # Truy vết để đếm S, D, I
    substitutions = 0
    deletions = 0
    insertions = 0

    i = n
    j = m

    while i > 0 or j > 0:

        # Hai từ giống nhau
        if (
            i > 0
            and j > 0
            and ref[i - 1] == hyp[j - 1]
            and dp[i][j] == dp[i - 1][j - 1]
        ):

            i -= 1
            j -= 1

        # Thay thế một từ
        elif (
            i > 0
            and j > 0
            and dp[i][j] == dp[i - 1][j - 1] + 1
        ):

            substitutions += 1

            i -= 1
            j -= 1

        # Xóa một từ trong văn bản chuẩn
        elif (
            i > 0
            and dp[i][j] == dp[i - 1][j] + 1
        ):

            deletions += 1

            i -= 1

        # Chèn thêm một từ
        elif (
            j > 0
            and dp[i][j] == dp[i][j - 1] + 1
        ):

            insertions += 1

            j -= 1

        else:
            raise RuntimeError(
                "Không thể truy vết bảng WER."
            )

    return {
        "S": substitutions,
        "D": deletions,
        "I": insertions,
        "N": n
    }


# ==========================================
# 4. TÍNH WER
# ==========================================

def calculate_wer(reference, hypothesis):
    """
    Tính tỷ lệ Word Error Rate (%).
    """

    errors = calculate_errors(
        reference,
        hypothesis
    )

    wer = (
        errors["S"]
        + errors["D"]
        + errors["I"]
    ) / errors["N"] * 100

    return wer, errors


# ==========================================
# 5. TÌM FILE ÂM THANH TƯƠNG ỨNG
# ==========================================

def find_audio_file(file_stem):
    """
    Tìm file âm thanh có cùng tên với file reference.
    """

    for extension in SUPPORTED_EXTENSIONS:

        audio_path = AUDIO_DIR / (
            file_stem + extension
        )

        if audio_path.is_file():
            return audio_path

    return None


# ==========================================
# 6. ĐÁNH GIÁ CÁC MẪU ÂM THANH
# ==========================================

def evaluate_dataset():
    """
    Chạy Whisper trên toàn bộ mẫu âm thanh,
    tính WER và lưu kết quả CSV.
    """

    if not REFERENCE_DIR.exists():

        raise FileNotFoundError(
            f"Không tìm thấy thư mục: {REFERENCE_DIR}"
        )

    if not AUDIO_DIR.exists():

        raise FileNotFoundError(
            f"Không tìm thấy thư mục: {AUDIO_DIR}"
        )

    reference_files = sorted(
        REFERENCE_DIR.glob("*.txt")
    )

    if not reference_files:

        raise FileNotFoundError(
            "Chưa có file văn bản chuẩn trong references."
        )

    if len(reference_files) < 5:

        print(
            "CẢNH BÁO: Hiện có ít hơn 5 mẫu đánh giá."
        )

    print("=" * 55)
    print("ĐÁNH GIÁ MÔ HÌNH FASTER WHISPER BẰNG WER")
    print("=" * 55)

    # Khởi tạo Whisper một lần
    transcriber = Transcriber(
        model_size="base",
        device="cpu",
        compute_type="int8"
    )

    results = []

    total_s = 0
    total_d = 0
    total_i = 0
    total_n = 0

    for index, reference_file in enumerate(
        reference_files,
        start=1
    ):

        print(
            f"\n[{index}/{len(reference_files)}] "
            f"Đang đánh giá: {reference_file.stem}"
        )

        audio_path = find_audio_file(
            reference_file.stem
        )

        if audio_path is None:

            print("Không tìm thấy file âm thanh tương ứng.")
            continue

        try:

            # Đọc văn bản chuẩn
            reference = reference_file.read_text(
                encoding="utf-8-sig"
            )

            if not normalize_text(reference):
                print("Văn bản chuẩn đang trống, bỏ qua.")
                continue

            # Chạy Whisper
            segments, duration = transcriber.transcribe_file(
                audio_path,
                language="vi"
            )

            # Ghép các đoạn thành văn bản
            hypothesis = " ".join(
                segment.text
                for segment in segments
            )

            # Tính WER
            wer, errors = calculate_wer(
                reference,
                hypothesis
            )

            # Cộng dồn số lỗi
            total_s += errors["S"]
            total_d += errors["D"]
            total_i += errors["I"]
            total_n += errors["N"]

            # Lưu kết quả từng file
            results.append({
                "filename": audio_path.name,
                "duration_seconds": round(duration, 2),
                "reference_words": errors["N"],
                "substitutions": errors["S"],
                "deletions": errors["D"],
                "insertions": errors["I"],
                "wer_percent": round(wer, 2),
                "reference_text": normalize_text(reference),
                "hypothesis_text": normalize_text(hypothesis)
            })

            print(f"Số từ chuẩn: {errors['N']}")
            print(f"Số từ thay thế: {errors['S']}")
            print(f"Số từ xóa: {errors['D']}")
            print(f"Số từ chèn: {errors['I']}")
            print(f"WER: {wer:.2f}%")

        except Exception as error:

            print(
                f"Lỗi khi xử lý {reference_file.name}: {error}"
            )

    if not results:

        raise RuntimeError(
            "Không có mẫu âm thanh nào được đánh giá thành công."
        )

    # ======================================
    # 7. TÍNH WER TRUNG BÌNH TOÀN BỘ
    # ======================================

    total_errors = (
        total_s + total_d + total_i
    )

    overall_wer = (
        total_errors / total_n * 100
        if total_n > 0 else 0
    )

    print("\n" + "=" * 55)
    print("TỔNG KẾT ĐÁNH GIÁ")
    print("=" * 55)

    print("Số mẫu thành công:", len(results))
    print("Tổng số từ chuẩn:", total_n)
    print("Tổng số từ thay thế:", total_s)
    print("Tổng số từ xóa:", total_d)
    print("Tổng số từ chèn:", total_i)

    print(f"WER tổng thể: {overall_wer:.2f}%")

    # ======================================
    # 8. XUẤT KẾT QUẢ CSV
    # ======================================

    fieldnames = [
        "filename",
        "duration_seconds",
        "reference_words",
        "substitutions",
        "deletions",
        "insertions",
        "wer_percent",
        "reference_text",
        "hypothesis_text"
    ]

    RESULT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with open(
        RESULT_FILE,
        "w",
        newline="",
        encoding="utf-8-sig"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=fieldnames
        )

        writer.writeheader()
        writer.writerows(results)

    print("\nĐã lưu kết quả tại:")
    print(RESULT_FILE)


# ==========================================
# 9. CHƯƠNG TRÌNH CHÍNH
# ==========================================

if __name__ == "__main__":

    evaluate_dataset()
