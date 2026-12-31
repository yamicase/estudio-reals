"""Sketch animado de comedia (estilo @daybi.go): 2 voces Edge TTS, cortes rápidos plano/contraplano y 3 pantallas UI graciosas."""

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
from tts import synthesize

HUMAN_VOICE = "es-PE-AlexNeural"
BOT_VOICE = "es-ES-AlvaroNeural"

# (id, speaker, text, visual_shot, pause_after, sfx_at_start)
LINES = [
    ("l01", "human", "Oye... ¿por qué te pusiste gafas de sol?", "bot_cool", 0.25, None),
    ("l02", "bot", "Porque acabo de conseguirte un aumento.", "bot_cool", 0.25, None),
    ("l03", "human", "¿En serio? ¿Cómo?", "human_happy", 0.20, None),
    ("l04", "bot", "Le mandé un correo a tu jefe.", "screen_email", 0.85, "send"),
    ("l05", "human", "¡¿Qué hiciste?! ¡Me van a despedir!", "human_panic", 0.22, None),
    ("l06", "bot", "Tranquilo. Ya respondió.", "bot_calm", 0.22, None),
    ("l07", "bot", "Te ofreció el doble.", "screen_reply", 0.90, "ding"),
    ("l08", "human", "¡Eres un genio! ¿Y qué me cobras?", "human_happy", 0.25, None),
    ("l09", "bot", "Nada. Solo el cincuenta por ciento.", "bot_calm", 0.25, None),
    ("l10", "human", "¿De mi sueldo?", "human_panic", 0.28, None),
    ("l11", "bot", "No. De tu vida. Firma aquí.", "screen_contract", 1.15, "stamp"),
]


def run_ffmpeg(args: list[str]) -> None:
    ffmpeg = get_ffmpeg_path()
    subprocess.run([ffmpeg, "-y", *args], check=True, capture_output=True, text=True)


def to_wav_44k(src: Path, dst: Path) -> None:
    run_ffmpeg(["-i", str(src), "-ar", "44100", "-ac", "2", "-c:a", "pcm_s16le", str(dst)])


def make_silence_wav(dst: Path, duration: float) -> None:
    run_ffmpeg(["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", f"{duration:.3f}", str(dst)])


def concat_wavs(wavs: list[Path], out_wav: Path) -> None:
    lst = out_wav.with_suffix(".concat.txt")
    lst.write_text("\n".join(f"file '{w.resolve().as_posix()}'" for w in wavs), encoding="utf-8")
    run_ffmpeg(["-f", "concat", "-safe", "0", "-i", str(lst), "-c:a", "pcm_s16le", str(out_wav)])


def generate_ambient_and_sfx(out_wav: Path, duration: float, sfx_events: list[tuple[float, str]]) -> None:
    """Genera ambiente nocturno lo-fi sutil + sonidos de notificación/sello en cada pantalla UI."""
    sr = 44100
    total = int(sr * duration)
    frames = bytearray()
    for n in range(total):
        t = n / sr
        env = min(1.0, t / 0.8) * min(1.0, max(0.0, (duration - t) / 1.2))
        # Ambiente nocturno cálido y muy suave (para no tapar las voces)
        pad = (
            0.16 * math.sin(2 * math.pi * 82.41 * t)
            + 0.11 * math.sin(2 * math.pi * 123.47 * t)
            + 0.08 * math.sin(2 * math.pi * 196.00 * t)
        ) * (0.78 + 0.22 * math.sin(2 * math.pi * 0.6 * t)) * env * 0.16

        sfx = 0.0
        for st, kind in sfx_events:
            if st <= t < st + 0.45:
                dt = t - st
                if kind == "send":
                    # Whoosh/pop de correo enviado
                    freq = 480 + 900 * dt
                    sfx += 0.35 * math.sin(2 * math.pi * freq * dt) * math.exp(-16 * dt)
                elif kind == "ding":
                    # Notificación de respuesta positiva (dos tonos)
                    if dt < 0.12:
                        sfx += 0.35 * math.sin(2 * math.pi * 880 * dt) * math.exp(-14 * dt)
                    else:
                        dt2 = dt - 0.12
                        sfx += 0.38 * math.sin(2 * math.pi * 1318.5 * dt2) * math.exp(-10 * dt2)
                elif kind == "stamp":
                    # Golpe cómico de sello / contrato
                    sfx += 0.45 * math.sin(2 * math.pi * 180 * dt) * math.exp(-22 * dt)
                    sfx += 0.25 * math.sin(2 * math.pi * 620 * dt) * math.exp(-28 * dt)

        val = pad + sfx
        sample = max(-32767, min(32767, int(val * 32767)))
        frames.extend(struct.pack("<hh", sample, sample))

    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(bytes(frames))


def compute_frame_mouth_levels(wav_path: Path, fps: int = 30) -> list[int]:
    """Calcula el nivel de apertura de boca (0=cerrada, 1=media, 2=abierta) para cada frame exacto según el volumen real del WAV."""
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        nch = wf.getnchannels()
        raw = wf.readframes(wf.getnframes())

    total_samples = len(raw) // (2 * nch)
    samples = struct.unpack(f"<{total_samples * nch}h", raw)
    # Mono downmix absoluto
    mono = [abs(samples[i]) for i in range(0, len(samples), nch)]

    spf = sr / fps
    num_frames = int(math.ceil(total_samples / spf))
    rms_vals: list[float] = []
    for f in range(num_frames):
        s0 = int(f * spf)
        s1 = min(total_samples, int((f + 1) * spf))
        if s1 <= s0:
            rms_vals.append(0.0)
            continue
        seg = mono[s0:s1]
        rms = math.sqrt(sum(v * v for v in seg) / len(seg))
        rms_vals.append(rms)

    peak = max(rms_vals) if rms_vals else 1.0
    if peak < 1.0:
        peak = 1.0

    levels: list[int] = []
    for r in rms_vals:
        norm = r / peak
        if norm < 0.06:
            levels.append(0)
        elif norm < 0.24:
            levels.append(1)
        else:
            levels.append(2)
    return levels


def build_sketch_html(timeline: list[dict], mouth_levels: list[int], duration: float, out_html: Path) -> None:
    out_html.parent.mkdir(parents=True, exist_ok=True)
    tl_json = json.dumps(timeline, ensure_ascii=False)
    mouth_json = json.dumps(mouth_levels)

    # Luces de edificios nocturnos (estilo ventana de ciudad como @daybi.go)
    city_windows = []
    for i in range(28):
        x = 60 + (i * 113) % 940
        y = 140 + (i * 89) % 520
        w = 22 if i % 3 else 36
        h = 16
        op = 0.35 + (i % 4) * 0.18
        city_windows.append(
            f'<div class="win-light" style="left:{x}px;top:{y}px;width:{w}px;height:{h}px;opacity:{op:.2f};"></div>'
        )
    city_markup = "\n        ".join(city_windows)

    doc = f"""<!doctype html>
<html lang="es">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=1080, height=1920" />
  <title>Sketch IA — Correo al Jefe</title>
  <script src="https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"></script>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      margin: 0;
      background: #080d1a;
      font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
      color: #ffffff;
      overflow: hidden;
    }}
    #root {{
      position: relative;
      width: 1080px;
      height: 1920px;
      overflow: hidden;
      background: linear-gradient(180deg, #0b1530 0%, #091024 58%, #16141f 58%, #0e0c14 100%);
    }}
    .clip {{ position: absolute; inset: 0; }}

    /* Ventana nocturna con luces de ciudad estilo @daybi.go */
    .night-sky {{ position: absolute; inset: 0; }}
    .win-light {{
      position: absolute;
      border-radius: 3px;
      background: #fef08a;
      box-shadow: 0 0 18px rgba(254, 240, 138, 0.55);
    }}
    .window-frame {{
      position: absolute;
      inset: 0;
      border: 24px solid #090c14;
      pointer-events: none;
    }}
    .desk-glow {{
      position: absolute;
      bottom: 0;
      left: 0;
      right: 0;
      height: 620px;
      background: radial-gradient(circle at 50% 20%, rgba(56, 189, 248, 0.16) 0%, transparent 65%);
    }}

    /* Subtítulo limpio y minimalista (idéntico al estilo limpio de @daybi.go) */
    .sub-wrap {{
      position: absolute;
      top: 520px;
      left: 70px;
      right: 70px;
      display: flex;
      justify-content: center;
      text-align: center;
      z-index: 60;
    }}
    #sub-text {{
      display: inline-block;
      padding: 14px 28px;
      border-radius: 14px;
      background: rgba(5, 8, 18, 0.58);
      font-size: 46px;
      line-height: 1.25;
      font-weight: 800;
      color: #ffffff;
      text-shadow: 0 3px 12px rgba(0, 0, 0, 0.9);
      max-width: 920px;
    }}

    /* Planos de cámara */
    .shot {{
      position: absolute;
      inset: 0;
      display: flex;
      align-items: center;
      justify-content: center;
      opacity: 0;
      z-index: 25;
    }}

    /* Monitor + Tarjetas UI estilo macOS/Browser como @daybi.go */
    .monitor-bg {{
      width: 930px;
      border-radius: 30px;
      background: #131722;
      border: 5px solid #2b3347;
      box-shadow: 0 40px 100px rgba(0, 0, 0, 0.8), 0 0 80px rgba(56, 189, 248, 0.18);
      overflow: hidden;
      margin-top: 140px;
    }}
    .browser-tabs {{
      padding: 16px 24px;
      background: #0d1018;
      display: flex;
      gap: 14px;
      border-bottom: 1px solid rgba(255,255,255,0.08);
    }}
    .b-tab {{
      padding: 8px 20px;
      border-radius: 10px;
      background: #1b2232;
      font-size: 22px;
      font-weight: 700;
      color: #94a3b8;
    }}
    .b-tab.active {{
      background: #283248;
      color: #ffffff;
    }}
    .ui-card {{
      margin: 34px;
      padding: 40px 42px;
      border-radius: 24px;
      background: #f8fafc;
      color: #0f172a;
      box-shadow: 0 24px 60px rgba(0, 0, 0, 0.45);
      display: flex;
      flex-direction: column;
      gap: 22px;
    }}
    .ui-kicker {{
      font-size: 24px;
      font-weight: 900;
      letter-spacing: 0.1em;
      text-transform: uppercase;
      color: #64748b;
    }}
    .ui-title {{
      font-size: 46px;
      font-weight: 900;
      color: #0f172a;
      line-height: 1.12;
    }}
    .ui-row {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-size: 32px;
      font-weight: 700;
      padding: 12px 0;
      border-bottom: 1.5px solid #e2e8f0;
    }}
    .ui-body {{
      font-size: 32px;
      line-height: 1.38;
      color: #334155;
      font-weight: 600;
      background: #f1f5f9;
      padding: 24px;
      border-radius: 16px;
      border-left: 6px solid #ef4444;
    }}
    .stamp-green {{
      display: inline-block;
      align-self: flex-end;
      padding: 10px 26px;
      border: 4px solid #16a34a;
      border-radius: 10px;
      color: #16a34a;
      font-size: 30px;
      font-weight: 900;
      letter-spacing: 0.08em;
      transform: rotate(-6deg);
    }}
    .ui-footer {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding-top: 10px;
      font-size: 26px;
      font-weight: 800;
      color: #475569;
    }}
    .checkbox-row {{
      display: flex;
      align-items: center;
      gap: 18px;
      padding: 18px 22px;
      border-radius: 14px;
      background: #fef2f2;
      border: 2px solid #fca5a5;
      font-size: 32px;
      font-weight: 900;
      color: #b91c1c;
    }}
    .chk-box {{
      width: 40px;
      height: 40px;
      border-radius: 8px;
      background: #ef4444;
      color: #ffffff;
      display: grid;
      place-items: center;
      font-size: 28px;
      font-weight: 900;
    }}
  </style>
</head>
<body>
  <div
    id="root"
    data-composition-id="sketch-ia-jefe"
    data-start="0"
    data-duration="{duration}"
    data-width="1080"
    data-height="1920"
    data-fps="30"
  >
    <!-- Fondo nocturno con luces de ciudad -->
    <div class="clip" data-start="0" data-duration="{duration}" data-track-index="0">
      <div class="night-sky">
        {city_markup}
      </div>
      <div class="desk-glow"></div>
    </div>

    <!-- PLANO A: ROBOT IA (estilo cubo low-poly con traje, corbata roja y gafas opcionales) -->
    <div class="clip" data-start="0" data-duration="{duration}" data-track-index="1">
      <section class="shot" id="shot-bot">
        <svg width="780" height="1050" viewBox="0 0 540 720" style="margin-top:260px;">
          <g id="bot-group">
            <!-- Antena brillante arriba -->
            <line x1="270" y1="88" x2="270" y2="145" stroke="#94a3b8" stroke-width="10"/>
            <circle id="bot-bulb" cx="270" cy="76" r="20" fill="#fde047" style="filter:drop-shadow(0 0 20px #fde047);"/>

            <!-- Cuerpo traje oscuro + corbata roja -->
            <rect x="135" y="395" width="270" height="270" rx="22" fill="#1e293b" stroke="#0f172a" stroke-width="8"/>
            <!-- Brazos -->
            <rect x="65" y="410" width="66" height="210" rx="20" fill="#1e293b" stroke="#0f172a" stroke-width="8"/>
            <rect x="409" y="410" width="66" height="210" rx="20" fill="#1e293b" stroke="#0f172a" stroke-width="8"/>
            <!-- Camisa blanca en V -->
            <polygon points="215,395 270,515 325,395" fill="#f8fafc"/>
            <!-- Corbata roja -->
            <polygon points="256,410 284,410 292,580 270,612 248,580" fill="#dc2626"/>
            <polygon points="250,396 290,396 280,420 260,420" fill="#b91c1c"/>

            <!-- Cabeza cúbica metálica -->
            <rect x="110" y="140" width="320" height="245" rx="28" fill="#64748b" stroke="#1e293b" stroke-width="10"/>
            <!-- Orejas / auriculares laterales -->
            <rect x="78" y="218" width="34" height="86" rx="12" fill="#334155" stroke="#0f172a" stroke-width="6"/>
            <rect x="428" y="218" width="34" height="86" rx="12" fill="#334155" stroke="#0f172a" stroke-width="6"/>
            <!-- Visor oscuro -->
            <rect x="142" y="172" width="256" height="180" rx="18" fill="#090d16"/>

            <!-- Ojos LED brillantes -->
            <g id="bot-eyes">
              <rect x="188" y="216" width="44" height="58" rx="10" fill="#ffffff" style="filter:drop-shadow(0 0 16px #38bdf8);"/>
              <rect x="308" y="216" width="44" height="58" rx="10" fill="#ffffff" style="filter:drop-shadow(0 0 16px #38bdf8);"/>
            </g>

            <!-- Gafas de sol (visibles al inicio!) -->
            <g id="bot-shades" opacity="0">
              <rect x="158" y="206" width="102" height="68" rx="12" fill="#020617" stroke="#f8fafc" stroke-width="5"/>
              <rect x="280" y="206" width="102" height="68" rx="12" fill="#020617" stroke="#f8fafc" stroke-width="5"/>
              <line x1="260" y1="226" x2="280" y2="226" stroke="#f8fafc" stroke-width="6"/>
              <line x1="172" y1="222" x2="205" y2="222" stroke="#38bdf8" stroke-width="5" opacity="0.8"/>
              <line x1="294" y1="222" x2="327" y2="222" stroke="#38bdf8" stroke-width="5" opacity="0.8"/>
            </g>

            <!-- Boca LED animada (3 niveles sincronizados al audio real) -->
            <rect id="bot-mouth-0" x="242" y="308" width="56" height="10" rx="5" fill="#ffffff"/>
            <rect id="bot-mouth-1" x="234" y="300" width="72" height="24" rx="8" fill="#ffffff" opacity="0" style="filter:drop-shadow(0 0 12px #38bdf8);"/>
            <rect id="bot-mouth-2" x="224" y="290" width="92" height="44" rx="12" fill="#ffffff" opacity="0" style="filter:drop-shadow(0 0 16px #38bdf8);"/>
          </g>
        </svg>
      </section>

      <!-- PLANO B: HUMANO (estilo low-poly con lentes y sudadera mostaza como @daybi.go) -->
      <section class="shot" id="shot-human">
        <svg width="820" height="1060" viewBox="0 0 540 720" style="margin-top:240px;">
          <g id="human-group">
            <!-- Sudadera mostaza -->
            <path d="M 95 450 Q 270 390, 445 450 L 475 700 L 65 700 Z" fill="#ca8a04" stroke="#713f12" stroke-width="8"/>
            <!-- Cordones de sudadera -->
            <line x1="225" y1="470" x2="225" y2="575" stroke="#fef9c3" stroke-width="10" stroke-linecap="round"/>
            <line x1="315" y1="470" x2="315" y2="575" stroke="#fef9c3" stroke-width="10" stroke-linecap="round"/>

            <!-- Cabeza low-poly facetada -->
            <polygon points="140,180 270,120 400,180 422,315 360,425 180,425 118,315" fill="#e2b49a" stroke="#7c4a32" stroke-width="7" stroke-linejoin="round"/>
            <!-- Sombra low-poly derecha -->
            <polygon points="270,120 400,180 422,315 360,425 270,425" fill="#cfa085" opacity="0.55"/>

            <!-- Cabello oscuro puntiagudo -->
            <polygon points="118,245 115,155 170,115 215,132 270,88 325,130 385,112 426,162 420,240 375,190 270,178 165,190" fill="#111827" stroke="#030712" stroke-width="6" stroke-linejoin="round"/>

            <!-- Lentes grandes celestes/grises -->
            <rect x="135" y="242" width="118" height="92" rx="14" fill="rgba(186,230,253,0.22)" stroke="#94a3b8" stroke-width="12"/>
            <rect x="287" y="242" width="118" height="92" rx="14" fill="rgba(186,230,253,0.22)" stroke="#94a3b8" stroke-width="12"/>
            <line x1="253" y1="280" x2="287" y2="280" stroke="#94a3b8" stroke-width="12"/>

            <!-- Ojos -->
            <circle cx="194" cy="288" r="24" fill="#ffffff"/>
            <circle id="h-pupil-l" cx="198" cy="288" r="14" fill="#1e293b"/>
            <circle cx="192" cy="280" r="5" fill="#ffffff"/>

            <circle cx="346" cy="288" r="24" fill="#ffffff"/>
            <circle id="h-pupil-r" cx="342" cy="288" r="14" fill="#1e293b"/>
            <circle cx="338" cy="280" r="5" fill="#ffffff"/>

            <!-- Cejas expresivas -->
            <line id="h-brow-l" x1="150" y1="224" x2="235" y2="228" stroke="#111827" stroke-width="10" stroke-linecap="round"/>
            <line id="h-brow-r" x1="305" y1="228" x2="390" y2="224" stroke="#111827" stroke-width="10" stroke-linecap="round"/>

            <!-- Bocas del humano (3 niveles sincronizados al audio real) -->
            <rect id="h-mouth-0" x="234" y="368" width="72" height="12" rx="6" fill="#451a03"/>
            <rect id="h-mouth-1" x="228" y="360" width="84" height="28" rx="10" fill="#451a03" opacity="0"/>
            <rect id="h-mouth-2" x="222" y="350" width="96" height="48" rx="14" fill="#451a03" opacity="0"/>
            <path id="h-mouth-smile" d="M 224 364 Q 270 404, 316 364" fill="none" stroke="#451a03" stroke-width="10" stroke-linecap="round" opacity="0"/>
          </g>
        </svg>
      </section>

      <!-- PANTALLA 1: CORREO ENVIADO AL JEFE -->
      <section class="shot" id="shot-email">
        <div class="monitor-bg">
          <div class="browser-tabs">
            <div class="b-tab active">Correo • Enviados</div>
            <div class="b-tab">Excel_Final_v9.xlsx</div>
          </div>
          <div class="ui-card">
            <div class="ui-kicker">CORREO ENVIADO • 09:02 AM</div>
            <div class="ui-title">Asunto: Renuncio (a menos que...)</div>
            <div class="ui-row"><span style="color:#64748b;">Para:</span><span>jefe@empresa.com</span></div>
            <div class="ui-body">
              "Hola jefe, llevo 3 años cargando esta empresa y arreglando tus Excel. O me subes el sueldo hoy o me voy."
            </div>
            <div class="ui-footer">
              <span style="color:#16a34a;">✓ Enviado por tu IA</span>
              <span style="color:#ef4444;">Leído hace 12 seg</span>
            </div>
          </div>
        </div>
      </section>

      <!-- PANTALLA 2: RESPUESTA DEL JEFE -->
      <section class="shot" id="shot-reply">
        <div class="monitor-bg">
          <div class="browser-tabs">
            <div class="b-tab active">Bandeja • Nuevo (1)</div>
            <div class="b-tab">Excel_Final_v9.xlsx</div>
          </div>
          <div class="ui-card">
            <div class="ui-kicker" style="color:#16a34a;">RESPUESTA DE: JEFE</div>
            <div class="ui-title">"¡NO TE VAYAS! Nadie más sabe abrir ese Excel"</div>
            <div class="ui-row"><span>Nuevo sueldo</span><span style="color:#16a34a;">2x (+100%)</span></div>
            <div class="ui-row"><span>Home office</span><span>5 días / semana</span></div>
            <div class="ui-row"><span>Juntas innecesarias</span><span>0</span></div>
            <div class="stamp-green">APROBADO</div>
          </div>
        </div>
      </section>

      <!-- PANTALLA 3: CONTRATO FINAL (REMATE) -->
      <section class="shot" id="shot-contract">
        <div class="monitor-bg">
          <div class="browser-tabs">
            <div class="b-tab active">Contrato IA • CEO</div>
            <div class="b-tab">Tu_Sueldo.pdf</div>
          </div>
          <div class="ui-card">
            <div class="ui-kicker" style="color:#dc2626;">ACUERDO DE SOCIO</div>
            <div class="ui-title">Comisión de tu Asistente IA</div>
            <div class="ui-row"><span>Tú recibes</span><span style="color:#16a34a;">Sueldo x2</span></div>
            <div class="ui-row"><span>IA recibe</span><span style="color:#dc2626;">50% de tu quincena</span></div>
            <div class="ui-row"><span>Plan Pro</span><span style="color:#dc2626;">$20 → $2,000 / mes</span></div>
            <div class="checkbox-row">
              <div class="chk-box">✓</div>
              <span>Acepto sin leer (firmado automáticamente)</span>
            </div>
          </div>
        </div>
      </section>
    </div>

    <!-- Subtítulo limpio -->
    <div class="clip" data-start="0" data-duration="{duration}" data-track-index="3">
      <div class="sub-wrap">
        <div id="sub-text"></div>
      </div>
    </div>
  </div>

  <script>
    const TIMELINE = {tl_json};
    const MOUTH_LEVELS = {mouth_json};
    const subEl = document.getElementById("sub-text");
    const shotBot = document.getElementById("shot-bot");
    const shotHuman = document.getElementById("shot-human");
    const shotEmail = document.getElementById("shot-email");
    const shotReply = document.getElementById("shot-reply");
    const shotContract = document.getElementById("shot-contract");

    const botShades = document.getElementById("bot-shades");
    const botM0 = document.getElementById("bot-mouth-0");
    const botM1 = document.getElementById("bot-mouth-1");
    const botM2 = document.getElementById("bot-mouth-2");
    const hM0 = document.getElementById("h-mouth-0");
    const hM1 = document.getElementById("h-mouth-1");
    const hM2 = document.getElementById("h-mouth-2");
    const hMouthSmile = document.getElementById("h-mouth-smile");
    const hBrowL = document.getElementById("h-brow-l");
    const hBrowR = document.getElementById("h-brow-r");

    window.__timelines = window.__timelines || {{}};
    const tl = gsap.timeline({{ paused: true }});

    // Movimiento vivo sutil de cámara/respiración
    tl.to("#bot-group", {{ y: -10, duration: 1.1, repeat: 32, yoyo: true, ease: "sine.inOut" }}, 0);
    tl.to("#human-group", {{ y: -8, duration: 0.9, repeat: 38, yoyo: true, ease: "sine.inOut" }}, 0);

    // Driver determinista por plano y lip-sync exacto por frame (amplitud real del WAV a 30fps)
    const state = {{ t: 0 }};
    tl.to(state, {{
      t: {duration},
      duration: {duration},
      ease: "none",
      onUpdate: () => {{
        const now = state.t;
        let current = TIMELINE[TIMELINE.length - 1];
        for (let i = 0; i < TIMELINE.length; i++) {{
          if (now >= TIMELINE[i].start && now < TIMELINE[i].end_total) {{
            current = TIMELINE[i];
            break;
          }}
        }}

        const frameIdx = Math.min(MOUTH_LEVELS.length - 1, Math.max(0, Math.round(now * 30)));
        const audioLvl = MOUTH_LEVELS[frameIdx] || 0;

        subEl.textContent = current.text;
        subEl.style.opacity = "1";

        // Reset todos los planos
        shotBot.style.opacity = "0";
        shotHuman.style.opacity = "0";
        shotEmail.style.opacity = "0";
        shotReply.style.opacity = "0";
        shotContract.style.opacity = "0";

        const shot = current.shot;
        if (shot === "bot_cool" || shot === "bot_calm") {{
          shotBot.style.opacity = "1";
          botShades.setAttribute("opacity", shot === "bot_cool" ? "1" : "0");
          const lvl = (current.speaker === "bot") ? audioLvl : 0;
          botM0.setAttribute("opacity", lvl === 0 ? "1" : "0");
          botM1.setAttribute("opacity", lvl === 1 ? "1" : "0");
          botM2.setAttribute("opacity", lvl === 2 ? "1" : "0");
        }} else if (shot === "human_happy" || shot === "human_panic") {{
          shotHuman.style.opacity = "1";
          const lvl = (current.speaker === "human") ? audioLvl : 0;
          if (shot === "human_panic") {{
            hBrowL.setAttribute("y1", "212"); hBrowL.setAttribute("y2", "232");
            hBrowR.setAttribute("y1", "232"); hBrowR.setAttribute("y2", "212");
            hMouthSmile.setAttribute("opacity", "0");
            hM0.setAttribute("opacity", lvl === 0 ? "1" : "0");
            hM1.setAttribute("opacity", lvl === 1 ? "1" : "0");
            hM2.setAttribute("opacity", lvl === 2 ? "1" : "0");
          }} else {{
            hBrowL.setAttribute("y1", "222"); hBrowL.setAttribute("y2", "222");
            hBrowR.setAttribute("y1", "222"); hBrowR.setAttribute("y2", "222");
            hM0.setAttribute("opacity", "0");
            hMouthSmile.setAttribute("opacity", lvl === 0 ? "1" : "0");
            hM1.setAttribute("opacity", lvl === 1 ? "1" : "0");
            hM2.setAttribute("opacity", lvl === 2 ? "1" : "0");
          }}
        }} else if (shot === "screen_email") {{
          shotEmail.style.opacity = "1";
        }} else if (shot === "screen_reply") {{
          shotReply.style.opacity = "1";
        }} else if (shot === "screen_contract") {{
          shotContract.style.opacity = "1";
        }}
      }}
    }}, 0);

    window.__timelines["sketch-ia-jefe"] = tl;
  </script>
</body>
</html>
"""
    out_html.write_text(doc, encoding="utf-8")


def main() -> None:
    work = Path("assets/sketch_jefe")
    work.mkdir(parents=True, exist_ok=True)

    print("1/4 Generando diálogo de 2 voces con Edge TTS (AlexNeural + AlvaroNeural)...")
    wav_seq: list[Path] = []
    timeline: list[dict] = []
    sfx_events: list[tuple[float, str]] = []
    t = 0.0

    for lid, speaker, text, shot, pause_after, sfx in LINES:
        mp3 = work / f"{lid}.mp3"
        wav = work / f"{lid}.wav"
        if not wav.exists():
            if speaker == "human":
                asyncio.run(synthesize(text, mp3, HUMAN_VOICE, "+14%", "+3Hz", save_subtitles=False))
            else:
                asyncio.run(synthesize(text, mp3, BOT_VOICE, "+4%", "-8Hz", save_subtitles=False))
            to_wav_44k(mp3, wav)
        speech_dur = probe_info(wav)["duration"]

        gap_wav = work / f"{lid}_gap.wav"
        make_silence_wav(gap_wav, pause_after)

        if sfx:
            sfx_events.append((t + 0.05, sfx))

        timeline.append(
            {
                "id": lid,
                "speaker": speaker,
                "text": text,
                "shot": shot,
                "start": round(t, 3),
                "end_speech": round(t + speech_dur, 3),
                "end_total": round(t + speech_dur + pause_after, 3),
            }
        )
        wav_seq.append(wav)
        wav_seq.append(gap_wav)
        t += speech_dur + pause_after

    total_audio = t
    duration = round(math.ceil(total_audio * 10) / 10, 1)
    voice_wav = work / "sketch_voice.wav"
    concat_wavs(wav_seq, voice_wav)
    print(f"    Diálogo listo: {total_audio:.2f}s ({len(LINES)} líneas)")

    print("2/4 Analizando volumen real del audio (30fps lip-sync) y construyendo HyperFrames...")
    mouth_levels = compute_frame_mouth_levels(voice_wav, fps=30)
    bgm_wav = work / "sketch_bgm_sfx.wav"
    generate_ambient_and_sfx(bgm_wav, duration, sfx_events)
    comp_html = Path("compositions/sketch_ia_jefe.html")
    build_sketch_html(timeline, mouth_levels, duration, comp_html)

    print("3/4 Renderizando sketch con HyperFrames (30fps)...")
    raw_mp4 = work / "sketch_sin_audio.mp4"
    env = build_env_with_ffmpeg()
    subprocess.run(
        ["npx.cmd", "hyperframes", "render", "-c", str(comp_html), "-o", str(raw_mp4), "--fps", "30"],
        check=True,
        env=env,
    )

    print("4/4 Mezclando video + 2 voces + SFX + ambiente nocturno con FFmpeg...")
    final_mp4 = Path("exportados/2.mp4")
    final_mp4.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg([
        "-i", str(raw_mp4),
        "-i", str(voice_wav),
        "-i", str(bgm_wav),
        "-filter_complex",
        "[1:a]volume=1.08[v];[2:a]volume=0.9[b];[v][b]amix=inputs=2:duration=first:dropout_transition=1[aout]",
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
    ])

    info = probe_info(final_mp4)
    print("\nSKETCH COMEDIA IA LISTO:")
    print(json.dumps(info, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
