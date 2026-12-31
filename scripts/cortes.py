"""Cortes inteligentes para modo camara: elimina silencios > 0.6s y muletillas con margen seguro y recalcula timestamps."""

from __future__ import annotations

import json
import re
import subprocess
import unicodedata
from pathlib import Path

from ffmpeg_utils import get_ffmpeg_path
from media import probe_info
from transcribe import format_srt_time

# Muletillas inequívocas (siempre se eliminan)
STRICT_FILLERS = frozenset(
    {
        "eh", "ehh", "ehhh", "em", "emm", "emmm",
        "mmm", "mm", "mmmm", "uh", "uhh", "um", "umm",
        "ahhh", "ahh", "am", "amm", "ehm",
    }
)

# Muletillas contextuales (solo se eliminan si están aisladas por pausas >= 0.25s)
CONTEXTUAL_FILLERS = frozenset({"este", "bueno", "pues", "aja", "ah", "e", "m", "u"})

# Frases muletilla de 2 palabras
TWO_WORD_FILLERS = frozenset({("o", "sea"), ("eh", "pues"), ("este", "pues")})


def _norm_token(word: str) -> str:
    txt = unicodedata.normalize("NFD", word.lower())
    txt = "".join(ch for ch in txt if unicodedata.category(ch) != "Mn")
    return re.sub(r"[^a-z0-9]+", "", txt)


def detect_filler_indices(words: list[dict], context_gap: float = 0.25) -> list[dict]:
    """Identifica índices de palabras que son muletillas en español."""
    removed: list[dict] = []
    skip_idx: set[int] = set()
    n = len(words)

    for i in range(n):
        if i in skip_idx:
            continue
        tok = _norm_token(words[i]["word"])
        prev_gap = words[i]["start"] - (words[i - 1]["end"] if i > 0 else 0.0)
        next_gap = (words[i + 1]["start"] - words[i]["end"]) if i + 1 < n else 1.0

        # Muletillas de 2 palabras (ej. "o sea")
        if i + 1 < n:
            tok2 = _norm_token(words[i + 1]["word"])
            if (tok, tok2) in TWO_WORD_FILLERS:
                after_gap = (words[i + 2]["start"] - words[i + 1]["end"]) if i + 2 < n else 1.0
                if prev_gap >= 0.12 or after_gap >= 0.12 or words[i + 1]["word"].endswith((",", ".")):
                    skip_idx.add(i)
                    skip_idx.add(i + 1)
                    removed.append(
                        {
                            "tipo": "muletilla",
                            "texto": f"{words[i]['word']} {words[i + 1]['word']}",
                            "start": words[i]["start"],
                            "end": words[i + 1]["end"],
                            "indices": [i, i + 1],
                        }
                    )
                    continue

        if tok in STRICT_FILLERS:
            skip_idx.add(i)
            removed.append(
                {
                    "tipo": "muletilla",
                    "texto": words[i]["word"],
                    "start": words[i]["start"],
                    "end": words[i]["end"],
                    "indices": [i],
                }
            )
        elif tok in CONTEXTUAL_FILLERS and (prev_gap >= context_gap and next_gap >= context_gap):
            skip_idx.add(i)
            removed.append(
                {
                    "tipo": "muletilla_contextual",
                    "texto": words[i]["word"],
                    "start": words[i]["start"],
                    "end": words[i]["end"],
                    "indices": [i],
                }
            )

    return removed


def build_keep_segments(
    words: list[dict],
    total_duration: float,
    max_silence: float = 0.6,
    margin: float = 0.10,
) -> tuple[list[dict], list[dict], list[dict]]:
    """Calcula los segmentos a conservar, eliminando silencios > max_silence y muletillas con margen seguro."""
    if not words:
        return ([{"orig_start": 0.0, "orig_end": round(total_duration, 3), "words": []}], [], [])

    fillers = detect_filler_indices(words)
    filler_idx_set = {idx for f in fillers for idx in f["indices"]}

    # Agrupar palabras conservadas en bloques continuos
    groups: list[list[tuple[int, dict]]] = []
    current: list[tuple[int, dict]] = []

    for i, w in enumerate(words):
        if i in filler_idx_set:
            if current:
                groups.append(current)
                current = []
            continue
        if current:
            prev_i, prev_w = current[-1]
            gap = w["start"] - prev_w["end"]
            # Si el silencio supera max_silence (0.6s), abrir un nuevo segmento
            if gap > max_silence:
                groups.append(current)
                current = [(i, w)]
            else:
                current.append((i, w))
        else:
            current = [(i, w)]
    if current:
        groups.append(current)

    if not groups:
        return ([{"orig_start": 0.0, "orig_end": round(total_duration, 3), "words": []}], fillers, [])

    # Aplicar margen de seguridad sin invadir palabras eliminadas ni solapar segmentos vecinos
    raw_segments: list[dict] = []
    for g in groups:
        first_idx, first_w = g[0]
        last_idx, last_w = g[-1]

        s = max(0.0, first_w["start"] - margin)
        e = min(total_duration, last_w["end"] + margin)

        # No invadir una muletilla inmediatamente anterior o posterior
        if first_idx > 0 and (first_idx - 1) in filler_idx_set:
            s = max(s, words[first_idx - 1]["end"])
        if last_idx + 1 < len(words) and (last_idx + 1) in filler_idx_set:
            e = min(e, words[last_idx + 1]["start"])

        if e <= s:
            s = first_w["start"]
            e = max(first_w["end"], s + 0.05)

        raw_segments.append(
            {
                "orig_start": round(s, 3),
                "orig_end": round(e, 3),
                "words": [w for _, w in g],
            }
        )

    # Evitar solapamientos entre segmentos consecutivos tras aplicar margen
    merged: list[dict] = []
    for seg in raw_segments:
        if merged and seg["orig_start"] <= merged[-1]["orig_end"]:
            # Unir si no había muletilla entre ambos; si había muletilla, partir al punto medio
            prev_end = merged[-1]["words"][-1]["end"]
            next_start = seg["words"][0]["start"]
            has_filler_between = any(
                f["start"] >= prev_end - 0.01 and f["end"] <= next_start + 0.01 for f in fillers
            )
            if has_filler_between:
                mid = round((merged[-1]["orig_end"] + seg["orig_start"]) / 2.0, 3)
                merged[-1]["orig_end"] = mid
                seg["orig_start"] = mid
                merged.append(seg)
            else:
                merged[-1]["orig_end"] = max(merged[-1]["orig_end"], seg["orig_end"])
                merged[-1]["words"].extend(seg["words"])
        else:
            merged.append(seg)

    # Registrar silencios cortados
    removed_silences: list[dict] = []
    cursor = 0.0
    for seg in merged:
        if seg["orig_start"] - cursor > 0.05:
            removed_silences.append(
                {
                    "start": round(cursor, 3),
                    "end": seg["orig_start"],
                    "duracion": round(seg["orig_start"] - cursor, 3),
                }
            )
        cursor = seg["orig_end"]
    if total_duration - cursor > 0.05:
        removed_silences.append(
            {
                "start": round(cursor, 3),
                "end": round(total_duration, 3),
                "duracion": round(total_duration - cursor, 3),
            }
        )

    return merged, fillers, removed_silences


def recalculate_words(segments: list[dict]) -> tuple[list[dict], list[dict], float]:
    """Recalcula los timestamps de todas las palabras y segmentos en el nuevo timeline continuo."""
    new_words: list[dict] = []
    timeline_segments: list[dict] = []
    offset = 0.0

    for idx, seg in enumerate(segments, start=1):
        orig_s = float(seg["orig_start"])
        orig_e = float(seg["orig_end"])
        seg_dur = max(0.0, orig_e - orig_s)
        new_s = round(offset, 3)
        new_e = round(offset + seg_dur, 3)

        seg_words: list[dict] = []
        for w in seg["words"]:
            ws = round(new_s + max(0.0, float(w["start"]) - orig_s), 3)
            we = round(min(new_e, new_s + max(0.0, float(w["end"]) - orig_s)), 3)
            if we <= ws:
                we = round(min(new_e, ws + 0.05), 3)
            entry = {
                "word": w["word"],
                "start": ws,
                "end": we,
                "probability": w.get("probability", 1.0),
            }
            seg_words.append(entry)
            new_words.append(entry)

        timeline_segments.append(
            {
                "id": idx,
                "orig_start": orig_s,
                "orig_end": orig_e,
                "new_start": new_s,
                "new_end": new_e,
                "duracion": round(seg_dur, 3),
                "text": " ".join(w["word"] for w in seg_words).strip(),
                "words": seg_words,
            }
        )
        offset += seg_dur

    return timeline_segments, new_words, round(offset, 3)


def cut_video_with_ffmpeg(
    input_video: Path,
    segments: list[dict],
    output_video: Path,
    fps: int = 30,
) -> None:
    """Corta y concatena con precisión de frame (trim/atrim + micro-fade audio de 10ms) usando FFmpeg."""
    ffmpeg = get_ffmpeg_path()
    output_video.parent.mkdir(parents=True, exist_ok=True)

    filter_parts: list[str] = []
    concat_inputs: list[str] = []
    fade_s = 0.010

    for i, seg in enumerate(segments):
        s = float(seg["orig_start"])
        e = float(seg["orig_end"])
        dur = max(0.03, e - s)
        fade_out_st = max(0.0, dur - fade_s)

        filter_parts.append(f"[0:v]trim=start={s:.3f}:end={e:.3f},setpts=PTS-STARTPTS[v{i}]")
        filter_parts.append(
            f"[0:a]atrim=start={s:.3f}:end={e:.3f},asetpts=PTS-STARTPTS,"
            f"afade=t=in:st=0:d={min(fade_s, dur / 3):.3f},"
            f"afade=t=out:st={fade_out_st:.3f}:d={min(fade_s, dur / 3):.3f}[a{i}]"
        )
        concat_inputs.append(f"[v{i}][a{i}]")

    n = len(segments)
    filter_parts.append(f"{''.join(concat_inputs)}concat=n={n}:v=1:a=1[vout][aout]")
    filter_complex = ";".join(filter_parts)

    cmd = [
        ffmpeg,
        "-y",
        "-i",
        str(input_video),
        "-filter_complex",
        filter_complex,
        "-map",
        "[vout]",
        "-map",
        "[aout]",
        "-r",
        str(fps),
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ar",
        "44100",
        "-ac",
        "2",
        "-movflags",
        "+faststart",
        str(output_video),
    ]
    subprocess.run(cmd, check=True, text=True, capture_output=True)


def run_cuts_step(
    modo: str,
    transcripcion_json: Path,
    output_dir: Path,
    video_9x16: Path | None = None,
    max_silence: float = 0.6,
    margin: float = 0.10,
    fps: int = 30,
) -> dict:
    """Ejecuta el paso de cortes (solo corta en modo camara; en modo voz conserva la transcripción intacta)."""
    output_dir.mkdir(parents=True, exist_ok=True)
    tr_data = json.loads(transcripcion_json.read_text(encoding="utf-8"))
    out_tr_json = output_dir / "transcripcion_cortada.json"
    out_tr_srt = output_dir / "transcripcion_cortada.srt"
    out_cortes_json = output_dir / "cortes.json"

    if modo != "camara":
        out_tr_json.write_text(json.dumps(tr_data, ensure_ascii=False, indent=2), encoding="utf-8")
        out_cortes_json.write_text(
            json.dumps(
                {
                    "modo": modo,
                    "cortes_aplicados": False,
                    "duracion_original": tr_data.get("duration", 0.0),
                    "duracion_final": tr_data.get("duration", 0.0),
                    "tiempo_ahorrado": 0.0,
                    "muletillas_eliminadas": [],
                    "segmentos": [],
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        return {
            "cortes_aplicados": False,
            "duracion_original": tr_data.get("duration", 0.0),
            "duracion_final": tr_data.get("duration", 0.0),
            "tiempo_ahorrado": 0.0,
            "transcripcion_cortada": str(out_tr_json),
            "cortes_json": str(out_cortes_json),
        }

    if video_9x16 is None or not video_9x16.exists():
        raise FileNotFoundError(f"No se encontró el video de trabajo 9:16 para cortar: {video_9x16}")

    media_info = probe_info(video_9x16)
    orig_dur = float(media_info["duration"])
    words = tr_data.get("words", [])

    kept_segments, fillers, removed_silences = build_keep_segments(
        words=words,
        total_duration=orig_dur,
        max_silence=max_silence,
        margin=margin,
    )
    timeline_segments, new_words, calc_dur = recalculate_words(kept_segments)

    video_cortado = output_dir / "video_cortado.mp4"
    cut_video_with_ffmpeg(video_9x16, kept_segments, video_cortado, fps=fps)
    real_cut_dur = float(probe_info(video_cortado)["duration"])

    # Guardar transcripción recalculada + SRT
    srt_lines = [
        f"{seg['id']}\n{format_srt_time(seg['new_start'])} --> {format_srt_time(seg['new_end'])}\n{seg['text']}\n"
        for seg in timeline_segments
        if seg["text"]
    ]
    out_tr_srt.write_text("\n".join(srt_lines), encoding="utf-8")

    new_tr = {
        "source": str(video_cortado),
        "model": tr_data.get("model", "small"),
        "task": "transcribe",
        "language": tr_data.get("language", "es"),
        "duration": round(real_cut_dur, 3),
        "text": " ".join(w["word"] for w in new_words).strip(),
        "segments": [
            {
                "id": seg["id"],
                "start": seg["new_start"],
                "end": seg["new_end"],
                "text": seg["text"],
                "words": seg["words"],
            }
            for seg in timeline_segments
        ],
        "words": new_words,
    }
    out_tr_json.write_text(json.dumps(new_tr, ensure_ascii=False, indent=2), encoding="utf-8")

    ahorro = round(max(0.0, orig_dur - real_cut_dur), 3)
    cortes_report = {
        "modo": "camara",
        "cortes_aplicados": True,
        "max_silencio_seg": max_silence,
        "margen_seg": margin,
        "duracion_original": round(orig_dur, 3),
        "duracion_calculada": calc_dur,
        "duracion_final": round(real_cut_dur, 3),
        "tiempo_ahorrado": ahorro,
        "palabras_originales": len(words),
        "palabras_finales": len(new_words),
        "muletillas_eliminadas": fillers,
        "silencios_cortados": removed_silences,
        "segmentos": [
            {
                "id": s["id"],
                "orig_start": s["orig_start"],
                "orig_end": s["orig_end"],
                "new_start": s["new_start"],
                "new_end": s["new_end"],
                "duracion": s["duracion"],
            }
            for s in timeline_segments
        ],
    }
    out_cortes_json.write_text(json.dumps(cortes_report, ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "cortes_aplicados": True,
        "duracion_original": round(orig_dur, 3),
        "duracion_final": round(real_cut_dur, 3),
        "tiempo_ahorrado": ahorro,
        "segmentos_conservados": len(timeline_segments),
        "muletillas_eliminadas": len(fillers),
        "silencios_cortados": len(removed_silences),
        "palabras_antes": len(words),
        "palabras_despues": len(new_words),
        "video_cortado": str(video_cortado),
        "transcripcion_cortada": str(out_tr_json),
        "cortes_json": str(out_cortes_json),
    }
