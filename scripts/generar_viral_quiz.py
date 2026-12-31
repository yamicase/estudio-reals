"""Genera un TikTok viral de Test de Lógica (3 preguntas trampa) con cuenta regresiva real de 3s, SFX, Whisper, HyperFrames y FFmpeg."""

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
RATE = "+16%"
COUNTDOWN_SEC = 3.0

SEGMENTS_SPEC = [
    ("hook", "El noventa y seis por ciento falla la pregunta dos. Tienes tres segundos por pregunta. ¿Listo?"),
    ("q1", "Pregunta uno: si en una carrera adelantas al que va segundo, ¿en qué puesto quedas?"),
    ("a1", "Segundo. Si lo pasaste, ocupas su lugar, no el primero."),
    ("q2", "Pregunta dos, la trampa: un bate y una pelota cuestan ciento diez dólares juntos. El bate cuesta cien dólares más que la pelota. ¿Cuánto cuesta la pelota?"),
    ("a2", "Cinco dólares, no diez. Ciento cinco más cinco son ciento diez."),
    ("q3", "Pregunta tres: el padre de María tiene cinco hijas: Nana, Nene, Nini, Nono... ¿cómo se llama la quinta?"),
    ("a3", "María. Lee bien la pregunta. Comenta cuántas acertaste del uno al tres y mándaselo a un amigo para ver si cae en la dos."),
]


def run_ffmpeg(args: list[str]) -> None:
    ffmpeg = get_ffmpeg_path()
    subprocess.run([ffmpeg, "-y", *args], check=True, capture_output=True, text=True)


def make_silence_wav(path: Path, duration: float) -> None:
    run_ffmpeg([
        "-f", "lavfi",
        "-i", f"anullsrc=r=44100:cl=stereo",
        "-t", f"{duration:.3f}",
        str(path),
    ])


def to_wav_44k(src: Path, dst: Path) -> None:
    run_ffmpeg([
        "-i", str(src),
        "-ar", "44100",
        "-ac", "2",
        "-c:a", "pcm_s16le",
        str(dst),
    ])


def make_tick_sfx(path: Path) -> None:
    """Genera 3 ticks nítidos (t=0, 1, 2s) + campanita de revelación (t=2.82s) en WAV 44.1kHz estéreo."""
    sr = 44100
    total_samples = int(sr * COUNTDOWN_SEC)
    frames = bytearray()
    for n in range(total_samples):
        t = n / sr
        val = 0.0
        if 0.0 <= t < 0.14:
            val += 0.55 * math.sin(2 * math.pi * 1050 * t) * math.exp(-42 * t)
        elif 1.0 <= t < 1.14:
            dt = t - 1.0
            val += 0.55 * math.sin(2 * math.pi * 1050 * dt) * math.exp(-42 * dt)
        elif 2.0 <= t < 2.14:
            dt = t - 2.0
            val += 0.65 * math.sin(2 * math.pi * 1320 * dt) * math.exp(-42 * dt)
        if t >= 2.82:
            dt = t - 2.82
            val += 0.42 * (
                math.sin(2 * math.pi * 880 * dt) + 0.65 * math.sin(2 * math.pi * 1320 * dt)
            ) * math.exp(-12 * dt)
        sample = max(-32767, min(32767, int(val * 32767)))
        frames.extend(struct.pack("<hh", sample, sample))

    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(bytes(frames))


def make_suspense_bgm(path: Path, duration: float) -> None:
    """Pulso rítmico moderno de tensión suave (estilo quiz/curiosidades TikTok)."""
    # Sub-bass pulse at 2 Hz (120 BPM) + soft dark synth pad
    expr = (
        "(0.24*sin(2*PI*65.41*t)+0.16*sin(2*PI*98.00*t)+0.10*sin(2*PI*155.56*t))"
        "*(0.65+0.35*sin(2*PI*2.0*t))"
        "+0.08*sin(2*PI*311.13*t)*(0.5+0.5*sin(2*PI*0.5*t))"
    )
    fade_out = max(0.0, duration - 1.8)
    run_ffmpeg([
        "-f", "lavfi",
        "-i", f"aevalsrc={expr}:s=44100:d={duration:.2f}",
        "-af", f"lowpass=f=750,afade=t=in:st=0:d=0.8,afade=t=out:st={fade_out:.2f}:d=1.8",
        "-ac", "2",
        str(path),
    ])


def concat_wavs(wavs: list[Path], out_wav: Path) -> None:
    list_file = out_wav.with_suffix(".concat.txt")
    lines = [f"file '{w.resolve().as_posix()}'" for w in wavs]
    list_file.write_text("\n".join(lines), encoding="utf-8")
    run_ffmpeg([
        "-f", "concat",
        "-safe", "0",
        "-i", str(list_file),
        "-c:a", "pcm_s16le",
        str(out_wav),
    ])


def group_caption_chunks(words: list[dict], chunk_size: int = 3) -> list[dict]:
    chunks = []
    for i in range(0, len(words), chunk_size):
        grp = words[i : i + chunk_size]
        if grp:
            chunks.append({"start": grp[0]["start"], "end": grp[-1]["end"], "words": grp})
    return chunks


def build_quiz_html(
    timeline: dict[str, tuple[float, float]],
    chunks: list[dict],
    duration: float,
    out_html: Path,
) -> None:
    out_html.parent.mkdir(parents=True, exist_ok=True)
    chunks_json = json.dumps(chunks, ensure_ascii=False)
    tl_json = json.dumps(timeline)

    doc = f"""<!doctype html>
<html lang="es">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=1080, height=1920" />
  <title>Test de Lógica Viral — TikTok</title>
  <script src="https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"></script>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      margin: 0;
      background: #07080d;
      font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
      color: #ffffff;
      overflow: hidden;
    }}
    #root {{
      position: relative;
      width: 1080px;
      height: 1920px;
      overflow: hidden;
      background: #070913;
    }}
    .clip {{ position: absolute; inset: 0; }}
    .bg-grid {{
      position: absolute;
      inset: 0;
      background-image:
        linear-gradient(rgba(255,255,255,0.035) 2px, transparent 2px),
        linear-gradient(90deg, rgba(255,255,255,0.035) 2px, transparent 2px);
      background-size: 72px 72px;
    }}
    .glow {{
      position: absolute;
      border-radius: 50%;
      filter: blur(130px);
      opacity: 0.48;
    }}
    #glow-1 {{ width: 760px; height: 760px; background: #ef4444; top: -180px; left: -160px; }}
    #glow-2 {{ width: 720px; height: 720px; background: #6366f1; bottom: 80px; right: -180px; }}

    .top-bar {{
      position: absolute;
      top: 56px;
      left: 60px;
      right: 60px;
      display: flex;
      flex-direction: column;
      gap: 22px;
      z-index: 40;
    }}
    .progress-track {{
      width: 100%;
      height: 12px;
      border-radius: 999px;
      background: rgba(255,255,255,0.14);
      overflow: hidden;
    }}
    #progress-fill {{
      height: 100%;
      width: 0%;
      border-radius: 999px;
      background: linear-gradient(90deg, #f43f5e, #f59e0b, #22c55e);
    }}
    .hud {{
      display: flex;
      justify-content: space-between;
      align-items: center;
    }}
    .hud-pill {{
      padding: 14px 30px;
      border-radius: 999px;
      background: rgba(15, 23, 42, 0.78);
      border: 2px solid rgba(255,255,255,0.2);
      font-size: 30px;
      font-weight: 800;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      color: #f8fafc;
    }}
    .hud-pill.alert {{
      background: rgba(239, 68, 68, 0.25);
      border-color: rgba(248, 113, 113, 0.7);
      color: #fecaca;
    }}

    .stage {{
      position: absolute;
      inset: 220px 64px 440px 64px;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      text-align: center;
      gap: 34px;
      opacity: 0;
      z-index: 25;
    }}
    .kicker {{
      padding: 16px 38px;
      border-radius: 999px;
      font-size: 34px;
      font-weight: 900;
      letter-spacing: 0.09em;
      text-transform: uppercase;
      background: rgba(255,255,255,0.12);
      border: 2px solid rgba(255,255,255,0.28);
      color: #fde047;
    }}
    .kicker.trap {{
      background: rgba(239, 68, 68, 0.25);
      border-color: #ef4444;
      color: #fca5a5;
    }}
    .big-stat {{
      font-size: 190px;
      line-height: 0.92;
      font-weight: 900;
      letter-spacing: -0.05em;
      background: linear-gradient(135deg, #ffffff 0%, #fde047 50%, #f43f5e 100%);
      -webkit-background-clip: text;
      -webkit-text-fill-color: transparent;
      filter: drop-shadow(0 18px 40px rgba(244,63,94,0.35));
    }}
    .q-card {{
      width: 100%;
      padding: 50px 46px;
      border-radius: 44px;
      background: rgba(15, 23, 42, 0.84);
      border: 3px solid rgba(255,255,255,0.22);
      box-shadow: 0 30px 90px rgba(0,0,0,0.6);
      display: flex;
      flex-direction: column;
      gap: 28px;
      align-items: center;
    }}
    .q-text {{
      font-size: 56px;
      line-height: 1.2;
      font-weight: 900;
      color: #ffffff;
    }}
    .q-highlight {{ color: #fde047; }}
    .q-trap-hl {{ color: #fb7185; }}

    /* Countdown UI */
    .timer-wrap {{
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 18px;
      width: 100%;
      opacity: 0;
    }}
    .timer-num {{
      width: 170px;
      height: 170px;
      border-radius: 50%;
      display: grid;
      place-items: center;
      font-size: 96px;
      font-weight: 900;
      color: #090d1f;
      background: #fde047;
      box-shadow: 0 0 60px rgba(253, 224, 71, 0.75);
    }}
    .timer-bar-bg {{
      width: 78%;
      height: 22px;
      border-radius: 999px;
      background: rgba(255,255,255,0.16);
      overflow: hidden;
    }}
    .timer-bar-fill {{
      height: 100%;
      width: 100%;
      border-radius: 999px;
      background: linear-gradient(90deg, #ef4444, #fde047);
    }}

    /* Answer Reveal Box */
    .ans-card {{
      width: 100%;
      padding: 46px 44px;
      border-radius: 44px;
      background: linear-gradient(135deg, rgba(22, 163, 74, 0.28), rgba(15, 23, 42, 0.92));
      border: 4px solid #22c55e;
      box-shadow: 0 28px 80px rgba(34, 197, 94, 0.35);
      display: flex;
      flex-direction: column;
      gap: 22px;
      align-items: center;
    }}
    .ans-label {{
      font-size: 34px;
      font-weight: 900;
      letter-spacing: 0.12em;
      text-transform: uppercase;
      color: #86efac;
    }}
    .ans-main {{
      font-size: 96px;
      line-height: 1.02;
      font-weight: 900;
      color: #ffffff;
      text-shadow: 0 10px 30px rgba(0,0,0,0.5);
    }}
    .ans-sub {{
      font-size: 40px;
      line-height: 1.28;
      font-weight: 700;
      color: #dcfce7;
    }}
    .wrong-pill {{
      padding: 12px 30px;
      border-radius: 999px;
      background: rgba(239, 68, 68, 0.28);
      border: 2px solid #f87171;
      font-size: 34px;
      font-weight: 800;
      color: #fecaca;
      text-decoration: line-through;
    }}
    .cta-box {{
      margin-top: 12px;
      padding: 24px 44px;
      border-radius: 999px;
      background: #fde047;
      color: #090d1f;
      font-size: 38px;
      font-weight: 900;
      text-transform: uppercase;
    }}

    /* Subtítulos karaoke */
    .caption-zone {{
      position: absolute;
      left: 52px;
      right: 52px;
      bottom: 145px;
      min-height: 210px;
      display: flex;
      align-items: center;
      justify-content: center;
      z-index: 60;
    }}
    .caption-box {{
      padding: 26px 40px;
      border-radius: 32px;
      background: rgba(5, 8, 22, 0.85);
      border: 2px solid rgba(255, 255, 255, 0.22);
      box-shadow: 0 20px 60px rgba(0, 0, 0, 0.7);
      text-align: center;
      max-width: 970px;
    }}
    #caption-line {{
      font-size: 54px;
      line-height: 1.28;
      font-weight: 900;
      text-transform: uppercase;
      display: flex;
      flex-wrap: wrap;
      justify-content: center;
      column-gap: 24px;
      row-gap: 10px;
    }}
    .cap-word {{
      display: inline-block;
      padding: 0 6px;
      color: #ffffff;
      text-shadow: 0 5px 16px rgba(0,0,0,0.9);
    }}
    .cap-word.active {{
      color: #fde047;
      transform: scale(1.1);
    }}
  </style>
</head>
<body>
  <div
    id="root"
    data-composition-id="tiktok-viral-test-logica"
    data-start="0"
    data-duration="{duration}"
    data-width="1080"
    data-height="1920"
    data-fps="30"
  >
    <div class="clip" data-start="0" data-duration="{duration}" data-track-index="0">
      <div class="bg-grid"></div>
      <div class="glow" id="glow-1"></div>
      <div class="glow" id="glow-2"></div>
    </div>

    <div class="clip" data-start="0" data-duration="{duration}" data-track-index="2">
      <div class="top-bar">
        <div class="progress-track"><div id="progress-fill"></div></div>
        <div class="hud">
          <div class="hud-pill alert">TEST DE LÓGICA</div>
          <div class="hud-pill" id="hud-counter">3 PREGUNTAS</div>
        </div>
      </div>
    </div>

    <div class="clip" data-start="0" data-duration="{duration}" data-track-index="1">
      <!-- HOOK -->
      <section class="stage" id="st-hook">
        <div class="kicker trap">RETO MENTAL • 3 SEGUNDOS</div>
        <div class="big-stat">96%</div>
        <div class="q-text" style="font-size:66px;">FALLA LA <span class="q-highlight">PREGUNTA #2</span></div>
        <div class="hud-pill" style="font-size:34px;">¿CUÁNTAS ACIERTAS SIN CAER?</div>
      </section>

      <!-- PREGUNTA 1 + TIMER -->
      <section class="stage" id="st-q1">
        <div class="kicker">PREGUNTA 1 DE 3</div>
        <div class="q-card">
          <div class="q-text">En una carrera adelantas al que va <span class="q-highlight">SEGUNDO</span>...</div>
          <div class="q-text" style="font-size:62px;">¿En qué puesto quedas?</div>
        </div>
        <div class="timer-wrap" id="tw-1">
          <div class="timer-num" id="tn-1">3</div>
          <div class="timer-bar-bg"><div class="timer-bar-fill" id="tb-1"></div></div>
        </div>
      </section>

      <!-- RESPUESTA 1 -->
      <section class="stage" id="st-a1">
        <div class="ans-card">
          <div class="ans-label">RESPUESTA CORRECTA</div>
          <div class="ans-main">SEGUNDO</div>
          <div class="wrong-pill">NO PRIMERO</div>
          <div class="ans-sub">Al pasarlo ocupas su puesto, el primero sigue adelante</div>
        </div>
      </section>

      <!-- PREGUNTA 2 + TIMER -->
      <section class="stage" id="st-q2">
        <div class="kicker trap">PREGUNTA 2 • LA TRAMPA</div>
        <div class="q-card" style="border-color: rgba(244,63,94,0.65);">
          <div class="q-text">Un bate y una pelota cuestan <span class="q-highlight">$110</span> juntos.</div>
          <div class="q-text" style="font-size:50px;">El bate cuesta <span class="q-trap-hl">$100 más</span> que la pelota.</div>
          <div class="q-text" style="font-size:60px;">¿Cuánto cuesta la pelota?</div>
        </div>
        <div class="timer-wrap" id="tw-2">
          <div class="timer-num" id="tn-2">3</div>
          <div class="timer-bar-bg"><div class="timer-bar-fill" id="tb-2"></div></div>
        </div>
      </section>

      <!-- RESPUESTA 2 -->
      <section class="stage" id="st-a2">
        <div class="ans-card">
          <div class="ans-label">¡CASI TODOS CAEN AQUÍ!</div>
          <div class="ans-main">$5 DÓLARES</div>
          <div class="wrong-pill">NO $10</div>
          <div class="ans-sub">Bate $105 + Pelota $5 = $110 (diferencia exacta: $100)</div>
        </div>
      </section>

      <!-- PREGUNTA 3 + TIMER -->
      <section class="stage" id="st-q3">
        <div class="kicker">PREGUNTA 3 DE 3 • FINAL</div>
        <div class="q-card">
          <div class="q-text">El padre de <span class="q-highlight">María</span> tiene 5 hijas:</div>
          <div class="q-text" style="font-size:52px; color:#c7d2fe;">Nana, Nene, Nini, Nono...</div>
          <div class="q-text" style="font-size:60px;">¿Cómo se llama la quinta?</div>
        </div>
        <div class="timer-wrap" id="tw-3">
          <div class="timer-num" id="tn-3">3</div>
          <div class="timer-bar-bg"><div class="timer-bar-fill" id="tb-3"></div></div>
        </div>
      </section>

      <!-- RESPUESTA 3 + CTA -->
      <section class="stage" id="st-a3">
        <div class="ans-card">
          <div class="ans-label">RESPUESTA FINAL</div>
          <div class="ans-main">MARÍA</div>
          <div class="wrong-pill">NO NUNU</div>
          <div class="ans-sub">Comenta tu puntaje (1/3, 2/3 o 3/3)</div>
          <div class="cta-box" id="cta-pill">ENVÍASELO A UN AMIGO</div>
        </div>
      </section>
    </div>

    <div class="clip" data-start="0" data-duration="{duration}" data-track-index="3">
      <div class="caption-zone">
        <div class="caption-box" id="caption-box">
          <div id="caption-line"></div>
        </div>
      </div>
    </div>
  </div>

  <script>
    const TL = {tl_json};
    const CAPTION_CHUNKS = {chunks_json};
    const captionLine = document.getElementById("caption-line");
    const captionBox = document.getElementById("caption-box");
    const hudCounter = document.getElementById("hud-counter");

    function renderCaption(chunkIndex, activeWordIdx) {{
      const chunk = CAPTION_CHUNKS[chunkIndex];
      if (!chunk) {{
        captionLine.innerHTML = "";
        captionBox.style.opacity = "0";
        return;
      }}
      captionBox.style.opacity = "1";
      captionLine.innerHTML = chunk.words
        .map((w, idx) => `<span class="cap-word${{idx === activeWordIdx ? ' active' : ''}}">${{w.word}}</span>`)
        .join("");
    }}

    window.__timelines = window.__timelines || {{}};
    const tl = gsap.timeline({{ paused: true }});

    tl.to("#progress-fill", {{ width: "100%", duration: {duration}, ease: "none" }}, 0);
    tl.to("#glow-1", {{ x: 180, y: 220, duration: {duration / 2:.2f}, yoyo: true, repeat: 1, ease: "sine.inOut" }}, 0);
    tl.to("#glow-2", {{ x: -160, y: -200, duration: {duration / 2:.2f}, yoyo: true, repeat: 1, ease: "sine.inOut" }}, 0);

    function showStage(sel, start, end, c1, c2) {{
      tl.to("#glow-1", {{ backgroundColor: c1, duration: 0.4 }}, start);
      tl.to("#glow-2", {{ backgroundColor: c2, duration: 0.4 }}, start);
      tl.fromTo(sel, {{ opacity: 0, y: 60, scale: 0.92 }}, {{ opacity: 1, y: 0, scale: 1, duration: 0.38, ease: "back.out(1.4)" }}, start);
      if (end < {duration} - 0.1) {{
        tl.to(sel, {{ opacity: 0, y: -45, scale: 0.95, duration: 0.25, ease: "power2.in" }}, end - 0.22);
      }}
    }}

    // Escenas
    showStage("#st-hook", TL.hook[0], TL.q1[0], "#ef4444", "#6366f1");
    showStage("#st-q1", TL.q1[0], TL.a1[0], "#3b82f6", "#8b5cf6");
    showStage("#st-a1", TL.a1[0], TL.q2[0], "#16a34a", "#0ea5e9");
    showStage("#st-q2", TL.q2[0], TL.a2[0], "#f43f5e", "#f59e0b");
    showStage("#st-a2", TL.a2[0], TL.q3[0], "#16a34a", "#eab308");
    showStage("#st-q3", TL.q3[0], TL.a3[0], "#8b5cf6", "#ec4899");
    showStage("#st-a3", TL.a3[0], {duration}, "#16a34a", "#f59e0b");

    // Animar los 3 contadores de 3 segundos
    function animateCountdown(idx, cdStart, cdEnd) {{
      const dur = cdEnd - cdStart;
      tl.fromTo(`#tw-${{idx}}`, {{ opacity: 0, scale: 0.7 }}, {{ opacity: 1, scale: 1, duration: 0.22, ease: "back.out(1.8)" }}, cdStart);
      tl.fromTo(`#tb-${{idx}}`, {{ width: "100%" }}, {{ width: "0%", duration: dur, ease: "none" }}, cdStart);
      // Pulso en cada segundo (3, 2, 1)
      [0, 1, 2].forEach((sec) => {{
        tl.fromTo(`#tn-${{idx}}`, {{ scale: 1.25 }}, {{ scale: 1.0, duration: 0.35, ease: "power2.out" }}, cdStart + sec);
      }});
    }}

    animateCountdown(1, TL.cd1[0], TL.cd1[1]);
    animateCountdown(2, TL.cd2[0], TL.cd2[1]);
    animateCountdown(3, TL.cd3[0], TL.cd3[1]);

    // Pulso en CTA final
    tl.to("#cta-pill", {{ scale: 1.08, duration: 0.5, repeat: 12, yoyo: true, ease: "sine.inOut" }}, TL.a3[0] + 1.2);

    // Driver determinista de texto del contador + HUD + subtítulos karaoke
    const state = {{ t: 0 }};
    tl.to(state, {{
      t: {duration},
      duration: {duration},
      ease: "none",
      onUpdate: () => {{
        const now = state.t;

        // Actualizar números 3 -> 2 -> 1
        [[1, TL.cd1], [2, TL.cd2], [3, TL.cd3]].forEach(([idx, range]) => {{
          const el = document.getElementById(`tn-${{idx}}`);
          if (now >= range[0] && now < range[1]) {{
            const rem = Math.max(1, Math.ceil(range[1] - now));
            el.textContent = String(rem);
          }}
        }});

        // Actualizar HUD superior
        if (now < TL.q1[0]) hudCounter.textContent = "3 PREGUNTAS";
        else if (now < TL.q2[0]) hudCounter.textContent = "1 / 3";
        else if (now < TL.q3[0]) hudCounter.textContent = "2 / 3 • TRAMPA";
        else hudCounter.textContent = "3 / 3 • FINAL";

        // Subtítulos karaoke (ocultos durante cuenta regresiva)
        const inCountdown =
          (now >= TL.cd1[0] && now < TL.cd1[1]) ||
          (now >= TL.cd2[0] && now < TL.cd2[1]) ||
          (now >= TL.cd3[0] && now < TL.cd3[1]);
        if (inCountdown) {{
          renderCaption(-1, -1);
          return;
        }}
        let foundChunk = -1;
        let foundWord = -1;
        for (let c = 0; c < CAPTION_CHUNKS.length; c++) {{
          const ch = CAPTION_CHUNKS[c];
          if (now >= ch.start - 0.05 && now <= ch.end + 0.3) {{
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

    window.__timelines["tiktok-viral-test-logica"] = tl;
  </script>
</body>
</html>
"""
    out_html.write_text(doc, encoding="utf-8")


def main() -> None:
    work = Path("assets/viral_quiz")
    work.mkdir(parents=True, exist_ok=True)
    subs_dir = Path("assets/subtitulos")

    print(f"1/5 Generando locuciones por bloque con Edge TTS ({VOICE})...")
    wav_parts: dict[str, Path] = {}
    dur_parts: dict[str, float] = {}
    for key, text in SEGMENTS_SPEC:
        mp3 = work / f"{key}.mp3"
        wav = work / f"{key}.wav"
        asyncio.run(synthesize(text, mp3, VOICE, RATE, "+0Hz", save_subtitles=False))
        to_wav_44k(mp3, wav)
        wav_parts[key] = wav
        dur_parts[key] = probe_info(wav)["duration"]

    gap_short = work / "gap_035.wav"
    make_silence_wav(gap_short, 0.35)
    cd_silent = work / "cd_silent.wav"
    make_silence_wav(cd_silent, COUNTDOWN_SEC)
    cd_tick = work / "cd_tick.wav"
    make_tick_sfx(cd_tick)

    # Armar secuencia exacta con pausas de 3.0s después de q1, q2, q3
    # Guardamos 2 pistas: voice_only (para Whisper limpio) y voice_plus_sfx (para el video final)
    order = [
        ("hook", wav_parts["hook"], wav_parts["hook"]),
        ("g0", gap_short, gap_short),
        ("q1", wav_parts["q1"], wav_parts["q1"]),
        ("cd1", cd_silent, cd_tick),
        ("a1", wav_parts["a1"], wav_parts["a1"]),
        ("g1", gap_short, gap_short),
        ("q2", wav_parts["q2"], wav_parts["q2"]),
        ("cd2", cd_silent, cd_tick),
        ("a2", wav_parts["a2"], wav_parts["a2"]),
        ("g2", gap_short, gap_short),
        ("q3", wav_parts["q3"], wav_parts["q3"]),
        ("cd3", cd_silent, cd_tick),
        ("a3", wav_parts["a3"], wav_parts["a3"]),
    ]

    timeline: dict[str, tuple[float, float]] = {}
    t = 0.0
    for name, w_voice, _ in order:
        d = probe_info(w_voice)["duration"]
        timeline[name] = (round(t, 3), round(t + d, 3))
        t += d
    total_audio = t
    duration = round(math.ceil(total_audio * 10) / 10 + 0.2, 1)

    voice_only_wav = work / "tiktok_viral_voice.wav"
    voice_sfx_wav = work / "tiktok_viral_voice_sfx.wav"
    concat_wavs([x[1] for x in order], voice_only_wav)
    concat_wavs([x[2] for x in order], voice_sfx_wav)
    print(f"    Audio armado: {total_audio:.2f}s (video: {duration}s)")

    print("2/5 Transcribiendo voz limpia con Whisper (base)...")
    w_res = transcribe_file(voice_only_wav, subs_dir, model_size="base", language="es")
    w_data = json.loads(Path(w_res["json"]).read_text(encoding="utf-8"))
    words = [
        {"word": w["word"].strip(), "start": float(w["start"]), "end": float(w["end"])}
        for w in w_data.get("words", [])
        if w["word"].strip()
    ]
    chunks = group_caption_chunks(words, chunk_size=3)

    print("3/5 Construyendo composición HyperFrames del Test Viral...")
    comp_html = Path("compositions/tiktok_viral_test_logica.html")
    build_quiz_html(timeline, chunks, duration, comp_html)

    print("4/5 Generando pulso musical de tensión y renderizando con HyperFrames...")
    bgm_wav = work / "bgm_tension.wav"
    make_suspense_bgm(bgm_wav, duration)

    raw_mp4 = work / "tiktok_viral_sin_audio.mp4"
    env = build_env_with_ffmpeg()
    subprocess.run(
        ["npx.cmd", "hyperframes", "render", "-c", str(comp_html), "-o", str(raw_mp4), "--fps", "30"],
        check=True,
        env=env,
    )

    print("5/5 Mezclando video + voz + ticks/campanas + música de tensión con FFmpeg...")
    final_mp4 = Path("exportados/tiktok_viral_test_logica.mp4")
    final_mp4.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg([
        "-i", str(raw_mp4),
        "-i", str(voice_sfx_wav),
        "-i", str(bgm_wav),
        "-filter_complex",
        "[1:a]volume=1.05[v];[2:a]volume=0.14[b];[v][b]amix=inputs=2:duration=first:dropout_transition=1[aout]",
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
    print("\nVIDEO VIRAL LISTO:")
    print(json.dumps(info, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
