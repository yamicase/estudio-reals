"""Transcriptor con Whisper (faster-whisper) en español con timestamps por palabra. Nunca traduce.

Soporta:
- Modo voz: alineación del texto original del guion con los tiempos reales de Whisper.
- Modo camara: initial_prompt y glosario.json (términos + reemplazos) para vocabulario técnico.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

from faster_whisper import WhisperModel

from subtitulos_align import (
    align_script_with_whisper_words,
    apply_glossary_to_words,
    build_initial_prompt,
    load_glossary,
    rebuild_segments_from_words,
)

MIN_PIPELINE_MODELS = frozenset(
    {"small", "medium", "large-v2", "large-v3", "turbo", "distil-large-v3"}
)


def format_srt_time(seconds: float) -> str:
    ms = int(round(max(0.0, seconds) * 1000))
    hours, rem = divmod(ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def _build_srt_lines(segments_data: list[dict]) -> list[str]:
    lines: list[str] = []
    for idx, seg in enumerate(segments_data, start=1):
        lines.append(
            f"{idx}\n{format_srt_time(seg['start'])} --> {format_srt_time(seg['end'])}\n{seg['text']}\n"
        )
    return lines


def transcribe_file(
    input_path: Path,
    output_dir: Path,
    model_size: str = "small",
    language: str | None = "es",
    device: str = "cpu",
    compute_type: str = "int8",
    output_stem: str | None = None,
    enforce_min_small: bool = False,
    initial_prompt: str | None = None,
    glossary: dict | None = None,
    align_script_text: str | None = None,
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

    effective_prompt = build_initial_prompt(glossary=glossary, custom_prompt=initial_prompt)

    model = WhisperModel(model_size, device=device, compute_type=compute_type)
    transcribe_kwargs: dict = {
        "language": language or "es",
        "task": "transcribe",  # Explícito: nunca traducir
        "word_timestamps": True,
        "vad_filter": True,
    }
    if effective_prompt:
        transcribe_kwargs["initial_prompt"] = effective_prompt

    segments_iter, info = model.transcribe(str(input_path), **transcribe_kwargs)

    segments_raw: list[dict] = []
    words_raw: list[dict] = []

    for idx, seg in enumerate(segments_iter, start=1):
        seg_text = seg.text.strip()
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
                words_raw.append(entry)

        segments_raw.append(
            {
                "id": idx,
                "start": round(float(seg.start), 3),
                "end": round(float(seg.end), 3),
                "text": seg_text,
                "words": words,
            }
        )

    duration = round(float(info.duration), 3)
    raw_text = " ".join(s["text"] for s in segments_raw).strip()

    # Guardar respaldo crudo de Whisper cuando se aplica alineación o glosario
    raw_backup_path: Path | None = None
    if align_script_text or glossary:
        raw_backup_path = output_dir / f"{stem}_whisper_raw.json"
        raw_backup_path.write_text(
            json.dumps(
                {
                    "source": str(input_path),
                    "model": model_size,
                    "language": info.language,
                    "initial_prompt": effective_prompt,
                    "duration": duration,
                    "text": raw_text,
                    "segments": segments_raw,
                    "words": words_raw,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    final_words = [dict(w) for w in words_raw]
    final_segments = segments_raw
    alignment_stats: dict | None = None
    glossary_corrections: list[dict] = []

    if align_script_text and align_script_text.strip():
        final_words, alignment_stats = align_script_with_whisper_words(
            script_text=align_script_text,
            whisper_words=words_raw,
            total_duration=duration,
        )
        final_segments = rebuild_segments_from_words(final_words)
    elif glossary:
        final_words, glossary_corrections = apply_glossary_to_words(
            words=words_raw,
            glossary=glossary,
            total_duration=duration,
        )
        if glossary_corrections:
            final_segments = rebuild_segments_from_words(final_words)

    final_text = " ".join(s["text"] for s in final_segments).strip() or " ".join(
        w["word"] for w in final_words
    ).strip()

    srt_path = output_dir / f"{stem}.srt"
    txt_path = output_dir / f"{stem}.txt"
    json_path = output_dir / f"{stem}.json"

    srt_path.write_text("\n".join(_build_srt_lines(final_segments)), encoding="utf-8")
    txt_path.write_text(final_text, encoding="utf-8")

    payload = {
        "source": str(input_path),
        "model": model_size,
        "task": "transcribe",
        "language": info.language,
        "language_probability": round(float(info.language_probability), 3),
        "initial_prompt": effective_prompt,
        "glosario_fuentes": (glossary or {}).get("fuentes", []),
        "correcciones_glosario": glossary_corrections,
        "alineacion_guion_original": alignment_stats,
        "whisper_raw_json": str(raw_backup_path) if raw_backup_path else None,
        "duration": duration,
        "text": final_text,
        "segments": final_segments,
        "words": final_words,
    }
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "model": model_size,
        "task": "transcribe",
        "language": info.language,
        "initial_prompt_usado": bool(effective_prompt),
        "glosario_fuentes": (glossary or {}).get("fuentes", []),
        "correcciones_glosario": len(glossary_corrections),
        "alineado_con_guion_original": bool(alignment_stats and alignment_stats.get("alineado")),
        "palabras_ajustadas_guion": (alignment_stats or {}).get("palabras_ajustadas", 0),
        "duration": duration,
        "segments": len(final_segments),
        "words": len(final_words),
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
    parser.add_argument("--glosario", type=Path, default=None, help="Ruta a glosario.json opcional.")
    parser.add_argument("--initial-prompt", default=None, help="Prompt inicial para Whisper.")
    parser.add_argument(
        "--guion-original",
        type=Path,
        default=None,
        help="Archivo .txt con el guion original para alinear sobre los tiempos de Whisper.",
    )

    args = parser.parse_args()
    glossary = load_glossary(extra_glossary=args.glosario) if args.glosario else None
    script_text = args.guion_original.read_text(encoding="utf-8").strip() if args.guion_original else None

    res = transcribe_file(
        input_path=args.input,
        output_dir=args.out_dir,
        model_size=args.model,
        language=args.language,
        device=args.device,
        compute_type=args.compute_type,
        initial_prompt=args.initial_prompt,
        glossary=glossary,
        align_script_text=script_text,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
