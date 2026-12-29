"""
Compare Faster-Whisper Base, Small and Medium on the same evaluation set.

Run from project root:
    python evaluation/compare_models.py

Recommended comparable setup for a 4 GB GPU computer:
    python evaluation/compare_models.py --device cpu --compute-type int8

All models use the project's app.core.transcriber.Transcriber, so the same
decoding options and transcript-cleaning pipeline are applied to each model.
"""

from __future__ import annotations

import argparse
import csv
import gc
import json
import sys
import time
import unicodedata
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

DEFAULT_AUDIO_DIR = PROJECT_ROOT / "tests" / "sample_audio"
DEFAULT_REFERENCES = PROJECT_ROOT / "evaluation" / "references.csv"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "evaluation" / "results"
DEFAULT_MODELS = ("base", "small", "medium")
SUPPORTED_AUDIO = {".wav", ".mp3", ".m4a", ".flac", ".ogg"}


def normalize_text(text: str | None) -> str:
    """Normalize Unicode, case, punctuation and whitespace; keep Vietnamese accents."""
    if text is None:
        return ""
    text = unicodedata.normalize("NFC", str(text)).casefold()
    chars = []
    for char in text:
        category = unicodedata.category(char)
        chars.append(" " if category.startswith(("P", "S")) else char)
    return " ".join("".join(chars).split())


def calculate_errors(reference: str, hypothesis: str) -> dict[str, int]:
    """Compute word/token-level substitutions (S), deletions (D), insertions (I)."""
    ref_tokens = normalize_text(reference).split()
    hyp_tokens = normalize_text(hypothesis).split()

    if not ref_tokens:
        raise ValueError("Bản tham chiếu không được để trống.")

    rows = len(ref_tokens) + 1
    cols = len(hyp_tokens) + 1
    dp = [[0] * cols for _ in range(rows)]

    for i in range(1, rows):
        dp[i][0] = i
    for j in range(1, cols):
        dp[0][j] = j

    for i in range(1, rows):
        for j in range(1, cols):
            cost = 0 if ref_tokens[i - 1] == hyp_tokens[j - 1] else 1
            dp[i][j] = min(
                dp[i - 1][j] + 1,
                dp[i][j - 1] + 1,
                dp[i - 1][j - 1] + cost,
            )

    substitutions = deletions = insertions = 0
    i, j = len(ref_tokens), len(hyp_tokens)

    while i > 0 or j > 0:
        if (
            i > 0 and j > 0
            and ref_tokens[i - 1] == hyp_tokens[j - 1]
            and dp[i][j] == dp[i - 1][j - 1]
        ):
            i -= 1
            j -= 1
        elif i > 0 and j > 0 and dp[i][j] == dp[i - 1][j - 1] + 1:
            substitutions += 1
            i -= 1
            j -= 1
        elif i > 0 and dp[i][j] == dp[i - 1][j] + 1:
            deletions += 1
            i -= 1
        elif j > 0 and dp[i][j] == dp[i][j - 1] + 1:
            insertions += 1
            j -= 1
        else:
            raise RuntimeError("Không thể căn chỉnh bản tham chiếu và bản nhận dạng.")

    return {
        "S": substitutions,
        "D": deletions,
        "I": insertions,
        "N": len(ref_tokens),
    }


def calculate_wer(reference: str, hypothesis: str) -> tuple[float, dict[str, int]]:
    counts = calculate_errors(reference, hypothesis)
    wer = (counts["S"] + counts["D"] + counts["I"]) / counts["N"] * 100.0
    return wer, counts


def read_references(path: Path) -> dict[str, str]:
    if not path.is_file():
        raise FileNotFoundError(
            f"Không tìm thấy {path}. Hãy tạo evaluation/references.csv."
        )

    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        required = {"filename", "reference"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError("references.csv cần hai cột: filename,reference")

        references: dict[str, str] = {}
        for row_number, row in enumerate(reader, start=2):
            filename = (row.get("filename") or "").strip()
            reference = (row.get("reference") or "").strip()
            if not filename:
                continue
            if filename in references:
                raise ValueError(
                    f"Filename bị trùng tại dòng {row_number}: {filename}"
                )
            references[filename] = reference

    return references


def discover_audio(audio_dir: Path) -> list[Path]:
    if not audio_dir.is_dir():
        raise NotADirectoryError(f"Không tìm thấy thư mục âm thanh: {audio_dir}")
    return sorted(
        item for item in audio_dir.iterdir()
        if item.is_file() and item.suffix.lower() in SUPPORTED_AUDIO
    )


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def aggregate_by_model(rows: list[dict[str, Any]], models: tuple[str, ...]) -> list[dict[str, Any]]:
    summary_rows = []

    for model_name in models:
        successful = [
            row for row in rows
            if row["model"] == model_name and row["status"] == "OK"
        ]

        total_s = sum(int(row["S"]) for row in successful)
        total_d = sum(int(row["D"]) for row in successful)
        total_i = sum(int(row["I"]) for row in successful)
        total_n = sum(int(row["reference_tokens"]) for row in successful)
        total_audio = sum(float(row["audio_seconds"]) for row in successful)
        total_transcribe = sum(float(row["transcription_seconds"]) for row in successful)
        model_load_times = [
            float(row["model_load_seconds"])
            for row in rows
            if row["model"] == model_name and row["model_load_seconds"] not in ("", None)
        ]

        corpus_wer = (
            (total_s + total_d + total_i) / total_n * 100.0
            if total_n else None
        )
        file_wers = [float(row["wer_percent"]) for row in successful]
        speed_ratio = (
            total_audio / total_transcribe
            if total_transcribe > 0 else None
        )

        summary_rows.append({
            "model": model_name,
            "files_ok": len(successful),
            "files_failed": sum(
                1 for row in rows
                if row["model"] == model_name and row["status"] != "OK"
            ),
            "reference_tokens": total_n,
            "S": total_s,
            "D": total_d,
            "I": total_i,
            "total_errors": total_s + total_d + total_i,
            "corpus_wer_percent": round(corpus_wer, 3) if corpus_wer is not None else "",
            "mean_file_wer_percent": round(sum(file_wers) / len(file_wers), 3) if file_wers else "",
            "audio_seconds": round(total_audio, 3),
            "transcription_seconds": round(total_transcribe, 3),
            "model_load_seconds": round(model_load_times[0], 3) if model_load_times else "",
            "audio_seconds_per_processing_second": round(speed_ratio, 3) if speed_ratio else "",
        })

    return summary_rows


def make_markdown_report(
    summary_rows: list[dict[str, Any]],
    *,
    created_at: str,
    device: str,
    compute_type: str,
    language: str,
    audio_count: int,
    reference_path: Path,
) -> str:
    lines = [
        "# Báo cáo so sánh mô hình Whisper Base, Small và Medium",
        "",
        f"- Thời điểm chạy: {created_at}",
        f"- Thiết bị: {device}",
        f"- Compute type: {compute_type}",
        f"- Ngôn ngữ phiên âm: {language}",
        f"- Số tệp âm thanh: {audio_count}",
        f"- Tệp tham chiếu: `{reference_path}`",
        "",
        "## Kết quả tổng hợp",
        "",
        "| Model | File đạt | Corpus WER (%) | WER trung bình/file (%) | Thời gian phiên âm (s) | Tốc độ (giây âm thanh / giây xử lý) |",
        "|---|---:|---:|---:|---:|---:|",
    ]

    for row in summary_rows:
        lines.append(
            f"| {row['model']} | {row['files_ok']} | "
            f"{row['corpus_wer_percent'] or 'N/A'} | "
            f"{row['mean_file_wer_percent'] or 'N/A'} | "
            f"{row['transcription_seconds'] or 'N/A'} | "
            f"{row['audio_seconds_per_processing_second'] or 'N/A'} |"
        )

    completed = [
        row for row in summary_rows
        if row["corpus_wer_percent"] != ""
    ]
    lines.extend([
        "",
        "## Cách đọc kết quả",
        "",
        "- Corpus WER được tính bằng `(tổng S + tổng D + tổng I) / tổng N × 100%`.",
        "- WER càng thấp thì bản nhận dạng càng gần bản tham chiếu.",
        "- `S` là từ thay thế; `D` là từ bị bỏ sót; `I` là từ chèn thêm.",
        "- Tốc độ lớn hơn 1 nghĩa là xử lý nhanh hơn thời lượng âm thanh; nhỏ hơn 1 nghĩa là xử lý chậm hơn thời gian thực.",
        "",
        "## Lưu ý phương pháp",
        "",
        "- Các model được chạy trên cùng danh sách file, cùng reference, cùng ngôn ngữ và cùng cấu hình giải mã trong `app/core/transcriber.py`.",
        "- Token WER ở đây tách token theo khoảng trắng sau khi chuẩn hóa Unicode NFC, chữ hoa/thường, dấu câu và khoảng trắng. Tiếng Việt có thể cần phương pháp tách từ ngữ học khác; vì vậy hãy ghi rõ đây là whitespace-token WER trong báo cáo.",
        "- Với kết quả so sánh tốc độ, phải giữ cùng thiết bị và compute type cho cả ba model. Không so sánh trực tiếp thời gian CPU với GPU như cùng điều kiện.",
        "- Thời gian nạp model được báo riêng, không cộng vào thời gian phiên âm từng file.",
        "- File không chạy thành công được ghi trạng thái ERROR và không được tính vào corpus WER của model đó.",
        "- Bản reference phải được con người nghe và chép lại độc lập; không dùng đầu ra Whisper làm reference.",
        "",
        "## Nhận xét",
        "",
        "Chưa tự động kết luận model tốt nhất. Hãy dựa trên corpus WER, thời gian xử lý, số file chạy thành công và kiểm tra thủ công các bản transcript để đưa ra kết luận.",
        "",
    ])

    if not completed:
        lines.append("Chưa có model nào tạo được kết quả WER hợp lệ.")
    return "\n".join(lines)


def run(args: argparse.Namespace) -> int:
    audio_dir = args.audio_dir.resolve()
    references_path = args.references.resolve()
    output_dir = args.output_dir.resolve()
    models = tuple(args.models)

    files = discover_audio(audio_dir)
    if not files:
        print(f"Không có file âm thanh được hỗ trợ trong: {audio_dir}")
        return 2

    references = read_references(references_path)
    missing = [
        file.name for file in files
        if not references.get(file.name, "").strip()
    ]
    if missing:
        print("Chưa có bản phiên âm chuẩn (reference) cho:")
        for name in missing:
            print(f"  - {name}")
        print(
            "\nHãy nghe từng file và điền chính xác nội dung vào cột reference "
            "trong evaluation/references.csv. Chương trình chưa chạy model "
            "để tránh tạo báo cáo WER không có căn cứ."
        )
        return 2

    try:
        from app.core.transcriber import Transcriber
    except Exception as error:
        print(f"Không import được Transcriber: {type(error).__name__}: {error}")
        return 2

    rows: list[dict[str, Any]] = []
    print(f"Tập đánh giá: {len(files)} file")
    print(f"Models: {', '.join(models)}")
    print(f"Device: {args.device} | compute type: {args.compute_type} | language: {args.language}")
    print("Lưu ý: lần chạy đầu có thể cần tải model về thư mục models/.\n")

    for model_name in models:
        print(f"\n========== MODEL {model_name.upper()} ==========")
        transcriber = None
        load_seconds = None

        try:
            transcriber = Transcriber(
                model_size=model_name,
                device=args.device,
                compute_type=args.compute_type,
            )

            load_started = time.perf_counter()
            transcriber.load_model()
            load_seconds = time.perf_counter() - load_started
            print(f"Model load time: {load_seconds:.2f}s")

        except Exception as error:
            message = f"MODEL_LOAD_ERROR: {type(error).__name__}: {error}"
            print(message)
            for audio_path in files:
                rows.append({
                    "model": model_name,
                    "filename": audio_path.name,
                    "device": args.device,
                    "compute_type": args.compute_type,
                    "language": args.language,
                    "audio_seconds": "",
                    "model_load_seconds": "",
                    "transcription_seconds": "",
                    "speed_ratio": "",
                    "reference_tokens": "",
                    "S": "",
                    "D": "",
                    "I": "",
                    "wer_percent": "",
                    "reference": references[audio_path.name],
                    "hypothesis": "",
                    "status": message,
                })
            del transcriber
            gc.collect()
            continue

        for index, audio_path in enumerate(files, start=1):
            print(f"[{index}/{len(files)}] {audio_path.name}")
            start_time = time.perf_counter()

            try:
                segments, duration = transcriber.transcribe_file(
                    audio_path,
                    language=None if args.language == "auto" else args.language,
                )
                elapsed = time.perf_counter() - start_time
                hypothesis = " ".join(
                    segment.text.strip()
                    for segment in segments
                    if getattr(segment, "text", "").strip()
                )
                wer, counts = calculate_wer(
                    references[audio_path.name],
                    hypothesis,
                )
                ratio = float(duration) / elapsed if elapsed > 0 else 0.0

                rows.append({
                    "model": model_name,
                    "filename": audio_path.name,
                    "device": args.device,
                    "compute_type": args.compute_type,
                    "language": args.language,
                    "audio_seconds": round(float(duration), 3),
                    "model_load_seconds": round(load_seconds, 3) if load_seconds is not None else "",
                    "transcription_seconds": round(elapsed, 3),
                    "speed_ratio": round(ratio, 3),
                    "reference_tokens": counts["N"],
                    "S": counts["S"],
                    "D": counts["D"],
                    "I": counts["I"],
                    "wer_percent": round(wer, 3),
                    "reference": references[audio_path.name],
                    "hypothesis": hypothesis,
                    "status": "OK",
                })
                print(
                    f"  WER={wer:.2f}% | S={counts['S']} D={counts['D']} "
                    f"I={counts['I']} | time={elapsed:.2f}s"
                )

            except Exception as error:
                message = f"ERROR: {type(error).__name__}: {error}"
                print(f"  {message}")
                rows.append({
                    "model": model_name,
                    "filename": audio_path.name,
                    "device": args.device,
                    "compute_type": args.compute_type,
                    "language": args.language,
                    "audio_seconds": "",
                    "model_load_seconds": round(load_seconds, 3) if load_seconds is not None else "",
                    "transcription_seconds": "",
                    "speed_ratio": "",
                    "reference_tokens": "",
                    "S": "",
                    "D": "",
                    "I": "",
                    "wer_percent": "",
                    "reference": references[audio_path.name],
                    "hypothesis": "",
                    "status": message,
                })

        # Free the current model before loading the next model.
        del transcriber
        gc.collect()

    summary_rows = aggregate_by_model(rows, models)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir.mkdir(parents=True, exist_ok=True)

    detail_path = output_dir / f"model_comparison_details_{timestamp}.csv"
    summary_path = output_dir / f"model_comparison_summary_{timestamp}.csv"
    json_path = output_dir / f"model_comparison_{timestamp}.json"
    report_path = output_dir / f"model_comparison_report_{timestamp}.md"

    detail_fields = [
        "model", "filename", "device", "compute_type", "language",
        "audio_seconds", "model_load_seconds", "transcription_seconds",
        "speed_ratio", "reference_tokens", "S", "D", "I", "wer_percent",
        "reference", "hypothesis", "status",
    ]
    summary_fields = [
        "model", "files_ok", "files_failed", "reference_tokens",
        "S", "D", "I", "total_errors", "corpus_wer_percent",
        "mean_file_wer_percent", "audio_seconds", "transcription_seconds",
        "model_load_seconds", "audio_seconds_per_processing_second",
    ]

    write_csv(detail_path, rows, detail_fields)
    write_csv(summary_path, summary_rows, summary_fields)

    created_at = datetime.now().isoformat(timespec="seconds")
    payload = {
        "created_at": created_at,
        "device": args.device,
        "compute_type": args.compute_type,
        "language": args.language,
        "models": list(models),
        "audio_files": [file.name for file in files],
        "summary": summary_rows,
        "details": rows,
        "wer_definition": "(S + D + I) / N * 100",
        "tokenization": "whitespace-separated tokens after NFC/case/punctuation normalization",
    }
    json_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    report_path.write_text(
        make_markdown_report(
            summary_rows,
            created_at=created_at,
            device=args.device,
            compute_type=args.compute_type,
            language=args.language,
            audio_count=len(files),
            reference_path=references_path,
        ),
        encoding="utf-8",
    )

    print("\n========== SO SÁNH TỔNG HỢP ==========")
    for row in summary_rows:
        print(
            f"{row['model']:>6}: WER={row['corpus_wer_percent'] or 'N/A'}% | "
            f"OK={row['files_ok']} | lỗi={row['files_failed']} | "
            f"time={row['transcription_seconds'] or 'N/A'}s"
        )

    print("\nĐã xuất:")
    print(f"  Chi tiết CSV : {detail_path}")
    print(f"  Tổng hợp CSV : {summary_path}")
    print(f"  JSON         : {json_path}")
    print(f"  Báo cáo MD   : {report_path}")

    return 0 if all(row["files_failed"] == 0 for row in summary_rows) else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="So sánh WER và tốc độ Faster-Whisper Base/Small/Medium."
    )
    parser.add_argument("--audio-dir", type=Path, default=DEFAULT_AUDIO_DIR)
    parser.add_argument("--references", type=Path, default=DEFAULT_REFERENCES)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument(
        "--models", nargs="+", choices=("base", "small", "medium"),
        default=list(DEFAULT_MODELS),
    )
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    parser.add_argument(
        "--compute-type", default="int8",
        help="Use int8 for CPU; use float16 or int8_float16 for CUDA.",
    )
    parser.add_argument("--language", default="vi",
                        help="Language: vi, en, or auto.")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        return run(args)
    except Exception as error:
        print(f"Đánh giá thất bại: {type(error).__name__}: {error}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
