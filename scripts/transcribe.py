"""Transcriptor con Whisper (faster-whisper) en español con timestamps por palabra. Nunca traduce."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

from faster_whisper import WhisperModel

MIN_PIPELINE_MODELS = frozenset(
    {"small", "medium", "large-v2", "large-v3", "turbo", "distil-large-v3"}
)


def format_srt_time(seconds: float) -> str:
    ms = int(round(max(0.0, seconds) * 1000))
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
    output_stem: str | None = None,
    enforce_min_small: bool = False,
) -> dict:
    """Transcribe audio/video en español (task='transcribe', nunca traduce) con tiempos por palabra."""
    if not input_path.exists():
        raise FileNotFoundError(f"No existe el archivo de entrada: {input_path}")

    if enforce_min_small and model_size not in MIN_PIPELINE_MODELS:
        raise ValueError(
            f"Modelo Whisper '{model_size}' no permitido en el pipeline. "
            f"Usa 'small' como mínimo ({', '.join(sorted(MIN_PIPELINE_MODELS))})."
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    stem = output_stem or input_path.stem

    model = WhisperModel(model_size, device=device, compute_type=compute_type)
    segments_iter, info = model.transcribe(
        str(input_path),
        language=language or "es",
        task="transcribe",  # Explícito: nunca traducir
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
                clean = w.word.strip()
                if not clean:
                    continue
                entry = {
                    "word": clean,
                    "start": round(float(w.start), 3),
                    "end": round(float(w.end), 3),
                    "probability": round(float(w.probability), 3),
                }
                words.append(entry)
                all_words.append(entry)

        segments_data.append(
            {
                "id": idx,
                "start": round(float(seg.start), 3),
                "end": round(float(seg.end), 3),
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
                "model": model_size,
                "task": "transcribe",
                "language": info.language,
                "language_probability": round(float(info.language_probability), 3),
                "duration": round(float(info.duration), 3),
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
        "model": model_size,
        "task": "transcribe",
        "language": info.language,
        "duration": round(float(info.duration), 3),
        "segments": len(segments_data),
        "words": len(all_words),
        "srt": str(srt_path),
        "txt": str(txt_path),
        "json": str(json_path),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Transcribe audio o video en español con Whisper.")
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
        help="Modelo Whisper: small (mínimo recomendado), medium, large-v3, turbo.",
    )
    parser.add_argument(
        "--language",
        "-l",
        default="es",
        help="Código de idioma (default: es).",
    )
    parser.add_argument("--device", default="cpu", help="cpu o cuda (default: cpu).")
    parser.add_argument("--compute-type", default="int8", help="int8, float16, float32.")

    args = parser.parse_args()
    res = transcribe_file(
        input_path=args.input,
        output_dir=args.out_dir,
        model_size=args.model,
        language=args.language,
        device=args.device,
        compute_type=args.compute_type,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
