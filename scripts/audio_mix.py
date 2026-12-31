"""Mezcla de audio con ducking automático (sidechaincompress), normalización EBU R128 en 2 pasadas (-14 LUFS) y exportación sin sobrescribir."""

from __future__ import annotations

import json
import math
import re
import struct
import subprocess
import wave
from pathlib import Path

from ffmpeg_utils import get_ffmpeg_path
from media import probe_info
from proyecto import resolve_non_overwriting_export

_JSON_BLOCK_RE = re.compile(r"\{[^{}]*\"input_i\"[^{}]*\}", flags=re.DOTALL)


def _run_ffmpeg(args: list[str]) -> subprocess.CompletedProcess[str]:
    ffmpeg = get_ffmpeg_path()
    cmd = [ffmpeg, "-hide_banner", *args]
    proc = subprocess.run(cmd, text=True, capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError(
            f"FFmpeg falló (exit={proc.returncode}): {' '.join(cmd)}\n"
            f"STDERR:\n{proc.stderr[-1500:]}"
        )
    return proc


def _parse_loudnorm_json(stderr_text: str) -> dict:
    matches = _JSON_BLOCK_RE.findall(stderr_text)
    if not matches:
        raise RuntimeError(f"No se encontró bloque JSON de loudnorm en la salida de FFmpeg:\n{stderr_text[-1000:]}")
    return json.loads(matches[-1])


def _is_finite_num(val: object) -> bool:
    try:
        return math.isfinite(float(str(val)))
    except (TypeError, ValueError):
        return False


def measure_loudness(
    audio_or_video: Path,
    target_i: float = -14.0,
    target_tp: float = -1.5,
    target_lra: float = 11.0,
) -> dict:
    """Mide loudness EBU R128 real (LUFS integrado, True Peak dBTP y LRA) usando FFmpeg loudnorm."""
    af = f"loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}:print_format=json"
    proc = _run_ffmpeg(["-i", str(audio_or_video), "-vn", "-af", af, "-f", "null", "-"])
    raw = _parse_loudnorm_json(proc.stderr)
    return {
        "input_i": raw.get("input_i"),
        "input_tp": raw.get("input_tp"),
        "input_lra": raw.get("input_lra"),
        "input_thresh": raw.get("input_thresh"),
        "target_offset": raw.get("target_offset"),
    }


def generate_ambient_bgm(output_wav: Path, duration: float, estilo_nombre: str = "educativo") -> Path:
    """Genera una cama musical ambiental sutil y determinista (WAV 48kHz estéreo) para usar con --musica auto."""
    sample_rate = 48000
    total_frames = max(sample_rate, int(math.ceil((duration + 1.0) * sample_rate)))
    output_wav.parent.mkdir(parents=True, exist_ok=True)

    # Acordes suaves según estilo (frecuencias en Hz)
    chord_map = {
        "educativo": (196.00, 246.94, 293.66, 392.00),   # G mayor cálido
        "noticia": (146.83, 220.00, 261.63, 329.63),     # Dm9 editorial
        "storytelling": (130.81, 196.00, 246.94, 329.63),  # Cmaj7 cinematográfico
    }
    freqs = chord_map.get(estilo_nombre, chord_map["educativo"])
    amp = 0.22 / len(freqs)

    buf = bytearray()
    for n in range(total_frames):
        t = n / sample_rate
        # Pulso rítmico muy suave para textura moderna
        pulse = 0.85 + 0.15 * math.sin(2.0 * math.pi * 1.25 * t)
        val_l = 0.0
        val_r = 0.0
        for idx, f in enumerate(freqs):
            detune = 1.0 + (idx - 1.5) * 0.0012
            s_l = math.sin(2.0 * math.pi * f * t)
            s_r = math.sin(2.0 * math.pi * f * detune * t + 0.25 * idx)
            val_l += s_l
            val_r += s_r
        s16_l = max(-32767, min(32767, int(val_l * amp * pulse * 32767)))
        s16_r = max(-32767, min(32767, int(val_r * amp * pulse * 32767)))
        buf.extend(struct.pack("<hh", s16_l, s16_r))

    with wave.open(str(output_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(buf))
    return output_wav


def mix_with_ducking(
    voice_source: Path,
    bgm_source: Path | None,
    output_wav: Path,
    duration: float,
    bgm_volume: float = 0.28,
    ducking_threshold: float = 0.03,
    ducking_ratio: float = 6.0,
    attack_ms: float = 25.0,
    release_ms: float = 350.0,
) -> dict:
    """Prepara la pista de mezcla (voz + música con sidechaincompress si hay música) en WAV 48kHz estéreo."""
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    dur = max(0.5, float(duration))

    if bgm_source is None:
        af = (
            f"aformat=sample_rates=48000:channel_layouts=stereo,"
            f"apad,atrim=0:{dur:.3f},asetpts=PTS-STARTPTS"
        )
        _run_ffmpeg(
            [
                "-y",
                "-i",
                str(voice_source),
                "-vn",
                "-af",
                af,
                "-c:a",
                "pcm_s24le",
                str(output_wav),
            ]
        )
        return {
            "ducking_aplicado": False,
            "musica_usada": None,
            "mezcla_wav": str(output_wav),
        }

    fade_in = min(0.45, dur * 0.15)
    fade_out = min(0.85, dur * 0.2)
    fade_out_start = max(0.0, dur - fade_out)

    # Valores dentro de los rangos reales verificados en FFmpeg sidechaincompress
    thr = max(0.001, min(1.0, float(ducking_threshold)))
    rat = max(1.0, min(20.0, float(ducking_ratio)))
    att = max(0.01, min(2000.0, float(attack_ms)))
    rel = max(0.01, min(9000.0, float(release_ms)))

    filter_complex = (
        f"[0:a]aformat=sample_rates=48000:channel_layouts=stereo,"
        f"apad,atrim=0:{dur:.3f},asetpts=PTS-STARTPTS,asplit=2[v_mix][v_sc];"
        f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo,"
        f"atrim=0:{dur:.3f},asetpts=PTS-STARTPTS,"
        f"volume={bgm_volume:.4f},"
        f"afade=t=in:st=0:d={fade_in:.3f},"
        f"afade=t=out:st={fade_out_start:.3f}:d={fade_out:.3f}[bgm_pre];"
        f"[bgm_pre][v_sc]sidechaincompress="
        f"threshold={thr:.4f}:ratio={rat:.2f}:attack={att:.1f}:release={rel:.1f}:"
        f"makeup=1:knee=4:detection=rms:link=average[bgm_duck];"
        f"[v_mix][bgm_duck]amix=inputs=2:duration=first:normalize=0[mix_out]"
    )

    _run_ffmpeg(
        [
            "-y",
            "-i",
            str(voice_source),
            "-stream_loop",
            "-1",
            "-i",
            str(bgm_source),
            "-filter_complex",
            filter_complex,
            "-map",
            "[mix_out]",
            "-c:a",
            "pcm_s24le",
            str(output_wav),
        ]
    )

    return {
        "ducking_aplicado": True,
        "musica_usada": str(bgm_source),
        "bgm_volume": bgm_volume,
        "ducking_threshold": thr,
        "ducking_ratio": rat,
        "attack_ms": att,
        "release_ms": rel,
        "mezcla_wav": str(output_wav),
    }


def normalize_two_pass_loudnorm(
    input_wav: Path,
    output_wav: Path,
    target_i: float = -14.0,
    target_tp: float = -1.5,
    target_lra: float = 11.0,
) -> dict:
    """Normaliza en 2 pasadas lineales (EBU R128) al objetivo LUFS exacto (default: -14 LUFS)."""
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    measured = measure_loudness(input_wav, target_i=target_i, target_tp=target_tp, target_lra=target_lra)

    all_finite = all(
        _is_finite_num(measured.get(k))
        for k in ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")
    )
    if all_finite:
        af = (
            f"loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}:"
            f"measured_I={measured['input_i']}:measured_TP={measured['input_tp']}:"
            f"measured_LRA={measured['input_lra']}:measured_thresh={measured['input_thresh']}:"
            f"offset={measured['target_offset']}:linear=true:print_format=json"
        )
        mode = "two_pass_linear"
    else:
        af = f"loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}:print_format=json"
        mode = "single_pass_fallback"

    proc = _run_ffmpeg(
        [
            "-y",
            "-i",
            str(input_wav),
            "-af",
            af,
            "-ar",
            "48000",
            "-ac",
            "2",
            "-c:a",
            "pcm_s24le",
            str(output_wav),
        ]
    )
    pass2_stats = _parse_loudnorm_json(proc.stderr)
    return {
        "modo": mode,
        "objetivo_lufs": target_i,
        "objetivo_tp_dbtp": target_tp,
        "objetivo_lra": target_lra,
        "entrada_medida": measured,
        "pasada2_reportada": {
            "output_i": pass2_stats.get("output_i"),
            "output_tp": pass2_stats.get("output_tp"),
            "output_lra": pass2_stats.get("output_lra"),
            "normalization_type": pass2_stats.get("normalization_type"),
        },
        "audio_normalizado_wav": str(output_wav),
    }


def run_audio_export_step(
    nombre_proyecto: str,
    render_video: Path,
    voice_source: Path,
    estilo: dict,
    output_audio_dir: Path,
    musica_arg: str | None = None,
    guion_musica: str | None = None,
    sin_musica: bool = False,
    bgm_volume: float = 0.28,
    lufs_objetivo: float | None = None,
    export_dir: Path | None = None,
) -> dict:
    """Paso 7: mezcla voz + música con ducking, normaliza a -14 LUFS y exporta sin sobrescribir."""
    if not render_video.exists():
        raise FileNotFoundError(f"No se encontró el video renderizado: {render_video}")
    if not voice_source.exists():
        raise FileNotFoundError(f"No se encontró la fuente de voz: {voice_source}")

    output_audio_dir.mkdir(parents=True, exist_ok=True)
    v_info = probe_info(render_video)
    duration = float(v_info["duration"])

    audio_cfg = estilo.get("audio", {})
    target_i = float(lufs_objetivo if lufs_objetivo is not None else audio_cfg.get("lufs_objetivo", -14.0))
    duck_ratio = float(audio_cfg.get("ducking_ratio", 6.0))
    duck_thr = float(audio_cfg.get("ducking_threshold", 0.03))

    bgm_path: Path | None = None
    if not sin_musica:
        raw_music = musica_arg if musica_arg is not None else guion_musica
        if raw_music:
            if str(raw_music).strip().lower() == "auto":
                bgm_path = generate_ambient_bgm(
                    output_audio_dir / "bgm_auto.wav",
                    duration=duration,
                    estilo_nombre=estilo.get("nombre", "educativo"),
                )
            else:
                cand = Path(raw_music)
                if not cand.exists():
                    raise FileNotFoundError(f"No se encontró la música de fondo: {raw_music}")
                bgm_path = cand.resolve()

    pre_norm_wav = output_audio_dir / "mezcla_pre_norm.wav"
    norm_wav = output_audio_dir / "audio_master_14lufs.wav"

    mix_info = mix_with_ducking(
        voice_source=voice_source,
        bgm_source=bgm_path,
        output_wav=pre_norm_wav,
        duration=duration,
        bgm_volume=bgm_volume,
        ducking_threshold=duck_thr,
        ducking_ratio=duck_ratio,
    )

    norm_info = normalize_two_pass_loudnorm(
        input_wav=pre_norm_wav,
        output_wav=norm_wav,
        target_i=target_i,
        target_tp=-1.5,
        target_lra=11.0,
    )

    export_path = resolve_non_overwriting_export(nombre_proyecto, ext=".mp4", export_dir=export_dir)
    _run_ffmpeg(
        [
            "-y",
            "-i",
            str(render_video),
            "-i",
            str(norm_wav),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-movflags",
            "+faststart",
            "-shortest",
            str(export_path),
        ]
    )

    # Medición independiente sobre el MP4 final exportado
    final_loudness = measure_loudness(export_path, target_i=target_i, target_tp=-1.5, target_lra=11.0)
    final_probe = probe_info(export_path)

    report = {
        "exportado": str(export_path),
        "duracion": round(final_probe["duration"], 3),
        "size_bytes": final_probe["size_bytes"],
        "video": final_probe["video"],
        "audio": final_probe["audio"],
        "lufs_objetivo": target_i,
        "lufs_final_medido": float(final_loudness["input_i"]) if _is_finite_num(final_loudness["input_i"]) else final_loudness["input_i"],
        "true_peak_final_dbtp": float(final_loudness["input_tp"]) if _is_finite_num(final_loudness["input_tp"]) else final_loudness["input_tp"],
        "lra_final_lu": float(final_loudness["input_lra"]) if _is_finite_num(final_loudness["input_lra"]) else final_loudness["input_lra"],
        "mezcla": mix_info,
        "normalizacion": norm_info,
    }
    (output_audio_dir / "audio_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return report
