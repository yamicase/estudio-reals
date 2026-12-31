"""Video estilo canal de noticias de IA (28-29 dic 2026) con Charmander animado hablando frente a una pizarra con dibujos en tiza."""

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
RATE = "+14%"

SCRIPT_TEXT = (
    "Tres bombazos reales de Inteligencia Artificial que acaban de explotar entre ayer y hoy. "
    "Uno: hackearon un entorno de pruebas de Google en plena Navidad. "
    "Según The Guardian, atacantes usaron credenciales filtradas para robar copias del código de dos modelos futuros: "
    "Gemini cuatro Hydrogen y Gemini cuatro Carbon. "
    "Dos: los cinco líderes más poderosos de la IA fueron citados al Congreso de Estados Unidos para febrero. "
    "Sam Altman, Sundar Pichai, Mark Zuckerberg, Dario Amodei y Elon Musk tendrán que responder por seguridad, consumo eléctrico y regulación. "
    "Y tres: polémica con Anthropic. Investigadores detectaron un módulo en la app de escritorio de Claude que escaneaba datos del equipo; "
    "la empresa dijo que era una prueba contra granjas de bots y que ya lo desactivó. "
    "Así cierra el año la Inteligencia Artificial. Guarda este video y síguenos para noticias reales cada día."
)

BRAND_FIXES = {
    "yemena": "Gemini",
    "yemená": "Gemini",
    "gemeni": "Gemini",
    "gemini": "Gemini",
    "hydrogen": "Hydrogen",
    "hidrogen": "Hydrogen",
    "carbon": "Carbon",
    "carbón": "Carbon",
    "carbón.": "Carbon.",
    "openaid": "OpenAI",
    "openai": "OpenAI",
    "antropik": "Anthropic",
    "antropic": "Anthropic",
    "antropik.": "Anthropic.",
    "anthropic.": "Anthropic.",
    "claud": "Claude",
    "claude": "Claude",
    "altman,": "Altman,",
    "pichai,": "Pichai,",
    "zuckerberg,": "Zuckerberg,",
    "amodei": "Amodei",
    "musk": "Musk",
    "ia": "IA",
    "ia.": "IA.",
}

HIGHLIGHT_WORDS = {
    "bombazos", "navidad.", "google", "gemini", "hydrogen", "carbon.",
    "cinco", "congreso", "altman,", "musk", "polémica", "anthropic.",
    "claude", "bots", "reales", "guarda",
}


def clean_word(raw: str) -> str:
    txt = raw.strip()
    return BRAND_FIXES.get(txt.lower(), txt)


def detect_scene_starts(segments: list[dict], duration: float) -> list[float]:
    defaults = [0.0, duration * 0.11, duration * 0.36, duration * 0.64, duration * 0.87]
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
        (["uno:", "hackearon", "navidad"], 3.0),
        (["dos:", "cinco líderes", "congreso"], 14.0),
        (["tres:", "polémica", "anthropic", "antropik"], 28.0),
        (["así cierra", "guarda este", "noticias reales"], 42.0),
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


def generate_bgm(out_wav: Path, duration: float, cue_times: list[float]) -> None:
    sr = 44100
    total = int(sr * duration)
    frames = bytearray()
    for n in range(total):
        t = n / sr
        env = 1.0
        if t < 1.0:
            env = t / 1.0
        elif t > duration - 2.0:
            env = max(0.0, (duration - t) / 2.0)

        pulse = 0.72 + 0.28 * math.sin(2 * math.pi * 1.45 * t)
        pad = (
            0.20 * math.sin(2 * math.pi * 65.41 * t)
            + 0.14 * math.sin(2 * math.pi * 98.00 * t)
            + 0.10 * math.sin(2 * math.pi * 155.56 * t)
            + 0.07 * math.sin(2 * math.pi * 233.08 * t) * (0.5 + 0.5 * math.sin(2 * math.pi * 0.25 * t))
        ) * pulse * env * 0.22

        sfx = 0.0
        for ct in cue_times:
            if ct <= t < ct + 0.35:
                dt = t - ct
                sfx += 0.28 * (
                    math.sin(2 * math.pi * 540 * dt) + 0.5 * math.sin(2 * math.pi * 1080 * dt)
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


def build_charmander_html(
    words: list[dict],
    chunks: list[dict],
    starts: list[float],
    duration: float,
    out_html: Path,
) -> None:
    out_html.parent.mkdir(parents=True, exist_ok=True)
    words_json = json.dumps(words, ensure_ascii=False)
    chunks_json = json.dumps(chunks, ensure_ascii=False)
    highlights_json = json.dumps(sorted(HIGHLIGHT_WORDS), ensure_ascii=False)
    s0, s1, s2, s3, s4 = starts

    doc = f"""<!doctype html>
<html lang="es">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=1080, height=1920" />
  <title>Charmander Explica Noticias Reales de IA</title>
  <script src="https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"></script>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      margin: 0;
      background: #1a1625;
      font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
      color: #ffffff;
      overflow: hidden;
    }}
    #root {{
      position: relative;
      width: 1080px;
      height: 1920px;
      overflow: hidden;
      background: linear-gradient(180deg, #272235 0%, #1d192b 62%, #3a2618 62%, #291a10 100%);
    }}
    .clip {{ position: absolute; inset: 0; }}
    .wall-light {{
      position: absolute;
      top: -120px;
      left: 50%;
      transform: translateX(-50%);
      width: 960px;
      height: 620px;
      border-radius: 50%;
      background: radial-gradient(circle, rgba(255, 224, 150, 0.22) 0%, transparent 70%);
    }}
    .floor-plank {{
      position: absolute;
      left: 0;
      right: 0;
      top: 62%;
      height: 14px;
      background: #5c3a21;
      border-bottom: 4px solid #2b180b;
    }}

    /* Subtítulos limpios arriba */
    .caption-top {{
      position: absolute;
      top: 95px;
      left: 54px;
      right: 54px;
      min-height: 170px;
      display: flex;
      align-items: center;
      justify-content: center;
      text-align: center;
      z-index: 50;
    }}
    #caption-text {{
      font-size: 50px;
      line-height: 1.28;
      font-weight: 900;
      color: rgba(255, 255, 255, 0.48);
      display: flex;
      flex-wrap: wrap;
      justify-content: center;
      align-items: baseline;
      column-gap: 16px;
      row-gap: 8px;
      text-shadow: 0 4px 16px rgba(0,0,0,0.75);
    }}
    .cw {{ display: inline-block; position: relative; padding: 2px 6px; }}
    .cw.spoken {{ color: #ffffff; }}
    .cw.active {{ color: #fde047; }}
    .cw.active.key-box {{
      background: rgba(37, 99, 235, 0.35);
      border: 2.5px solid #60a5fa;
      border-radius: 6px;
      padding: 2px 12px;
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

    /* PIZARRA DE MADERA CON TEXTURA DE TIZA */
    .board-frame {{
      position: absolute;
      top: 300px;
      left: 56px;
      right: 56px;
      height: 830px;
      border-radius: 26px;
      background: linear-gradient(135deg, #9a6234 0%, #6e421f 55%, #8a562c 100%);
      padding: 24px;
      box-shadow: 0 32px 70px rgba(0, 0, 0, 0.65), inset 0 2px 4px rgba(255,255,255,0.25);
      z-index: 15;
    }}
    .board-surface {{
      position: relative;
      width: 100%;
      height: 100%;
      border-radius: 14px;
      background:
        radial-gradient(circle at 30% 30%, rgba(255,255,255,0.06) 0%, transparent 55%),
        radial-gradient(circle at 75% 70%, rgba(255,255,255,0.05) 0%, transparent 50%),
        linear-gradient(160deg, #1b3b2f 0%, #142d24 60%, #0f231c 100%);
      box-shadow: inset 0 10px 30px rgba(0,0,0,0.6);
      overflow: hidden;
    }}
    .board-tray {{
      position: absolute;
      bottom: -18px;
      left: 110px;
      right: 110px;
      height: 28px;
      border-radius: 8px;
      background: linear-gradient(180deg, #8b5528 0%, #5c3415 100%);
      box-shadow: 0 10px 20px rgba(0,0,0,0.5);
      display: flex;
      align-items: center;
      justify-content: flex-end;
      gap: 24px;
      padding-right: 40px;
    }}
    .chalk-piece {{ width: 56px; height: 12px; border-radius: 4px; background: #f8fafc; transform: translateY(-10px) rotate(-3deg); }}
    .chalk-yellow {{ width: 48px; height: 12px; border-radius: 4px; background: #fde047; transform: translateY(-10px) rotate(4deg); }}
    .eraser {{ width: 96px; height: 24px; border-radius: 6px; background: #475569; border-top: 8px solid #d97706; transform: translateY(-16px); }}

    .board-scene {{
      position: absolute;
      inset: 24px;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      opacity: 0;
    }}
    .chalk-font {{
      font-family: "Comic Sans MS", cursive, sans-serif;
      color: #f8fafc;
      text-shadow: 0 0 4px rgba(255,255,255,0.45);
    }}
    .chalk-title {{
      font-size: 54px;
      font-weight: 900;
      color: #fef08a;
      letter-spacing: 0.02em;
      text-align: center;
    }}
    .chalk-box {{
      padding: 18px 30px;
      border-radius: 18px;
      border: 4px dashed rgba(255, 255, 255, 0.78);
      background: rgba(255, 255, 255, 0.05);
      font-size: 34px;
      font-weight: 800;
    }}
    .source-chalk {{
      margin-top: 14px;
      font-size: 24px;
      font-weight: 700;
      color: rgba(226, 232, 240, 0.65);
      letter-spacing: 0.06em;
    }}

    /* CHARMANDER */
    #charmander-stage {{
      position: absolute;
      left: 140px;
      bottom: 85px;
      width: 680px;
      height: 760px;
      z-index: 30;
    }}
    .char-shadow {{
      position: absolute;
      bottom: 40px;
      left: 140px;
      width: 340px;
      height: 54px;
      border-radius: 50%;
      background: rgba(0, 0, 0, 0.45);
      filter: blur(10px);
    }}
  </style>
</head>
<body>
  <div
    id="root"
    data-composition-id="charmander-pizarra-ia-hoy"
    data-start="0"
    data-duration="{duration}"
    data-width="1080"
    data-height="1920"
    data-fps="30"
  >
    <div class="clip" data-start="0" data-duration="{duration}" data-track-index="0">
      <div class="wall-light"></div>
      <div class="floor-plank"></div>
    </div>

    <div class="clip" data-start="0" data-duration="{duration}" data-track-index="4">
      <div class="caption-top">
        <div id="caption-text"></div>
      </div>
    </div>

    <!-- PIZARRA ANIMADA CON NOTICIAS REALES DEL 28-29 DIC 2026 -->
    <div class="clip" data-start="0" data-duration="{duration}" data-track-index="1">
      <div class="board-frame">
        <div class="board-surface">
          <!-- ESCENA 0: Intro -->
          <section class="board-scene" id="bs-0">
            <div class="chalk-font chalk-title" style="font-size:78px;">IA • 29 DIC</div>
            <svg width="560" height="34" viewBox="0 0 560 34" style="margin:6px 0 26px;">
              <path id="chalk-ul-0" d="M 20 18 Q 280 4, 540 20" fill="none" stroke="#fde047" stroke-width="7" stroke-linecap="round" stroke-dasharray="600" stroke-dashoffset="600"/>
            </svg>
            <div style="display:flex;flex-direction:column;gap:20px;width:86%;">
              <div class="chalk-font chalk-box" id="b0-1" style="border-color:#fca5a5;color:#fecaca;">1. Hackeo a Google Gemini 4</div>
              <div class="chalk-font chalk-box" id="b0-2" style="border-color:#fde047;color:#fef08a;">2. 5 CEOs citados al Congreso</div>
              <div class="chalk-font chalk-box" id="b0-3" style="border-color:#fdba74;color:#ffedd5;">3. Polémica con Claude Desktop</div>
            </div>
          </section>

          <!-- ESCENA 1: Hackeo Google Gemini 4 Hydrogen & Carbon -->
          <section class="board-scene" id="bs-1">
            <div class="chalk-font chalk-title" style="color:#fca5a5;margin-bottom:14px;">1. HACKEO A GOOGLE EN NAVIDAD</div>
            <svg width="840" height="460" viewBox="0 0 840 460">
              <!-- Nube de pruebas Google -->
              <rect x="80" y="65" width="300" height="170" rx="26" fill="rgba(56,189,248,0.12)" stroke="#7dd3fc" stroke-width="6"/>
              <text x="230" y="135" text-anchor="middle" fill="#e0f2fe" font-size="34" font-weight="900" font-family="Comic Sans MS, cursive">CLOUD TEST</text>
              <text x="230" y="182" text-anchor="middle" fill="#bae6fd" font-size="28" font-weight="800" font-family="Comic Sans MS, cursive">GOOGLE</text>

              <!-- Candado rompiéndose -->
              <g id="c1-lock">
                <path d="M 400 130 L 400 100 A 26 26 0 0 1 452 100 L 452 130" fill="none" stroke="#f87171" stroke-width="8" stroke-linecap="round"/>
                <rect x="386" y="130" width="80" height="66" rx="12" fill="rgba(239,68,68,0.22)" stroke="#f87171" stroke-width="6"/>
                <text x="426" y="176" text-anchor="middle" fill="#fecaca" font-size="34" font-weight="900">✕</text>
              </g>

              <!-- Flecha de extracción de código -->
              <path id="c1-arrow" d="M 480 155 L 555 155" stroke="#fde047" stroke-width="8" stroke-dasharray="14 10" stroke-dashoffset="100"/>

              <!-- Modelos filtrados -->
              <g id="c1-files" opacity="0">
                <rect x="565" y="45" width="245" height="96" rx="18" fill="rgba(253,224,71,0.14)" stroke="#fde047" stroke-width="5"/>
                <text x="687" y="88" text-anchor="middle" fill="#fef08a" font-size="28" font-weight="900" font-family="Comic Sans MS, cursive">Gemini 4</text>
                <text x="687" y="122" text-anchor="middle" fill="#ffffff" font-size="28" font-weight="900" font-family="Comic Sans MS, cursive">Hydrogen</text>

                <rect x="565" y="170" width="245" height="96" rx="18" fill="rgba(253,224,71,0.14)" stroke="#fde047" stroke-width="5"/>
                <text x="687" y="213" text-anchor="middle" fill="#fef08a" font-size="28" font-weight="900" font-family="Comic Sans MS, cursive">Gemini 4</text>
                <text x="687" y="247" text-anchor="middle" fill="#ffffff" font-size="28" font-weight="900" font-family="Comic Sans MS, cursive">Carbon</text>
              </g>

              <text x="420" y="345" text-anchor="middle" fill="#fca5a5" font-size="32" font-weight="900" font-family="Comic Sans MS, cursive">Credenciales de empleado comprometidas</text>
              <text x="420" y="405" text-anchor="middle" fill="rgba(226,232,240,0.68)" font-size="24" font-weight="700" font-family="Comic Sans MS, cursive">Fuente: The Guardian (28–29 dic 2026)</text>
            </svg>
          </section>

          <!-- ESCENA 2: 5 CEOs citados al Congreso de EE. UU. -->
          <section class="board-scene" id="bs-2">
            <div class="chalk-font chalk-title" style="color:#fde047;margin-bottom:14px;">2. 5 CEOs AL CONGRESO (EE. UU.)</div>
            <svg width="840" height="460" viewBox="0 0 840 460">
              <!-- Cúpula del Capitolio en tiza -->
              <path id="c2-dome" d="M 330 135 Q 420 20, 510 135 Z" fill="none" stroke="#fef08a" stroke-width="6" stroke-dasharray="420" stroke-dashoffset="420"/>
              <line x1="270" y1="138" x2="570" y2="138" stroke="#fef08a" stroke-width="6" stroke-linecap="round"/>
              <text x="420" y="182" text-anchor="middle" fill="#fde68a" font-size="28" font-weight="900" font-family="Comic Sans MS, cursive">CITADOS PARA FEBRERO 2027</text>

              <!-- 5 tarjetas de CEOs -->
              <g id="ceo-1"><rect x="45" y="215" width="235" height="72" rx="16" fill="rgba(255,255,255,0.08)" stroke="#7dd3fc" stroke-width="4"/><text x="162" y="260" text-anchor="middle" fill="#e0f2fe" font-size="27" font-weight="900" font-family="Comic Sans MS, cursive">Sam Altman</text></g>
              <g id="ceo-2"><rect x="302" y="215" width="235" height="72" rx="16" fill="rgba(255,255,255,0.08)" stroke="#6ee7b7" stroke-width="4"/><text x="420" y="260" text-anchor="middle" fill="#d1fae5" font-size="27" font-weight="900" font-family="Comic Sans MS, cursive">Sundar Pichai</text></g>
              <g id="ceo-3"><rect x="560" y="215" width="235" height="72" rx="16" fill="rgba(255,255,255,0.08)" stroke="#c4b5fd" stroke-width="4"/><text x="677" y="260" text-anchor="middle" fill="#ede9fe" font-size="27" font-weight="900" font-family="Comic Sans MS, cursive">M. Zuckerberg</text></g>
              <g id="ceo-4"><rect x="165" y="308" width="245" height="72" rx="16" fill="rgba(255,255,255,0.08)" stroke="#fdba74" stroke-width="4"/><text x="287" y="353" text-anchor="middle" fill="#ffedd5" font-size="27" font-weight="900" font-family="Comic Sans MS, cursive">Dario Amodei</text></g>
              <g id="ceo-5"><rect x="435" y="308" width="245" height="72" rx="16" fill="rgba(255,255,255,0.08)" stroke="#fca5a5" stroke-width="4"/><text x="557" y="353" text-anchor="middle" fill="#fecaca" font-size="27" font-weight="900" font-family="Comic Sans MS, cursive">Elon Musk</text></g>

              <text x="420" y="428" text-anchor="middle" fill="rgba(226,232,240,0.68)" font-size="24" font-weight="700" font-family="Comic Sans MS, cursive">Fuente: The Guardian / House Energy &amp; Commerce</text>
            </svg>
          </section>

          <!-- ESCENA 3: Polémica Claude Desktop -->
          <section class="board-scene" id="bs-3">
            <div class="chalk-font chalk-title" style="color:#fdba74;margin-bottom:16px;">3. POLÉMICA CLAUDE DESKTOP</div>
            <svg width="840" height="460" viewBox="0 0 840 460">
              <!-- Laptop en tiza -->
              <rect x="190" y="55" width="460" height="250" rx="22" fill="rgba(251,146,60,0.1)" stroke="#fdba74" stroke-width="6"/>
              <line x1="130" y1="305" x2="710" y2="305" stroke="#fdba74" stroke-width="10" stroke-linecap="round"/>
              <text x="420" y="135" text-anchor="middle" fill="#ffedd5" font-size="34" font-weight="900" font-family="Comic Sans MS, cursive">CLAUDE DESKTOP</text>
              <text x="420" y="190" text-anchor="middle" fill="#fca5a5" font-size="30" font-weight="800" font-family="Comic Sans MS, cursive">Módulo escaneando hardware</text>

              <!-- Lupa animada escaneando -->
              <g id="c3-lens">
                <circle cx="290" cy="180" r="46" fill="rgba(253,224,71,0.15)" stroke="#fde047" stroke-width="7"/>
                <line x1="323" y1="213" x2="362" y2="252" stroke="#fde047" stroke-width="9" stroke-linecap="round"/>
              </g>

              <!-- Badge respuesta Anthropic -->
              <g id="c3-off" opacity="0">
                <rect x="215" y="222" width="410" height="62" rx="14" fill="rgba(34,197,94,0.22)" stroke="#4ade80" stroke-width="4"/>
                <text x="420" y="263" text-anchor="middle" fill="#dcfce7" font-size="28" font-weight="900" font-family="Comic Sans MS, cursive">Anthropic: "Era anti-bots · Ya apagado"</text>
              </g>

              <text x="420" y="395" text-anchor="middle" fill="rgba(226,232,240,0.68)" font-size="24" font-weight="700" font-family="Comic Sans MS, cursive">Reportado por investigadores de seguridad (dic 2026)</text>
            </svg>
          </section>

          <!-- ESCENA 4: Resumen final -->
          <section class="board-scene" id="bs-4">
            <div class="chalk-font chalk-title" style="font-size:60px;margin-bottom:24px;">ASÍ CIERRA LA IA ✓</div>
            <div style="display:flex;flex-direction:column;gap:22px;width:86%;text-align:left;">
              <div class="chalk-font chalk-box" style="border-color:#fca5a5;">✓ Hackeo a modelos Gemini 4</div>
              <div class="chalk-font chalk-box" style="border-color:#fde047;">✓ 5 CEOs citados al Congreso</div>
              <div class="chalk-font chalk-box" style="border-color:#fdba74;">✓ Escáner desactivado en Claude</div>
            </div>
            <div class="chalk-font" id="chalk-save" style="margin-top:34px;font-size:46px;font-weight:900;color:#fde047;">★ ¡GUARDA Y SÍGUENOS! ★</div>
          </section>
        </div>
        <div class="board-tray">
          <div class="chalk-piece"></div>
          <div class="chalk-yellow"></div>
          <div class="eraser"></div>
        </div>
      </div>
    </div>

    <!-- PERSONAJE CHARMANDER ANIMADO -->
    <div class="clip" data-start="0" data-duration="{duration}" data-track-index="3">
      <div id="charmander-stage">
        <div class="char-shadow"></div>
        <svg id="charmander-svg" width="660" height="720" viewBox="0 0 520 560" style="overflow:visible;">
          <g id="char-body-group">
            <g id="char-tail" style="transform-origin: 210px 410px;">
              <path d="M 205 420 Q 95 435, 72 340 Q 64 300, 90 278 Q 108 320, 138 355 Q 170 385, 220 385 Z" fill="#f97316" stroke="#7c2d12" stroke-width="6" stroke-linejoin="round"/>
              <g id="tail-flame" style="transform-origin: 82px 275px;">
                <path d="M 82 285 C 40 250, 48 190, 84 155 C 102 195, 128 205, 118 250 C 112 272, 98 286, 82 285 Z" fill="#ef4444" stroke="#991b1b" stroke-width="4"/>
                <path d="M 84 278 C 58 252, 66 212, 86 188 C 98 216, 112 224, 105 256 C 100 272, 92 278, 84 278 Z" fill="#fb923c"/>
                <path d="M 85 272 C 70 255, 75 232, 87 218 C 95 235, 102 242, 96 260 Z" fill="#fef08a"/>
              </g>
            </g>

            <ellipse cx="225" cy="488" rx="46" ry="34" fill="#f97316" stroke="#7c2d12" stroke-width="6"/>
            <ellipse cx="345" cy="488" rx="46" ry="34" fill="#f97316" stroke="#7c2d12" stroke-width="6"/>
            <polygon points="195,508 205,524 215,508" fill="#ffffff" stroke="#7c2d12" stroke-width="3"/>
            <polygon points="220,510 230,526 240,510" fill="#ffffff" stroke="#7c2d12" stroke-width="3"/>
            <polygon points="325,510 335,526 345,510" fill="#ffffff" stroke="#7c2d12" stroke-width="3"/>
            <polygon points="350,508 360,524 370,508" fill="#ffffff" stroke="#7c2d12" stroke-width="3"/>

            <ellipse cx="285" cy="378" rx="102" ry="118" fill="#f97316" stroke="#7c2d12" stroke-width="6"/>
            <ellipse cx="294" cy="392" rx="70" ry="88" fill="#fef08a" stroke="#d97706" stroke-width="3"/>

            <path d="M 192 330 Q 150 355, 170 398 Q 192 412, 215 385" fill="#f97316" stroke="#7c2d12" stroke-width="6" stroke-linecap="round"/>

            <g id="char-arm-pointer" style="transform-origin: 360px 330px;">
              <line x1="395" y1="295" x2="535" y2="105" stroke="#d97706" stroke-width="11" stroke-linecap="round"/>
              <circle cx="535" cy="105" r="9" fill="#ef4444"/>
              <path d="M 355 322 Q 405 305, 412 282 Q 418 265, 392 268 Q 365 278, 345 305" fill="#f97316" stroke="#7c2d12" stroke-width="6" stroke-linejoin="round"/>
            </g>

            <g id="char-head" style="transform-origin: 285px 255px;">
              <path d="M 190 215 C 182 130, 232 95, 288 95 C 348 95, 394 138, 396 205 C 398 258, 355 292, 290 292 C 228 292, 195 262, 190 215 Z" fill="#f97316" stroke="#7c2d12" stroke-width="6"/>
              <ellipse cx="222" cy="235" rx="18" ry="10" fill="#fb923c" opacity="0.7"/>
              <ellipse cx="362" cy="235" rx="18" ry="10" fill="#fb923c" opacity="0.7"/>

              <g id="char-eyes" style="transform-origin: 295px 190px;">
                <ellipse cx="248" cy="190" rx="22" ry="32" fill="#0f766e" stroke="#0f172a" stroke-width="4"/>
                <ellipse cx="252" cy="192" rx="13" ry="21" fill="#0f172a"/>
                <circle cx="244" cy="177" r="8" fill="#ffffff"/>
                <circle cx="256" cy="204" r="4" fill="#ffffff"/>
                <ellipse cx="340" cy="190" rx="22" ry="32" fill="#0f766e" stroke="#0f172a" stroke-width="4"/>
                <ellipse cx="336" cy="192" rx="13" ry="21" fill="#0f172a"/>
                <circle cx="332" cy="177" r="8" fill="#ffffff"/>
                <circle cx="344" cy="204" r="4" fill="#ffffff"/>
              </g>

              <circle cx="282" cy="216" r="3.5" fill="#7c2d12"/>
              <circle cx="308" cy="216" r="3.5" fill="#7c2d12"/>

              <path id="mouth-closed" d="M 248 242 Q 295 266, 342 242" fill="none" stroke="#7c2d12" stroke-width="6" stroke-linecap="round"/>

              <g id="mouth-mid" opacity="0">
                <path d="M 250 238 Q 295 246, 340 238 Q 332 272, 295 274 Q 258 272, 250 238 Z" fill="#991b1b" stroke="#7c2d12" stroke-width="5"/>
                <polygon points="262,240 270,252 276,241" fill="#ffffff"/>
                <polygon points="328,240 320,252 314,241" fill="#ffffff"/>
                <ellipse cx="295" cy="264" rx="24" ry="8" fill="#fb7185"/>
              </g>

              <g id="mouth-open" opacity="0">
                <path d="M 246 236 Q 295 244, 344 236 Q 336 286, 295 288 Q 254 286, 246 236 Z" fill="#991b1b" stroke="#7c2d12" stroke-width="5"/>
                <polygon points="258,238 267,253 274,239" fill="#ffffff"/>
                <polygon points="332,238 323,253 316,239" fill="#ffffff"/>
                <ellipse cx="295" cy="274" rx="28" ry="11" fill="#fb7185"/>
              </g>
            </g>
          </g>
        </svg>
      </div>
    </div>
  </div>

  <script>
    const WORDS = {words_json};
    const CAPTION_CHUNKS = {chunks_json};
    const HIGHLIGHTS = new Set({highlights_json});
    const captionEl = document.getElementById("caption-text");
    const mClosed = document.getElementById("mouth-closed");
    const mMid = document.getElementById("mouth-mid");
    const mOpen = document.getElementById("mouth-open");

    function renderCaption(chunkIndex, activeWordIdx) {{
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
            if (HIGHLIGHTS.has(clean)) cls += " key-box";
          }}
          return `<span class="${{cls}}">${{w.word}}</span>`;
        }})
        .join("");
    }}

    window.__timelines = window.__timelines || {{}};
    const tl = gsap.timeline({{ paused: true }});

    tl.to("#char-body-group", {{ y: -12, duration: 0.9, repeat: 66, yoyo: true, ease: "sine.inOut" }}, 0);
    tl.to("#char-head", {{ rotation: 3.5, duration: 1.4, repeat: 42, yoyo: true, ease: "sine.inOut" }}, 0);
    tl.to("#char-tail", {{ rotation: 8, duration: 0.7, repeat: 85, yoyo: true, ease: "sine.inOut" }}, 0);
    tl.to("#tail-flame", {{ scaleY: 1.18, scaleX: 0.92, rotation: -6, duration: 0.22, repeat: 270, yoyo: true, ease: "sine.inOut" }}, 0);
    tl.to("#char-arm-pointer", {{ rotation: -12, duration: 1.1, repeat: 54, yoyo: true, ease: "sine.inOut" }}, 0);

    for (let t = 2.4; t < {duration}; t += 3.2) {{
      tl.to("#char-eyes", {{ scaleY: 0.08, duration: 0.08, ease: "power1.in" }}, t);
      tl.to("#char-eyes", {{ scaleY: 1, duration: 0.1, ease: "power1.out" }}, t + 0.09);
    }}

    function showBoardScene(sel, start, end) {{
      tl.fromTo(sel, {{ opacity: 0, scale: 0.95 }}, {{ opacity: 1, scale: 1, duration: 0.45, ease: "power2.out" }}, start);
      if (end < {duration} - 0.1) {{
        tl.to(sel, {{ opacity: 0, duration: 0.3, ease: "power2.in" }}, end - 0.25);
      }}
    }}

    showBoardScene("#bs-0", {s0}, {s1});
    showBoardScene("#bs-1", {s1}, {s2});
    showBoardScene("#bs-2", {s2}, {s3});
    showBoardScene("#bs-3", {s3}, {s4});
    showBoardScene("#bs-4", {s4}, {duration});

    // Escena 0
    tl.to("#chalk-ul-0", {{ strokeDashoffset: 0, duration: 0.8, ease: "power2.out" }}, 0.2);
    tl.fromTo(["#b0-1", "#b0-2", "#b0-3"], {{ x: -40, opacity: 0 }}, {{ x: 0, opacity: 1, duration: 0.45, stagger: 0.3, ease: "back.out(1.4)" }}, 0.9);

    // Escena 1: candado sacudiéndose + extracción de Gemini 4 Hydrogen & Carbon
    tl.to("#c1-lock", {{ rotation: 8, duration: 0.14, repeat: 8, yoyo: true, transformOrigin: "center center" }}, {s1 + 0.5:.2f});
    tl.to("#c1-arrow", {{ strokeDashoffset: 0, duration: 0.8 }}, {s1 + 1.4:.2f});
    tl.fromTo("#c1-files", {{ x: -24, opacity: 0 }}, {{ x: 0, opacity: 1, duration: 0.6, ease: "back.out(1.5)" }}, {s1 + 2.0:.2f});

    // Escena 2: cúpula del Capitolio + los 5 CEOs apareciendo uno por uno
    tl.to("#c2-dome", {{ strokeDashoffset: 0, duration: 1.0, ease: "power2.out" }}, {s2 + 0.2:.2f});
    tl.fromTo(["#ceo-1", "#ceo-2", "#ceo-3", "#ceo-4", "#ceo-5"], {{ y: 24, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.4, stagger: 0.45, ease: "back.out(1.4)" }}, {s2 + 1.2:.2f});

    // Escena 3: lupa escaneando + cartel "Ya apagado"
    tl.to("#c3-lens", {{ x: 240, duration: 1.6, repeat: 2, yoyo: true, ease: "sine.inOut" }}, {s3 + 0.4:.2f});
    tl.fromTo("#c3-off", {{ scale: 0.85, opacity: 0 }}, {{ scale: 1, opacity: 1, duration: 0.5, ease: "back.out(1.6)" }}, {s3 + 4.2:.2f});

    // Escena 4
    tl.to("#chalk-save", {{ scale: 1.08, duration: 0.55, repeat: 10, yoyo: true, ease: "sine.inOut" }}, {s4 + 0.5:.2f});

    const state = {{ t: 0 }};
    tl.to(state, {{
      t: {duration},
      duration: {duration},
      ease: "none",
      onUpdate: () => {{
        const now = state.t;

        let speaking = false;
        for (let i = 0; i < WORDS.length; i++) {{
          if (now >= WORDS[i].start - 0.02 && now <= WORDS[i].end + 0.03) {{
            speaking = true;
            break;
          }}
        }}
        if (!speaking) {{
          mClosed.setAttribute("opacity", "1");
          mMid.setAttribute("opacity", "0");
          mOpen.setAttribute("opacity", "0");
        }} else {{
          const phase = Math.floor(now * 11) % 3;
          mClosed.setAttribute("opacity", phase === 0 ? "1" : "0");
          mMid.setAttribute("opacity", phase === 1 ? "1" : "0");
          mOpen.setAttribute("opacity", phase === 2 ? "1" : "0");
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
        renderCaption(foundChunk, foundWord);
      }}
    }}, 0);

    window.__timelines["charmander-pizarra-ia-hoy"] = tl;
  </script>
</body>
</html>
"""
    out_html.write_text(doc, encoding="utf-8")


def main() -> None:
    base = "charmander_ia_29dic"
    audio_voice = Path("assets/audio") / f"{base}.mp3"
    bgm_wav = Path("assets/audio") / f"bgm_{base}.wav"
    subs_dir = Path("assets/subtitulos")
    comp_html = Path("compositions") / f"{base}.html"
    raw_mp4 = Path("assets") / f"{base}_sin_audio.mp4"
    final_mp4 = Path("exportados/charmander_pizarra_ia_hoy.mp4")

    print(f"1/5 Generando locución con noticias del 28-29 dic ({VOICE})...")
    asyncio.run(synthesize(SCRIPT_TEXT, audio_voice, VOICE, RATE, "+0Hz", save_subtitles=True))
    audio_dur = probe_info(audio_voice)["duration"]
    duration = round(math.ceil(audio_dur * 10) / 10 + 0.2, 1)
    print(f"    Audio listo: {audio_dur:.2f}s (video: {duration}s)")

    print("2/5 Transcribiendo con Whisper (base)...")
    w_res = transcribe_file(audio_voice, subs_dir, model_size="base", language="es")
    w_data = json.loads(Path(w_res["json"]).read_text(encoding="utf-8"))
    words = [
        {"word": clean_word(w["word"]), "start": float(w["start"]), "end": float(w["end"])}
        for w in w_data.get("words", [])
        if w["word"].strip()
    ]
    starts = detect_scene_starts(w_data.get("segments", []), duration)
    chunks = group_caption_chunks(words, chunk_size=4)
    print(f"    Escenas: {starts} | {len(words)} palabras")

    print("3/5 Construyendo composición limpia (sin badges) con pizarra animada...")
    build_charmander_html(words, chunks, starts, duration, comp_html)

    print("4/5 Generando música + SFX y renderizando con HyperFrames...")
    generate_bgm(bgm_wav, duration, starts[1:])
    env = build_env_with_ffmpeg()
    subprocess.run(
        ["npx.cmd", "hyperframes", "render", "-c", str(comp_html), "-o", str(raw_mp4), "--fps", "30"],
        check=True,
        env=env,
    )

    print("5/5 Mezclando video + voz + música con FFmpeg...")
    ffmpeg = get_ffmpeg_path()
    final_mp4.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            ffmpeg, "-y",
            "-i", str(raw_mp4),
            "-i", str(audio_voice),
            "-i", str(bgm_wav),
            "-filter_complex",
            "[1:a]volume=1.05[v];[2:a]volume=0.8[b];[v][b]amix=inputs=2:duration=first:dropout_transition=1[aout]",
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
    print("\nVIDEO FINAL ACTUALIZADO:")
    print(json.dumps(info, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
