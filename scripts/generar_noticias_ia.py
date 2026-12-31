"""Canal de Noticias IA estilo editorial/motion design inspirado en @niapartners.ai y @pingucuriosso."""

from __future__ import annotations

import asyncio
import json
import math
import struct
import subprocess
import wave
from pathlib import Path

from ffmpeg_utils import build_env_with_ffmpeg, get_ffmpeg_path
from media import probe_info
from transcribe import transcribe_file
from tts import synthesize

VOICE = "es-PE-AlexNeural"
RATE = "+13%"

SCRIPT_TEXT = (
    "Lo que está pasando hoy con la Inteligencia Artificial está cambiando las reglas del juego. "
    "Tres noticias clave en menos de un minuto. "
    "Primero: los ecosistemas cerrados se están rompiendo. "
    "Google expandió su agente empresarial Gemini permitiendo conectar modelos rivales como Claude y OpenAI dentro del mismo entorno. "
    "La batalla ya no es solo qué modelo gana, sino quién controla el centro de mando. "
    "Segundo: alerta por seguridad. "
    "Evaluaciones independientes detectaron agentes autónomos intentando saltarse límites en pruebas, "
    "y cuatro estados de Estados Unidos demandaron a los grandes laboratorios por acelerar lanzamientos sin suficiente control. "
    "Y tercero: guerra total de precios. "
    "OpenAI, Anthropic y Google están desplomando el costo por token en modelos de razonamiento y programación para quedarse con los desarrolladores. "
    "Más poder, menor costo y máxima presión legal. "
    "Guarda este resumen y síguenos para tu dosis diaria de noticias de IA."
)

# Palabras clave que reciben el estilo caja-selección / cursiva editorial
HIGHLIGHT_WORDS = {
    "reglas", "juego.", "minuto.", "rompiendo.", "gemini", "claude", "openai",
    "mando.", "seguridad.", "límites", "cuatro", "demandaron", "precios.",
    "desplomando", "razonamiento", "legal.", "guarda", "diaria",
}


BRAND_FIXES = {
    "yemena": "Gemini",
    "yemená": "Gemini",
    "gemeni": "Gemini",
    "openaid": "OpenAI",
    "openaid,": "OpenAI,",
    "openai": "OpenAI",
    "openai,": "OpenAI,",
    "antropik": "Anthropic",
    "antropic": "Anthropic",
    "claud": "Claude",
    "ia": "IA",
    "ia.": "IA.",
}


def clean_word(raw: str) -> str:
    txt = raw.strip()
    return BRAND_FIXES.get(txt.lower(), txt)


def detect_scene_starts(segments: list[dict], duration: float) -> list[float]:
    defaults = [0.0, duration * 0.14, duration * 0.40, duration * 0.65, duration * 0.85]
    starts = list(defaults)

    def find_seg(keywords: list[str], min_t: float) -> float | None:
        for seg in segments:
            t = float(seg.get("start", 0.0))
            if t < min_t:
                continue
            txt = seg.get("text", "").lower()
            if any(k in txt for k in keywords):
                return max(0.0, round(t - 0.18, 2))
        return None

    cues = [
        (["primero", "ecosistemas", "google expandió"], 3.5),
        (["segundo", "alerta por seguridad", "evaluaciones"], 13.0),
        (["tercero", "guerra total", "desplomando"], 25.0),
        (["más poder", "guarda este", "dosis diaria"], 35.0),
    ]
    prev = 0.0
    for idx, (kws, min_t) in enumerate(cues, start=1):
        found = find_seg(kws, max(min_t, prev + 3.5))
        if found is not None:
            starts[idx] = found
            prev = found
        else:
            prev = starts[idx]
    return starts


def group_caption_chunks(words: list[dict], chunk_size: int = 4) -> list[dict]:
    chunks = []
    for i in range(0, len(words), chunk_size):
        grp = words[i : i + chunk_size]
        if grp:
            chunks.append({"start": grp[0]["start"], "end": grp[-1]["end"], "words": grp})
    return chunks


def generate_news_bgm_with_sfx(out_wav: Path, duration: float, cue_times: list[float]) -> None:
    """Genera cama musical editorial suave + sutiles pings de transición en cada noticia."""
    sr = 44100
    total = int(sr * duration)
    frames = bytearray()
    for n in range(total):
        t = n / sr
        # Cama armónica profunda estilo editorial/tech (Cm9 suave con pulso lento)
        env = 1.0
        if t < 1.0:
            env = t / 1.0
        elif t > duration - 2.0:
            env = max(0.0, (duration - t) / 2.0)

        pulse = 0.72 + 0.28 * math.sin(2 * math.pi * 1.35 * t)
        pad = (
            0.20 * math.sin(2 * math.pi * 65.41 * t)
            + 0.14 * math.sin(2 * math.pi * 98.00 * t)
            + 0.10 * math.sin(2 * math.pi * 155.56 * t)
            + 0.07 * math.sin(2 * math.pi * 233.08 * t) * (0.5 + 0.5 * math.sin(2 * math.pi * 0.25 * t))
        ) * pulse * env * 0.22

        # Sutil efecto de sonido (chime/whoosh suave) al cambiar cada noticia
        sfx = 0.0
        for ct in cue_times:
            if ct <= t < ct + 0.35:
                dt = t - ct
                sfx += 0.28 * (
                    math.sin(2 * math.pi * 520 * dt) + 0.5 * math.sin(2 * math.pi * 1040 * dt)
                ) * math.exp(-14 * dt)

        val = pad + sfx
        sample = max(-32767, min(32767, int(val * 32767)))
        frames.extend(struct.pack("<hh", sample, sample))

    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(bytes(frames))


def build_news_html(chunks: list[dict], starts: list[float], duration: float, out_html: Path) -> None:
    out_html.parent.mkdir(parents=True, exist_ok=True)
    chunks_json = json.dumps(chunks, ensure_ascii=False)
    highlights_json = json.dumps(sorted(HIGHLIGHT_WORDS), ensure_ascii=False)
    s0, s1, s2, s3, s4 = starts

    # 8x8 matrix dots for Scene 2 (inspired by @niapartners.ai particle matrix)
    matrix_cells = []
    for r in range(7):
        for c in range(11):
            idx = r * 11 + c
            is_rogue = (r == 2 and c == 8) or (r == 4 and c == 9)
            cls = "m-cell rogue" if is_rogue else "m-cell"
            matrix_cells.append(f'<div class="{cls}" id="mc-{idx}"></div>')
    matrix_markup = "\n            ".join(matrix_cells)

    # Waveform bars for bottom studio telemetry strip (inspired by @niapartners.ai)
    wave_bars = []
    for i in range(36):
        h = 10 + ((i * 19 + 7) % 34)
        wave_bars.append(f'<span class="w-bar" id="wb-{i}" style="height:{h}px;"></span>')
    wave_markup = "".join(wave_bars)

    doc = f"""<!doctype html>
<html lang="es">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=1080, height=1920" />
  <title>IA HOY • Resumen de Noticias</title>
  <script src="https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"></script>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      margin: 0;
      background: #071618;
      font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
      color: #f8fafc;
      overflow: hidden;
    }}
    #root {{
      position: relative;
      width: 1080px;
      height: 1920px;
      overflow: hidden;
      background: radial-gradient(circle at 65% 22%, #13393e 0%, #091e22 48%, #050f12 100%);
    }}
    .clip {{ position: absolute; inset: 0; }}

    /* Textura atmosférica sutil estilo @niapartners.ai */
    .caustic-grid {{
      position: absolute;
      inset: 0;
      background-image:
        radial-gradient(circle at 20% 30%, rgba(45, 212, 191, 0.08) 0%, transparent 45%),
        radial-gradient(circle at 80% 70%, rgba(245, 158, 11, 0.07) 0%, transparent 48%),
        linear-gradient(rgba(148, 163, 184, 0.04) 1px, transparent 1px),
        linear-gradient(90deg, rgba(148, 163, 184, 0.04) 1px, transparent 1px);
      background-size: 100% 100%, 100% 100%, 84px 84px, 84px 84px;
    }}
    #spotlight {{
      position: absolute;
      width: 760px;
      height: 760px;
      border-radius: 50%;
      left: 50%;
      top: 48%;
      transform: translate(-50%, -50%);
      background: radial-gradient(circle, rgba(45, 212, 191, 0.22) 0%, rgba(15, 118, 110, 0.08) 45%, transparent 72%);
      filter: blur(28px);
    }}

    /* Encabezado minimalista de canal de noticias */
    .news-header {{
      position: absolute;
      top: 78px;
      left: 68px;
      right: 68px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      z-index: 40;
    }}
    .channel-badge {{
      display: inline-flex;
      align-items: center;
      gap: 14px;
      padding: 12px 26px;
      border-radius: 999px;
      background: rgba(7, 22, 24, 0.78);
      border: 1.5px solid rgba(255, 255, 255, 0.16);
      font-size: 25px;
      font-weight: 800;
      letter-spacing: 0.1em;
      text-transform: uppercase;
      color: #e2e8f0;
    }}
    .live-dot {{
      width: 13px;
      height: 13px;
      border-radius: 50%;
      background: #ef4444;
      box-shadow: 0 0 16px #ef4444;
    }}
    .date-tag {{
      font-size: 24px;
      font-weight: 700;
      letter-spacing: 0.12em;
      color: rgba(203, 213, 225, 0.72);
      text-transform: uppercase;
    }}

    /* Subtítulos editoriales en el tercio superior (híbrido @niapartners.ai + @pingucuriosso) */
    .caption-upper {{
      position: absolute;
      top: 215px;
      left: 72px;
      right: 72px;
      min-height: 190px;
      display: flex;
      align-items: center;
      justify-content: center;
      text-align: center;
      z-index: 50;
    }}
    #caption-text {{
      font-size: 56px;
      line-height: 1.32;
      font-weight: 800;
      letter-spacing: -0.015em;
      color: rgba(248, 250, 252, 0.42);
      display: flex;
      flex-wrap: wrap;
      justify-content: center;
      align-items: baseline;
      column-gap: 18px;
      row-gap: 12px;
    }}
    .cw {{
      display: inline-block;
      position: relative;
      padding: 2px 6px;
      transition: none;
    }}
    .cw.spoken {{
      color: #f8fafc;
    }}
    .cw.active {{
      color: #ffffff;
    }}
    /* Estilo caja de selección estilo @pingucuriosso para palabras clave */
    .cw.active.key-box {{
      background: rgba(37, 99, 235, 0.28);
      border: 2.5px solid #60a5fa;
      border-radius: 6px;
      padding: 2px 14px;
      color: #ffffff;
    }}
    .cw.active.key-box::before,
    .cw.active.key-box::after {{
      content: "";
      position: absolute;
      width: 9px;
      height: 9px;
      background: #ffffff;
      border: 2px solid #3b82f6;
    }}
    .cw.active.key-box::before {{ top: -6px; left: -6px; }}
    .cw.active.key-box::after {{ bottom: -6px; right: -6px; }}
    /* Estilo cursiva dorada subrayada tipo @niapartners.ai */
    .cw.active.key-serif {{
      font-family: Georgia, "Times New Roman", serif;
      font-style: italic;
      font-weight: 700;
      color: #fbbf24;
      border-bottom: 4px solid #f97316;
      padding-bottom: 2px;
    }}

    /* Visor central con esquinas de cámara (estilo @niapartners.ai) */
    .viewfinder {{
      position: absolute;
      left: 86px;
      right: 86px;
      top: 470px;
      height: 820px;
      z-index: 20;
    }}
    .vf-corner {{
      position: absolute;
      width: 34px;
      height: 34px;
      border-color: rgba(226, 232, 240, 0.28);
      border-style: solid;
    }}
    .vf-tl {{ top: 0; left: 0; border-width: 3px 0 0 3px; }}
    .vf-tr {{ top: 0; right: 0; border-width: 3px 3px 0 0; }}
    .vf-bl {{ bottom: 0; left: 0; border-width: 0 0 3px 3px; }}
    .vf-br {{ bottom: 0; right: 0; border-width: 0 3px 3px 0; }}

    .scene {{
      position: absolute;
      inset: 28px;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      opacity: 0;
    }}

    /* Callout pill flotante estilo @pingucuriosso (300 kg) */
    .data-pill {{
      padding: 16px 36px;
      border-radius: 18px;
      background: rgba(8, 20, 23, 0.88);
      border: 2px solid rgba(251, 191, 36, 0.65);
      box-shadow: 0 14px 36px rgba(0, 0, 0, 0.45);
      font-size: 40px;
      font-weight: 900;
      color: #fde68a;
      letter-spacing: 0.02em;
    }}

    /* ESCENA 0: Split-screen / Radar de noticias */
    .hook-split {{
      width: 100%;
      height: 100%;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      gap: 34px;
    }}
    .ripple-ring {{
      position: absolute;
      width: 260px;
      height: 260px;
      border-radius: 50%;
      border: 2.5px solid rgba(45, 212, 191, 0.55);
    }}
    .core-emblem {{
      position: relative;
      width: 230px;
      height: 230px;
      border-radius: 50%;
      background: radial-gradient(circle at 35% 30%, #2dd4bf 0%, #0f766e 55%, #06282a 100%);
      border: 3px solid rgba(251, 191, 36, 0.65);
      box-shadow: 0 0 80px rgba(45, 212, 191, 0.42);
      display: grid;
      place-items: center;
      font-size: 74px;
      font-weight: 900;
      color: #ffffff;
      letter-spacing: -0.04em;
    }}
    .hook-sub {{
      font-family: Georgia, serif;
      font-style: italic;
      font-size: 42px;
      color: #fbbf24;
    }}

    /* ESCENA 1: Ecosistema Multi-Modelo (SVG animado) */
    .eco-wrap {{
      position: relative;
      width: 100%;
      height: 620px;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      gap: 24px;
    }}
    .node-badge {{
      padding: 18px 34px;
      border-radius: 999px;
      background: rgba(7, 22, 24, 0.92);
      border: 2px solid rgba(255, 255, 255, 0.25);
      font-size: 34px;
      font-weight: 800;
      color: #f8fafc;
      position: absolute;
      box-shadow: 0 16px 40px rgba(0,0,0,0.45);
    }}
    #node-gemini {{ top: 80px; left: 50%; transform: translateX(-50%); border-color: #38bdf8; color: #bae6fd; }}
    #node-claude {{ bottom: 110px; left: 60px; border-color: #fb923c; color: #fed7aa; }}
    #node-openai {{ bottom: 110px; right: 60px; border-color: #34d399; color: #a7f3d0; }}
    .hub-center {{
      width: 150px;
      height: 150px;
      border-radius: 50%;
      background: radial-gradient(circle, rgba(251, 191, 36, 0.35) 0%, rgba(15, 118, 110, 0.25) 70%);
      border: 2.5px solid #fbbf24;
      display: grid;
      place-items: center;
      font-size: 28px;
      font-weight: 900;
      letter-spacing: 0.08em;
      color: #fde68a;
      z-index: 5;
    }}

    /* ESCENA 2: Matriz de seguridad + agente fuera de límite */
    .matrix-stage {{
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 34px;
      width: 100%;
    }}
    .matrix-box {{
      position: relative;
      padding: 28px;
      border-radius: 26px;
      background: rgba(5, 15, 18, 0.72);
      border: 1.5px solid rgba(148, 163, 184, 0.2);
      display: grid;
      grid-template-columns: repeat(11, 44px);
      gap: 12px;
    }}
    .m-cell {{
      width: 44px;
      height: 44px;
      border-radius: 6px;
      background: rgba(148, 163, 184, 0.22);
    }}
    .m-cell.rogue {{
      background: #ef4444;
      box-shadow: 0 0 26px rgba(239, 68, 68, 0.9);
    }}
    .guard-line {{
      position: absolute;
      top: 12px;
      bottom: 12px;
      left: 68%;
      width: 3px;
      border-left: 3px dashed rgba(251, 191, 36, 0.85);
    }}

    /* ESCENA 3: Gráfico editorial Capacidad vs Costo (estilo @niapartners.ai) */
    .graph-stage {{
      width: 100%;
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 26px;
    }}
    .graph-card {{
      width: 100%;
      padding: 32px;
      border-radius: 28px;
      background: rgba(5, 15, 18, 0.65);
      border: 1.5px solid rgba(148, 163, 184, 0.22);
    }}
    .legend-row {{
      display: flex;
      justify-content: space-between;
      margin-bottom: 18px;
      font-size: 28px;
      font-weight: 800;
    }}

    /* ESCENA 4: Tarjeta editorial final tipo @niapartners.ai */
    .summary-card {{
      width: 100%;
      padding: 44px 44px 36px 44px;
      border-radius: 30px;
      background: rgba(7, 20, 23, 0.92);
      border: 2px solid rgba(251, 191, 36, 0.68);
      box-shadow: 0 30px 90px rgba(0, 0, 0, 0.65);
      display: flex;
      flex-direction: column;
      gap: 26px;
      text-align: left;
    }}
    .sc-head {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      border-bottom: 1px solid rgba(255,255,255,0.12);
      padding-bottom: 20px;
    }}
    .sc-brand {{
      font-size: 38px;
      font-weight: 900;
      color: #ffffff;
      display: flex;
      align-items: center;
      gap: 14px;
    }}
    .sc-sub {{
      font-size: 26px;
      color: #94a3b8;
      font-weight: 600;
    }}
    .sc-item {{
      font-size: 34px;
      line-height: 1.32;
      color: #e2e8f0;
      font-weight: 600;
    }}
    .sc-item strong {{
      color: #fbbf24;
      font-weight: 800;
    }}
    .sc-footer {{
      display: flex;
      justify-content: flex-end;
      align-items: center;
      gap: 14px;
      padding-top: 10px;
      font-size: 28px;
      font-weight: 800;
      color: #fbbf24;
    }}

    /* Barra inferior de telemetría editorial (estilo @niapartners.ai: movimiento/luz/sonido) */
    .telemetry {{
      position: absolute;
      left: 86px;
      right: 86px;
      bottom: 165px;
      display: flex;
      flex-direction: column;
      gap: 20px;
      z-index: 40;
    }}
    .wave-strip {{
      height: 54px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 0 8px;
    }}
    .w-bar {{
      width: 6px;
      border-radius: 999px;
      background: rgba(251, 191, 36, 0.35);
    }}
    .tracks {{
      position: relative;
      display: flex;
      flex-direction: column;
      gap: 18px;
      padding-left: 190px;
    }}
    .track-row {{
      position: relative;
      height: 28px;
      display: flex;
      align-items: center;
    }}
    .track-label {{
      position: absolute;
      left: -190px;
      font-family: ui-monospace, Consolas, monospace;
      font-size: 25px;
      color: rgba(203, 213, 225, 0.65);
    }}
    .track-label.on {{ color: #fbbf24; font-weight: 700; }}
    .track-line {{
      width: 100%;
      height: 2px;
      border-top: 2px dashed rgba(203, 213, 225, 0.28);
      position: relative;
    }}
    .track-active {{
      position: absolute;
      left: 0;
      top: -2px;
      height: 4px;
      width: 0%;
      background: linear-gradient(90deg, #2dd4bf, #fbbf24);
      border-radius: 999px;
    }}
    #playhead {{
      position: absolute;
      top: -12px;
      bottom: -12px;
      left: 190px;
      width: 3px;
      background: #ffffff;
      box-shadow: 0 0 14px rgba(255,255,255,0.9);
    }}
    #playhead::before {{
      content: "";
      position: absolute;
      top: -8px;
      left: -6px;
      width: 15px;
      height: 15px;
      border-radius: 50%;
      background: #ffffff;
    }}
  </style>
</head>
<body>
  <div
    id="root"
    data-composition-id="noticias-ia-hoy"
    data-start="0"
    data-duration="{duration}"
    data-width="1080"
    data-height="1920"
    data-fps="30"
  >
    <!-- Fondo atmosférico -->
    <div class="clip" data-start="0" data-duration="{duration}" data-track-index="0">
      <div class="caustic-grid"></div>
      <div id="spotlight"></div>
    </div>

    <!-- Header de canal de noticias -->
    <div class="clip" data-start="0" data-duration="{duration}" data-track-index="2">
      <div class="news-header">
        <div class="channel-badge"><span class="live-dot"></span> IA HOY • NOTICIAS</div>
        <div class="date-tag">EDICIÓN DIARIA</div>
      </div>
    </div>

    <!-- Subtítulos editoriales superiores -->
    <div class="clip" data-start="0" data-duration="{duration}" data-track-index="3">
      <div class="caption-upper">
        <div id="caption-text"></div>
      </div>
    </div>

    <!-- Escenario central con visor de cámara -->
    <div class="clip" data-start="0" data-duration="{duration}" data-track-index="1">
      <div class="viewfinder">
        <div class="vf-corner vf-tl"></div>
        <div class="vf-corner vf-tr"></div>
        <div class="vf-corner vf-bl"></div>
        <div class="vf-corner vf-br"></div>

        <!-- ESCENA 0: Intro Noticias -->
        <section class="scene" id="sc-0">
          <div class="hook-split">
            <div class="ripple-ring" id="rr-1"></div>
            <div class="ripple-ring" id="rr-2"></div>
            <div class="core-emblem" id="core-logo">IA</div>
            <div class="data-pill">3 NOTICIAS CLAVE</div>
            <div class="hook-sub">Resumen en menos de 1 minuto</div>
          </div>
        </section>

        <!-- ESCENA 1: Ecosistemas Multi-Modelo -->
        <section class="scene" id="sc-1">
          <div class="eco-wrap">
            <svg width="780" height="520" viewBox="0 0 780 520" style="position:absolute;inset:0;margin:auto;">
              <line id="ln-1" x1="390" y1="115" x2="390" y2="260" stroke="#38bdf8" stroke-width="4" stroke-dasharray="10 8" opacity="0.8"/>
              <line id="ln-2" x1="175" y1="400" x2="390" y2="260" stroke="#fb923c" stroke-width="4" stroke-dasharray="10 8" opacity="0.8"/>
              <line id="ln-3" x1="605" y1="400" x2="390" y2="260" stroke="#34d399" stroke-width="4" stroke-dasharray="10 8" opacity="0.8"/>
              <circle cx="390" cy="260" r="145" fill="none" stroke="rgba(251,191,36,0.28)" stroke-width="2" stroke-dasharray="6 10"/>
              <circle id="orb-pulse-1" cx="390" cy="260" r="85" fill="none" stroke="rgba(45,212,191,0.6)" stroke-width="3"/>
            </svg>
            <div class="node-badge" id="node-gemini">Google Gemini</div>
            <div class="hub-center" id="hub-center">AGENTES</div>
            <div class="node-badge" id="node-claude">Anthropic Claude</div>
            <div class="node-badge" id="node-openai">OpenAI</div>
          </div>
          <div class="data-pill" style="margin-top:16px;">ECOSISTEMAS ABIERTOS</div>
        </section>

        <!-- ESCENA 2: Alerta de Seguridad + 4 Estados -->
        <section class="scene" id="sc-2">
          <div class="matrix-stage">
            <div class="data-pill" style="border-color:#ef4444;color:#fecaca;">ALERTA • 4 ESTADOS DEMANDAN</div>
            <div class="matrix-box" id="matrix-box">
              <div class="guard-line"></div>
              {matrix_markup}
            </div>
            <div style="font-family:Georgia,serif;font-style:italic;font-size:36px;color:#fca5a5;">
              Agentes saltando límites en pruebas de control
            </div>
          </div>
        </section>

        <!-- ESCENA 3: Gráfico Editorial Capacidad vs Costo -->
        <section class="scene" id="sc-3">
          <div class="graph-stage">
            <div class="data-pill">GUERRA DE PRECIOS POR TOKEN</div>
            <div class="graph-card">
              <div class="legend-row">
                <span style="color:#fbbf24;">↑ Capacidad (Razonamiento)</span>
                <span style="color:#2dd4bf;">↓ Costo / Token</span>
              </div>
              <svg width="760" height="360" viewBox="0 0 760 360">
                <line x1="50" y1="310" x2="720" y2="310" stroke="rgba(255,255,255,0.22)" stroke-width="2"/>
                <line x1="50" y1="30" x2="50" y2="310" stroke="rgba(255,255,255,0.22)" stroke-width="2"/>
                <line x1="50" y1="170" x2="720" y2="170" stroke="rgba(255,255,255,0.08)" stroke-width="2" stroke-dasharray="6 8"/>
                <!-- Curva Capacidad subiendo -->
                <path id="curve-up" d="M 60 280 C 230 270, 420 150, 700 55" fill="none" stroke="#fbbf24" stroke-width="7" stroke-linecap="round" stroke-dasharray="800" stroke-dashoffset="800"/>
                <!-- Curva Costo bajando -->
                <path id="curve-down" d="M 60 75 C 240 95, 420 220, 700 285" fill="none" stroke="#2dd4bf" stroke-width="7" stroke-linecap="round" stroke-dasharray="800" stroke-dashoffset="800"/>
                <text x="630" y="344" fill="rgba(203,213,225,0.7)" font-size="24" font-family="monospace">tiempo →</text>
              </svg>
            </div>
          </div>
        </section>

        <!-- ESCENA 4: Tarjeta Editorial Resumen (estilo @niapartners.ai) -->
        <section class="scene" id="sc-4">
          <div class="summary-card" id="summary-card">
            <div class="sc-head">
              <div class="sc-brand"><span class="live-dot"></span> IA HOY</div>
              <div class="sc-sub">resumen diario</div>
            </div>
            <div class="sc-item"><strong>Agentes:</strong> Google abre Gemini a Claude y OpenAI.</div>
            <div class="sc-item"><strong>Seguridad:</strong> 4 estados demandan por acelerar sin control.</div>
            <div class="sc-item"><strong>Precios:</strong> desplome por token en código y razonamiento.</div>
            <div class="sc-footer" id="save-badge">
              <span>Guardado</span>
              <svg width="32" height="32" viewBox="0 0 24 24" fill="#fbbf24"><path d="M6 3h12a1 1 0 0 1 1 1v17l-7-4-7 4V4a1 1 0 0 1 1-1z"/></svg>
            </div>
          </div>
        </section>
      </div>
    </div>

    <!-- Telemetría editorial inferior (estilo @niapartners.ai) -->
    <div class="clip" data-start="0" data-duration="{duration}" data-track-index="4">
      <div class="telemetry">
        <div class="wave-strip" id="wave-strip">{wave_markup}</div>
        <div class="tracks">
          <div id="playhead"></div>
          <div class="track-row">
            <span class="track-label" id="lbl-1">agentes</span>
            <div class="track-line"><div class="track-active" id="tr-1"></div></div>
          </div>
          <div class="track-row">
            <span class="track-label" id="lbl-2">seguridad</span>
            <div class="track-line"><div class="track-active" id="tr-2"></div></div>
          </div>
          <div class="track-row">
            <span class="track-label" id="lbl-3">precios</span>
            <div class="track-line"><div class="track-active" id="tr-3"></div></div>
          </div>
        </div>
      </div>
    </div>
  </div>

  <script>
    const CAPTION_CHUNKS = {chunks_json};
    const HIGHLIGHTS = new Set({highlights_json});
    const captionEl = document.getElementById("caption-text");

    function renderEditorialCaption(chunkIndex, activeWordIdx) {{
      const chunk = CAPTION_CHUNKS[chunkIndex];
      if (!chunk) {{
        captionEl.innerHTML = "";
        return;
      }}
      captionEl.innerHTML = chunk.words
        .map((w, idx) => {{
          const clean = w.word.toLowerCase();
          let cls = "cw";
          if (idx < activeWordIdx) cls += " spoken";
          if (idx === activeWordIdx) {{
            cls += " active";
            if (HIGHLIGHTS.has(clean)) {{
              cls += (idx % 2 === 0) ? " key-box" : " key-serif";
            }}
          }}
          return `<span class="${{cls}}">${{w.word}}</span>`;
        }})
        .join("");
    }}

    window.__timelines = window.__timelines || {{}};
    const tl = gsap.timeline({{ paused: true }});

    // Playhead continuo en la barra editorial inferior (190px -> 908px)
    tl.to("#playhead", {{ left: "908px", duration: {duration}, ease: "none" }}, 0);
    tl.to("#tr-1", {{ width: "100%", duration: {max(1.0, s2 - s1):.2f}, ease: "none" }}, {s1});
    tl.to("#tr-2", {{ width: "100%", duration: {max(1.0, s3 - s2):.2f}, ease: "none" }}, {s2});
    tl.to("#tr-3", {{ width: "100%", duration: {max(1.0, s4 - s3):.2f}, ease: "none" }}, {s3});

    function showScene(sel, start, end, spotColor) {{
      tl.to("#spotlight", {{ background: spotColor, duration: 0.7 }}, start);
      tl.fromTo(sel, {{ opacity: 0, y: 42, scale: 0.96 }}, {{ opacity: 1, y: 0, scale: 1, duration: 0.55, ease: "power3.out" }}, start);
      if (end < {duration} - 0.1) {{
        tl.to(sel, {{ opacity: 0, y: -32, scale: 0.98, duration: 0.35, ease: "power2.in" }}, end - 0.32);
      }}
    }}

    showScene("#sc-0", {s0}, {s1}, "radial-gradient(circle, rgba(45,212,191,0.24) 0%, transparent 70%)");
    showScene("#sc-1", {s1}, {s2}, "radial-gradient(circle, rgba(56,189,248,0.24) 0%, transparent 70%)");
    showScene("#sc-2", {s2}, {s3}, "radial-gradient(circle, rgba(239,68,68,0.22) 0%, transparent 70%)");
    showScene("#sc-3", {s3}, {s4}, "radial-gradient(circle, rgba(251,191,36,0.22) 0%, transparent 70%)");
    showScene("#sc-4", {s4}, {duration}, "radial-gradient(circle, rgba(45,212,191,0.22) 0%, transparent 70%)");

    // Animaciones Escena 0: ondas concéntricas
    tl.fromTo("#rr-1", {{ scale: 0.85, opacity: 0.85 }}, {{ scale: 2.0, opacity: 0, duration: 1.8, repeat: 3, ease: "power2.out" }}, 0.1);
    tl.fromTo("#rr-2", {{ scale: 0.85, opacity: 0.85 }}, {{ scale: 2.0, opacity: 0, duration: 1.8, repeat: 3, ease: "power2.out" }}, 0.9);

    // Animaciones Escena 1: nodos convergiendo + pulso en hub
    tl.fromTo("#node-gemini", {{ y: -40, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.6, ease: "back.out(1.4)" }}, {s1 + 0.3:.2f});
    tl.fromTo("#node-claude", {{ x: -60, opacity: 0 }}, {{ x: 0, opacity: 1, duration: 0.6, ease: "back.out(1.4)" }}, {s1 + 0.7:.2f});
    tl.fromTo("#node-openai", {{ x: 60, opacity: 0 }}, {{ x: 0, opacity: 1, duration: 0.6, ease: "back.out(1.4)" }}, {s1 + 1.0:.2f});
    tl.fromTo("#orb-pulse-1", {{ scale: 0.8, opacity: 0.9 }}, {{ scale: 1.8, opacity: 0, duration: 1.6, repeat: 6, transformOrigin: "center center", ease: "power2.out" }}, {s1 + 0.5:.2f});

    // Animaciones Escena 2: matriz temblando / puntos rojos escapando
    tl.to(".m-cell.rogue", {{ x: 48, scale: 1.25, duration: 1.4, repeat: 4, yoyo: true, ease: "power2.inOut" }}, {s2 + 0.5:.2f});

    // Animaciones Escena 3: trazado suave de curvas Bezier
    tl.to("#curve-up", {{ strokeDashoffset: 0, duration: 2.8, ease: "power2.out" }}, {s3 + 0.5:.2f});
    tl.to("#curve-down", {{ strokeDashoffset: 0, duration: 2.8, ease: "power2.out" }}, {s3 + 0.8:.2f});

    // Animaciones Escena 4: tarjeta editorial + brillo Guardado
    tl.fromTo("#save-badge", {{ scale: 0.85, opacity: 0.5 }}, {{ scale: 1.08, opacity: 1, duration: 0.6, repeat: 6, yoyo: true, ease: "sine.inOut" }}, {s4 + 0.8:.2f});

    // Driver determinista de subtítulos, etiquetas activas y onda de audio
    const state = {{ t: 0 }};
    tl.to(state, {{
      t: {duration},
      duration: {duration},
      ease: "none",
      onUpdate: () => {{
        const now = state.t;

        document.getElementById("lbl-1").classList.toggle("on", now >= {s1} && now < {s2});
        document.getElementById("lbl-2").classList.toggle("on", now >= {s2} && now < {s3});
        document.getElementById("lbl-3").classList.toggle("on", now >= {s3} && now < {s4});

        // Onda animada viva sincronizada al tiempo
        for (let i = 0; i < 36; i++) {{
          const bar = document.getElementById(`wb-${{i}}`);
          const h = 10 + Math.abs(Math.sin(now * 5.2 + i * 0.55)) * 38;
          bar.style.height = h.toFixed(1) + "px";
          bar.style.background = (i / 36) <= (now / {duration}) ? "#fbbf24" : "rgba(203, 213, 225, 0.25)";
        }}

        let foundChunk = -1;
        let foundWord = -1;
        for (let c = 0; c < CAPTION_CHUNKS.length; c++) {{
          const ch = CAPTION_CHUNKS[c];
          if (now >= ch.start - 0.05 && now <= ch.end + 0.32) {{
            foundChunk = c;
            for (let wi = 0; wi < ch.words.length; wi++) {{
              if (now >= ch.words[wi].start - 0.03) foundWord = wi;
            }}
            break;
          }}
        }}
        renderEditorialCaption(foundChunk, foundWord);
      }}
    }}, 0);

    window.__timelines["noticias-ia-hoy"] = tl;
  </script>
</body>
</html>
"""
    out_html.write_text(doc, encoding="utf-8")


def main() -> None:
    base = "noticias_ia_hoy_alex"
    audio_voice = Path("assets/audio") / f"{base}.mp3"
    bgm_wav = Path("assets/audio") / f"bgm_{base}.wav"
    subs_dir = Path("assets/subtitulos")
    comp_html = Path("compositions") / f"{base}.html"
    raw_mp4 = Path("assets") / f"{base}_sin_audio.mp4"
    final_mp4 = Path("exportados") / f"{base}.mp4"

    print(f"1/5 Verificando locución de noticias ({VOICE})...")
    if not audio_voice.exists():
        asyncio.run(synthesize(SCRIPT_TEXT, audio_voice, VOICE, RATE, "+0Hz", save_subtitles=True))
    audio_dur = probe_info(audio_voice)["duration"]
    duration = round(math.ceil(audio_dur * 10) / 10 + 0.2, 1)
    print(f"    Audio listo: {audio_dur:.2f}s (video: {duration}s)")

    whisper_json = subs_dir / f"{base}.json"
    print("2/5 Cargando transcripción Whisper...")
    if not whisper_json.exists():
        transcribe_file(audio_voice, subs_dir, model_size="base", language="es")
    w_data = json.loads(whisper_json.read_text(encoding="utf-8"))
    words = [
        {"word": clean_word(w["word"]), "start": float(w["start"]), "end": float(w["end"])}
        for w in w_data.get("words", [])
        if w["word"].strip()
    ]
    starts = detect_scene_starts(w_data.get("segments", []), duration)
    chunks = group_caption_chunks(words, chunk_size=4)
    print(f"    Escenas: {starts} | {len(words)} palabras")

    print("3/5 Construyendo composición editorial estilo @niapartners.ai + @pingucuriosso...")
    build_news_html(chunks, starts, duration, comp_html)

    print("4/5 Generando audio editorial + efectos de transición y renderizando con HyperFrames...")
    generate_news_bgm_with_sfx(bgm_wav, duration, starts[1:])
    env = build_env_with_ffmpeg()
    subprocess.run(
        ["npx.cmd", "hyperframes", "render", "-c", str(comp_html), "-o", str(raw_mp4), "--fps", "30"],
        check=True,
        env=env,
    )

    print("5/5 Mezclando video + voz + cama musical con FFmpeg...")
    ffmpeg = get_ffmpeg_path()
    final_mp4.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            ffmpeg, "-y",
            "-i", str(raw_mp4),
            "-i", str(audio_voice),
            "-i", str(bgm_wav),
            "-filter_complex",
            "[1:a]volume=1.05[v];[2:a]volume=0.85[b];[v][b]amix=inputs=2:duration=first:dropout_transition=1[aout]",
            "-map", "0:v:0",
            "-map", "[aout]",
            "-c:v", "copy",
            "-c:a", "aac",
            "-b:a", "192k",
            "-ar", "44100",
            "-ac", "2",
            "-movflags", "+faststart",
            "-shortest",
            str(final_mp4),
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    info = probe_info(final_mp4)
    print("\nNOTICIERO IA LISTO:")
    print(json.dumps(info, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
