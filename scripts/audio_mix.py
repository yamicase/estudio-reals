"""Mezcla de audio por estilo con música licenciada, efectos suaves (SFX) en transiciones y títulos,
ducking automático con claridad vocal (sidechaincompress + EQ de bolsillo vocal),
normalización EBU R128 en 2 pasadas (-14 LUFS) y exportación sin sobrescribir.
"""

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
from proyecto import ROOT_DIR, resolve_non_overwriting_export

_JSON_BLOCK_RE = re.compile(r"\{[^{}]*\"input_i\"[^{}]*\}", flags=re.DOTALL)

MUSIC_KEYWORDS = frozenset({"auto", "estilo", "sintetica", "ninguna", "none", "off"})

DEFAULT_SFX_MAP: dict[str, str] = {
    "titulo": "assets/sfx/titulo_pop.wav",
    "transicion_default": "assets/sfx/transicion_suave.wav",
    "crossfade": "assets/sfx/transicion_suave.wav",
    "blur-in": "assets/sfx/transicion_suave.wav",
    "whip-pan-cut": "assets/sfx/transicion_whip.wav",
    "zoom-through-transition": "assets/sfx/transicion_zoom.wav",
    "cierre": "assets/sfx/cierre_cta.wav",
}

MUSIC_CREDITS_CATALOG: dict[str, dict[str, str]] = {
    "educativo.mp3": {
        "titulo": "Inspired",
        "autor": "Kevin MacLeod (incompetech.com)",
        "isrc": "USUAN1600022",
        "licencia": "Creative Commons: By Attribution 4.0 License",
        "licencia_url": "https://creativecommons.org/licenses/by/4.0/",
        "texto": (
            'Música: "Inspired" — Kevin MacLeod (incompetech.com)\n'
            "Licencia Creative Commons: By Attribution 4.0 License\n"
            "https://creativecommons.org/licenses/by/4.0/\n"
        ),
    },
    "noticia.mp3": {
        "titulo": "Tech Live",
        "autor": "Kevin MacLeod (incompetech.com)",
        "isrc": "USUAN1700051",
        "licencia": "Creative Commons: By Attribution 4.0 License",
        "licencia_url": "https://creativecommons.org/licenses/by/4.0/",
        "texto": (
            'Música: "Tech Live" — Kevin MacLeod (incompetech.com)\n'
            "Licencia Creative Commons: By Attribution 4.0 License\n"
            "https://creativecommons.org/licenses/by/4.0/\n"
        ),
    },
    "storytelling.mp3": {
        "titulo": "Beauty Flow",
        "autor": "Kevin MacLeod (incompetech.com)",
        "isrc": "USUAN1900019",
        "licencia": "Creative Commons: By Attribution 4.0 License",
        "licencia_url": "https://creativecommons.org/licenses/by/4.0/",
        "texto": (
            'Música: "Beauty Flow" — Kevin MacLeod (incompetech.com)\n'
            "Licencia Creative Commons: By Attribution 4.0 License\n"
            "https://creativecommons.org/licenses/by/4.0/\n"
        ),
    },
}


def format_music_credit_text(
    bgm_path: Path,
    musica_origen: str,
    estilo: dict | None = None,
) -> str:
    """Devuelve el texto de atribución listo para pegar en la descripción del video."""
    if musica_origen == "auto_sintetica":
        return (
            "Música: Cama ambiental sintética generada localmente por Estudio Reals\n"
            "Sin atribución externa requerida.\n"
        )

    catalog_entry = MUSIC_CREDITS_CATALOG.get(bgm_path.name.lower())
    if catalog_entry is not None:
        return catalog_entry["texto"]

    audio_cfg = (estilo or {}).get("audio", {})
    estilo_credito = audio_cfg.get("musica_credito")
    if isinstance(estilo_credito, str) and estilo_credito.strip():
        return estilo_credito.strip() + "\n"

    return (
        f'Música: "{bgm_path.stem}" ({bgm_path.name})\n'
        "Nota: pista personalizada; verifica y agrega el autor y la licencia de su fuente original.\n"
    )


def write_music_credit_txt(
    export_video_path: Path,
    bgm_path: Path | None,
    musica_origen: str,
    estilo: dict | None = None,
) -> Path | None:
    """Genera un archivo .txt junto al video exportado con el crédito de la pista musical usada."""
    if bgm_path is None:
        return None
    credit_path = export_video_path.with_suffix(".txt")
    credit_text = format_music_credit_text(
        bgm_path=bgm_path,
        musica_origen=musica_origen,
        estilo=estilo,
    )
    credit_path.write_text(credit_text, encoding="utf-8")
    return credit_path


def _resolve_asset_path(raw: str | Path) -> Path:
    p = Path(raw)
    if p.exists():
        return p.resolve()
    rel = ROOT_DIR / raw
    if rel.exists():
        return rel.resolve()
    return p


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
        raise RuntimeError(
            f"No se encontró bloque JSON de loudnorm en la salida de FFmpeg:\n{stderr_text[-1000:]}"
        )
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
    """Genera una cama musical ambiental sutil y determinista (WAV 48kHz estéreo) como respaldo."""
    sample_rate = 48000
    total_frames = max(sample_rate, int(math.ceil((duration + 1.0) * sample_rate)))
    output_wav.parent.mkdir(parents=True, exist_ok=True)

    chord_map = {
        "educativo": (196.00, 246.94, 293.66, 392.00),      # G mayor cálido
        "noticia": (146.83, 220.00, 261.63, 329.63),        # Dm9 editorial
        "storytelling": (130.81, 196.00, 246.94, 329.63),   # Cmaj7 cinematográfico
    }
    freqs = chord_map.get(estilo_nombre, chord_map["educativo"])
    amp = 0.22 / len(freqs)

    buf = bytearray()
    for n in range(total_frames):
        t = n / sample_rate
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


def resolve_style_music(
    estilo: dict,
    output_audio_dir: Path,
    duration: float,
    musica_arg: str | None = None,
    guion_musica: str | None = None,
    sin_musica: bool = False,
) -> tuple[Path | None, str]:
    """Resuelve la pista de música de fondo respetando --sin-musica, manual, guion.json y el estilo.

    Devuelve `(ruta_o_None, origen)` donde `origen` describe cómo se seleccionó la pista.
    """
    if sin_musica:
        return None, "desactivada"

    audio_cfg = estilo.get("audio", {})
    default_music_raw = audio_cfg.get("musica_default")
    estilo_nombre = estilo.get("nombre", "educativo")

    def _resolve_default_or_synth(allow_synth_fallback: bool) -> tuple[Path | None, str]:
        if default_music_raw:
            cand = _resolve_asset_path(default_music_raw)
            if cand.is_file():
                return cand, "estilo"
        if allow_synth_fallback:
            synth = generate_ambient_bgm(
                output_audio_dir / "bgm_auto.wav",
                duration=duration,
                estilo_nombre=estilo_nombre,
            )
            return synth, "auto_sintetica"
        return None, "sin_default"

    raw_music = musica_arg if musica_arg is not None else guion_musica
    if raw_music is not None and str(raw_music).strip():
        token = str(raw_music).strip()
        lower = token.lower()
        if lower in ("ninguna", "none", "off"):
            return None, "desactivada"
        if lower == "sintetica":
            synth = generate_ambient_bgm(
                output_audio_dir / "bgm_auto.wav",
                duration=duration,
                estilo_nombre=estilo_nombre,
            )
            return synth, "auto_sintetica"
        if lower in ("auto", "estilo"):
            return _resolve_default_or_synth(allow_synth_fallback=True)
        cand = _resolve_asset_path(token)
        if not cand.is_file():
            raise FileNotFoundError(f"No se encontró la música de fondo: {raw_music}")
        return cand, ("manual" if musica_arg is not None else "guion")

    # Sin --musica ni guion.musica_fondo: usar automáticamente la música licenciada del estilo
    return _resolve_default_or_synth(allow_synth_fallback=False)


def build_sfx_events(
    guion: dict | None,
    estilo: dict,
    duration: float,
    sin_efectos: bool = False,
    min_gap_sec: float = 0.25,
) -> list[dict]:
    """Construye la lista ordenada y deduplicada de efectos suaves (SFX) para títulos y transiciones."""
    if sin_efectos or not guion:
        return []

    audio_cfg = estilo.get("audio", {})
    if audio_cfg.get("efectos_default", True) is False:
        return []
    guion_audio_cfg = guion.get("audio", {})
    if isinstance(guion_audio_cfg, dict) and guion_audio_cfg.get("efectos") is False:
        return []

    sfx_mapa = dict(DEFAULT_SFX_MAP)
    if isinstance(audio_cfg.get("sfx_mapa"), dict):
        sfx_mapa.update(audio_cfg["sfx_mapa"])

    dur = max(0.5, float(duration))
    candidates: list[tuple[float, int, dict]] = []

    # 1. Transiciones (prioridad 0 si coinciden en el mismo instante con un título)
    for idx, tr in enumerate(guion.get("transiciones", []), start=1):
        at = float(tr.get("at", 0.0))
        if at < 0.0 or at >= dur - 0.12:
            continue
        tipo = str(tr.get("tipo", "blur-in")).strip()
        raw_path = sfx_mapa.get(tipo) or sfx_mapa.get("transicion_default")
        if not raw_path:
            continue
        resolved = _resolve_asset_path(raw_path)
        if not resolved.is_file():
            continue
        candidates.append(
            (
                round(at, 3),
                0,
                {
                    "id": str(tr.get("id", f"trans_{idx}")),
                    "categoria": "transicion",
                    "tipo": tipo,
                    "at": round(at, 3),
                    "archivo": str(resolved),
                },
            )
        )

    # 2. Títulos activos (gancho, capítulos y cierre CTA si está activo)
    for idx, tit in enumerate(guion.get("titulos", []), start=1):
        if tit.get("activo", True) is False:
            continue
        start = float(tit.get("start", 0.0))
        if start < 0.0 or start >= dur - 0.15:
            continue
        # Evitar golpe exactamente en muestra 0
        at = 0.04 if start < 0.04 else start
        tipo = str(tit.get("tipo", "gancho")).strip().lower()
        key = "cierre" if tipo == "cierre" else "titulo"
        raw_path = sfx_mapa.get(key) or sfx_mapa.get("titulo")
        if not raw_path:
            continue
        resolved = _resolve_asset_path(raw_path)
        if not resolved.is_file():
            continue
        candidates.append(
            (
                round(at, 3),
                1,
                {
                    "id": str(tit.get("id", f"titulo_{idx}")),
                    "categoria": "cierre" if key == "cierre" else "titulo",
                    "tipo": tipo,
                    "at": round(at, 3),
                    "archivo": str(resolved),
                },
            )
        )

    candidates.sort(key=lambda item: (item[0], item[1]))
    deduped: list[dict] = []
    last_at = -1e9
    for at, _prio, evt in candidates:
        if at - last_at < min_gap_sec:
            continue
        deduped.append(evt)
        last_at = at

    return deduped


def render_sfx_track(
    sfx_events: list[dict],
    output_wav: Path,
    duration: float,
    sfx_volume: float = 0.24,
) -> Path | None:
    """Renderiza todos los eventos SFX sincronizados en una única pista WAV 48 kHz estéreo."""
    if not sfx_events:
        return None

    output_wav.parent.mkdir(parents=True, exist_ok=True)
    dur = max(0.5, float(duration))
    vol = max(0.0, min(1.5, float(sfx_volume)))

    cmd: list[str] = [
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"anullsrc=r=48000:cl=stereo:d={dur:.3f}",
    ]
    filter_parts: list[str] = []
    mix_labels = ["[0:a]"]

    for idx, evt in enumerate(sfx_events, start=1):
        cmd.extend(["-i", str(evt["archivo"])])
        delay_ms = max(0, int(round(float(evt["at"]) * 1000.0)))
        delay_filter = f"adelay={delay_ms}|{delay_ms}," if delay_ms > 0 else ""
        label = f"[sfx{idx}]"
        filter_parts.append(
            f"[{idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
            f"volume={vol:.4f},{delay_filter}apad,atrim=0:{dur:.3f},asetpts=PTS-STARTPTS{label}"
        )
        mix_labels.append(label)

    filter_parts.append(
        f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:normalize=0,"
        f"alimiter=limit=0.89:attack=5:release=50,"
        f"atrim=0:{dur:.3f},asetpts=PTS-STARTPTS[sfx_out]"
    )

    cmd.extend(
        [
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            "[sfx_out]",
            "-c:a",
            "pcm_s24le",
            str(output_wav),
        ]
    )
    _run_ffmpeg(cmd)
    return output_wav


def mix_with_ducking(
    voice_source: Path,
    bgm_source: Path | None,
    output_wav: Path,
    duration: float,
    bgm_volume: float = 0.24,
    ducking_threshold: float = 0.018,
    ducking_ratio: float = 8.0,
    attack_ms: float = 15.0,
    release_ms: float = 300.0,
    sfx_source: Path | None = None,
    vocal_pocket_eq: bool = True,
) -> dict:
    """Prepara la pista de mezcla en WAV 48 kHz estéreo priorizando siempre la claridad de la voz.

    - Aplica filtro paso-alto sutil a la voz (80 Hz) para limpieza.
    - Si hay música: aplica EQ de bolsillo vocal (-4 dB en 2.2 kHz), fades suaves y
      `sidechaincompress` disparado por la voz para bajar la música mientras se habla.
    - Si hay SFX: suma la pista sincronizada de efectos suaves sin competir con la voz.
    """
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    dur = max(0.5, float(duration))
    has_sfx = sfx_source is not None and sfx_source.is_file()

    # Caso 1: Solo voz (sin música y sin SFX)
    if bgm_source is None and not has_sfx:
        af = (
            f"aformat=sample_rates=48000:channel_layouts=stereo,"
            f"highpass=f=80,apad,atrim=0:{dur:.3f},asetpts=PTS-STARTPTS"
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
            "vocal_pocket_eq": False,
            "musica_usada": None,
            "sfx_pista_usada": None,
            "mezcla_wav": str(output_wav),
        }

    # Caso 2: Voz + SFX (sin música)
    if bgm_source is None and has_sfx:
        filter_complex = (
            f"[0:a]aformat=sample_rates=48000:channel_layouts=stereo,"
            f"highpass=f=80,apad,atrim=0:{dur:.3f},asetpts=PTS-STARTPTS[v_mix];"
            f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo,"
            f"apad,atrim=0:{dur:.3f},asetpts=PTS-STARTPTS[sfx_mix];"
            f"[v_mix][sfx_mix]amix=inputs=2:duration=first:normalize=0[mix_out]"
        )
        _run_ffmpeg(
            [
                "-y",
                "-i",
                str(voice_source),
                "-i",
                str(sfx_source),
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
            "ducking_aplicado": False,
            "vocal_pocket_eq": False,
            "musica_usada": None,
            "sfx_pista_usada": str(sfx_source),
            "mezcla_wav": str(output_wav),
        }

    # Caso 3: Voz + Música con ducking (+ SFX opcional)
    fade_in = min(0.40, dur * 0.15)
    fade_out = min(0.85, dur * 0.20)
    fade_out_start = max(0.0, dur - fade_out)

    thr = max(0.001, min(1.0, float(ducking_threshold)))
    rat = max(1.0, min(20.0, float(ducking_ratio)))
    att = max(0.01, min(2000.0, float(attack_ms)))
    rel = max(0.01, min(9000.0, float(release_ms)))

    pocket_chain = (
        "highpass=f=60,lowpass=f=10000,equalizer=f=2200:t=q:w=1.1:g=-4.0,"
        if vocal_pocket_eq
        else ""
    )

    cmd = [
        "-y",
        "-i",
        str(voice_source),
        "-stream_loop",
        "-1",
        "-i",
        str(bgm_source),
    ]
    filter_parts = [
        f"[0:a]aformat=sample_rates=48000:channel_layouts=stereo,"
        f"highpass=f=80,apad,atrim=0:{dur:.3f},asetpts=PTS-STARTPTS,asplit=2[v_mix][v_sc]",
        f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo,"
        f"atrim=0:{dur:.3f},asetpts=PTS-STARTPTS,"
        f"{pocket_chain}"
        f"volume={bgm_volume:.4f},"
        f"afade=t=in:st=0:d={fade_in:.3f},"
        f"afade=t=out:st={fade_out_start:.3f}:d={fade_out:.3f}[bgm_pre]",
        f"[bgm_pre][v_sc]sidechaincompress="
        f"threshold={thr:.4f}:ratio={rat:.2f}:attack={att:.1f}:release={rel:.1f}:"
        f"makeup=1:knee=3:detection=rms:link=average[bgm_duck]",
    ]

    if has_sfx:
        cmd.extend(["-i", str(sfx_source)])
        filter_parts.append(
            f"[2:a]aformat=sample_rates=48000:channel_layouts=stereo,"
            f"apad,atrim=0:{dur:.3f},asetpts=PTS-STARTPTS[sfx_mix]"
        )
        filter_parts.append(
            "[v_mix][bgm_duck][sfx_mix]amix=inputs=3:duration=first:normalize=0[mix_out]"
        )
    else:
        filter_parts.append(
            "[v_mix][bgm_duck]amix=inputs=2:duration=first:normalize=0[mix_out]"
        )

    cmd.extend(
        [
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            "[mix_out]",
            "-c:a",
            "pcm_s24le",
            str(output_wav),
        ]
    )
    _run_ffmpeg(cmd)

    return {
        "ducking_aplicado": True,
        "vocal_pocket_eq": vocal_pocket_eq,
        "musica_usada": str(bgm_source),
        "sfx_pista_usada": str(sfx_source) if has_sfx else None,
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
    bgm_volume: float | None = None,
    lufs_objetivo: float | None = None,
    export_dir: Path | None = None,
    guion_path: Path | None = None,
    sin_efectos: bool = False,
    sfx_volume: float | None = None,
) -> dict:
    """Paso 7: mezcla voz + música por estilo con ducking + SFX suaves, normaliza a -14 LUFS y exporta sin sobrescribir."""
    if not render_video.exists():
        raise FileNotFoundError(f"No se encontró el video renderizado: {render_video}")
    if not voice_source.exists():
        raise FileNotFoundError(f"No se encontró la fuente de voz: {voice_source}")

    output_audio_dir.mkdir(parents=True, exist_ok=True)
    v_info = probe_info(render_video)
    duration = float(v_info["duration"])

    guion_data: dict | None = None
    if guion_path is not None and guion_path.is_file():
        guion_data = json.loads(guion_path.read_text(encoding="utf-8"))
        if guion_musica is None:
            guion_musica = guion_data.get("fuentes", {}).get("musica_fondo")

    audio_cfg = estilo.get("audio", {})
    target_i = float(lufs_objetivo if lufs_objetivo is not None else audio_cfg.get("lufs_objetivo", -14.0))
    eff_bgm_vol = float(
        bgm_volume if bgm_volume is not None else audio_cfg.get("volumen_musica_default", 0.24)
    )
    eff_sfx_vol = float(
        sfx_volume if sfx_volume is not None else audio_cfg.get("volumen_efectos_default", 0.24)
    )
    duck_ratio = float(audio_cfg.get("ducking_ratio", 8.0))
    duck_thr = float(audio_cfg.get("ducking_threshold", 0.018))
    duck_att = float(audio_cfg.get("ducking_attack_ms", 15.0))
    duck_rel = float(audio_cfg.get("ducking_release_ms", 300.0))

    bgm_path, musica_origen = resolve_style_music(
        estilo=estilo,
        output_audio_dir=output_audio_dir,
        duration=duration,
        musica_arg=musica_arg,
        guion_musica=guion_musica,
        sin_musica=sin_musica,
    )

    sfx_events = build_sfx_events(
        guion=guion_data,
        estilo=estilo,
        duration=duration,
        sin_efectos=sin_efectos,
    )
    sfx_wav: Path | None = None
    if sfx_events:
        sfx_wav = render_sfx_track(
            sfx_events=sfx_events,
            output_wav=output_audio_dir / "sfx_track.wav",
            duration=duration,
            sfx_volume=eff_sfx_vol,
        )

    pre_norm_wav = output_audio_dir / "mezcla_pre_norm.wav"
    norm_wav = output_audio_dir / "audio_master_14lufs.wav"

    mix_info = mix_with_ducking(
        voice_source=voice_source,
        bgm_source=bgm_path,
        output_wav=pre_norm_wav,
        duration=duration,
        bgm_volume=eff_bgm_vol,
        ducking_threshold=duck_thr,
        ducking_ratio=duck_ratio,
        attack_ms=duck_att,
        release_ms=duck_rel,
        sfx_source=sfx_wav,
        vocal_pocket_eq=True,
    )
    mix_info["musica_origen"] = musica_origen
    mix_info["efectos_desactivados"] = bool(sin_efectos)
    mix_info["volumen_efectos"] = eff_sfx_vol if sfx_events else 0.0
    mix_info["efectos_aplicados"] = len(sfx_events)
    mix_info["efectos_eventos"] = sfx_events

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

    credito_path = write_music_credit_txt(
        export_video_path=export_path,
        bgm_path=bgm_path,
        musica_origen=musica_origen,
        estilo=estilo,
    )

    final_loudness = measure_loudness(export_path, target_i=target_i, target_tp=-1.5, target_lra=11.0)
    final_probe = probe_info(export_path)

    report = {
        "exportado": str(export_path),
        "credito_txt": str(credito_path) if credito_path is not None else None,
        "duracion": round(final_probe["duration"], 3),
        "size_bytes": final_probe["size_bytes"],
        "video": final_probe["video"],
        "audio": final_probe["audio"],
        "estilo": estilo.get("nombre"),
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
