"""Transcriptor con Whisper (faster-whisper) con timestamps a nivel de palabra."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

from faster_whisper import WhisperModel


def format_srt_time(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    hours, rem = divmod(ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def transcribe_file(
    input_path: Path,
    output_dir: Path,
    model_size: str = "small",
    language: str | None = "es",
    device: str = "cpu",
    compute_type: str = "int8",
) -> dict:
    if not input_path.exists():
        raise FileNotFoundError(f"No existe el archivo de entrada: {input_path}")

    output_dir.mkdir(parents=True, exist_ok=True)
    stem = input_path.stem

    model = WhisperModel(model_size, device=device, compute_type=compute_type)
    segments_iter, info = model.transcribe(
        str(input_path),
        language=language,
        word_timestamps=True,
        vad_filter=True,
    )

    segments_data: list[dict] = []
    all_words: list[dict] = []
    srt_lines: list[str] = []
    full_text_parts: list[str] = []

    for idx, seg in enumerate(segments_iter, start=1):
        seg_text = seg.text.strip()
        full_text_parts.append(seg_text)

        srt_lines.append(
            f"{idx}\n{format_srt_time(seg.start)} --> {format_srt_time(seg.end)}\n{seg_text}\n"
        )

        words = []
        if seg.words:
            for w in seg.words:
                entry = {
                    "word": w.word.strip(),
                    "start": round(w.start, 3),
                    "end": round(w.end, 3),
                    "probability": round(w.probability, 3),
                }
                words.append(entry)
                all_words.append(entry)

        segments_data.append(
            {
                "id": idx,
                "start": round(seg.start, 3),
                "end": round(seg.end, 3),
                "text": seg_text,
                "words": words,
            }
        )

    srt_path = output_dir / f"{stem}.srt"
    txt_path = output_dir / f"{stem}.txt"
    json_path = output_dir / f"{stem}.json"

    srt_path.write_text("\n".join(srt_lines), encoding="utf-8")
    txt_path.write_text(" ".join(full_text_parts).strip(), encoding="utf-8")
    json_path.write_text(
        json.dumps(
            {
                "source": str(input_path),
                "language": info.language,
                "language_probability": round(info.language_probability, 3),
                "duration": round(info.duration, 3),
                "text": " ".join(full_text_parts).strip(),
                "segments": segments_data,
                "words": all_words,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    return {
        "language": info.language,
        "duration": round(info.duration, 3),
        "segments": len(segments_data),
        "words": len(all_words),
        "srt": str(srt_path),
        "txt": str(txt_path),
        "json": str(json_path),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Transcribe audio o video con Whisper.")
    parser.add_argument("input", type=Path, help="Archivo de audio o video a transcribir.")
    parser.add_argument(
        "--out-dir",
        "-o",
        type=Path,
        default=Path("assets/subtitulos"),
        help="Carpeta de salida para .srt, .txt y .json.",
    )
    parser.add_argument(
        "--model",
        "-m",
        default="small",
        help="Modelo Whisper: tiny, base, small, medium, large-v3 (default: small).",
    )
    parser.add_argument(
        "--language",
        "-l",
        default="es",
        help="Código de idioma (ej: es, en) o 'auto' para detección automática.",
    )
    parser.add_argument("--device", default="cpu", help="cpu o cuda (default: cpu).")
    parser.add_argument("--compute-type", default="int8", help="int8, float16, float32.")

    args = parser.parse_args()
    lang = None if args.language.lower() == "auto" else args.language

    res = transcribe_file(
        input_path=args.input,
        output_dir=args.out_dir,
        model_size=args.model,
        language=lang,
        device=args.device,
        compute_type=args.compute_type,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
