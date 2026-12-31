"""Genera un Reel/TikTok moderno sobre Inteligencia Artificial con es-PE-AlexNeural, Whisper, HyperFrames y FFmpeg."""

from __future__ import annotations

import asyncio
import json
import math
import subprocess
from pathlib import Path

from ffmpeg_utils import build_env_with_ffmpeg, get_ffmpeg_path
from media import mux_media, probe_info
from transcribe import transcribe_file
from tts import synthesize

VOICE = "es-PE-AlexNeural"
RATE = "+15%"

SCRIPT_TEXT = (
    "La mayoría usa la Inteligencia Artificial como si fuera Google, y por eso pierde el noventa por ciento de su poder. "
    "Mira estos tres trucos que parecen trampa. "
    "Primero: deja de hacer preguntas sueltas. "
    "Empieza siempre diciéndole: actúa como un experto en este tema, este es mi objetivo, y hazme tres preguntas antes de responder. "
    "La calidad de las respuestas cambia por completo. "
    "Segundo: no pierdas horas leyendo documentos largos ni viendo videos de dos horas. "
    "Pásaselos a la inteligencia artificial y pídele las cinco ideas clave, los errores ocultos y un plan de acción en cinco pasos. "
    "Y tercero, el más potente: antes de mandar un correo importante, una propuesta o subir un video, dile: "
    "critica esto sin piedad como si fueras mi cliente más exigente y dime exactamente qué mejorar. "
    "Recuerda esto: no te va a reemplazar la inteligencia artificial, te va a reemplazar quien sí la sepa usar. "
    "Guarda este video para aplicar los tres trucos hoy mismo."
)


def detect_scene_starts(segments: list[dict], duration: float) -> list[float]:
    defaults = [0.0, duration * 0.16, duration * 0.42, duration * 0.65, duration * 0.85]
    starts = list(defaults)

    def find_seg(keywords: list[str], min_t: float) -> float | None:
        for seg in segments:
            t = float(seg.get("start", 0.0))
            if t < min_t:
                continue
            txt = seg.get("text", "").lower()
            if any(k in txt for k in keywords):
                return max(0.0, round(t - 0.2, 2))
        return None

    cues = [
        (["primero", "preguntas sueltas", "actúa como"], 4.0),
        (["segundo", "documentos", "no pierdas horas"], 12.0),
        (["tercero", "más potente", "critica esto"], 22.0),
        (["recuerda esto", "reemplazar", "guarda este"], 32.0),
    ]
    prev = 0.0
    for idx, (kws, min_t) in enumerate(cues, start=1):
        found = find_seg(kws, max(min_t, prev + 3.0))
        if found is not None:
            starts[idx] = found
            prev = found
        else:
            prev = starts[idx]
    return starts


def group_caption_chunks(words: list[dict], chunk_size: int = 3) -> list[dict]:
    chunks = []
    for i in range(0, len(words), chunk_size):
        grp = words[i : i + chunk_size]
        if grp:
            chunks.append({"start": grp[0]["start"], "end": grp[-1]["end"], "words": grp})
    return chunks


def build_ai_html(chunks: list[dict], starts: list[float], duration: float, out_html: Path) -> None:
    out_html.parent.mkdir(parents=True, exist_ok=True)
    chunks_json = json.dumps(chunks, ensure_ascii=False)
    s0, s1, s2, s3, s4 = starts

    doc = f"""<!doctype html>
<html lang="es">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=1080, height=1920" />
  <title>3 Trucos de IA — Estudio Reals</title>
  <script src="https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"></script>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      margin: 0;
      background: #030712;
      font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
      color: #f8fafc;
      overflow: hidden;
    }}
    #root {{
      position: relative;
      width: 1080px;
      height: 1920px;
      overflow: hidden;
      background: #030712;
    }}
    .clip {{ position: absolute; inset: 0; }}
    .tech-grid {{
      position: absolute;
      inset: 0;
      background-image:
        radial-gradient(rgba(56, 189, 248, 0.14) 2px, transparent 2px);
      background-size: 48px 48px;
      opacity: 0.55;
    }}
    .mesh {{
      position: absolute;
      border-radius: 50%;
      filter: blur(135px);
      opacity: 0.42;
    }}
    #mesh-1 {{ width: 780px; height: 780px; background: #06b6d4; top: -180px; right: -200px; }}
    #mesh-2 {{ width: 740px; height: 740px; background: #6366f1; bottom: 80px; left: -220px; }}

    .top-hud {{
      position: absolute;
      top: 56px;
      left: 60px;
      right: 60px;
      display: flex;
      flex-direction: column;
      gap: 22px;
      z-index: 40;
    }}
    .progress-bg {{
      width: 100%;
      height: 10px;
      border-radius: 999px;
      background: rgba(255,255,255,0.12);
      overflow: hidden;
    }}
    #progress-fill {{
      height: 100%;
      width: 0%;
      border-radius: 999px;
      background: linear-gradient(90deg, #06b6d4, #38bdf8, #10b981);
    }}
    .brand-row {{
      display: flex;
      justify-content: space-between;
      align-items: center;
    }}
    .chip {{
      display: inline-flex;
      align-items: center;
      gap: 12px;
      padding: 12px 28px;
      border-radius: 999px;
      background: rgba(15, 23, 42, 0.78);
      border: 2px solid rgba(56, 189, 248, 0.35);
      font-size: 26px;
      font-weight: 800;
      letter-spacing: 0.1em;
      text-transform: uppercase;
      color: #bae6fd;
    }}
    .dot-live {{
      width: 14px;
      height: 14px;
      border-radius: 50%;
      background: #10b981;
      box-shadow: 0 0 18px #10b981;
    }}

    .scene {{
      position: absolute;
      inset: 210px 64px 430px 64px;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      text-align: center;
      gap: 32px;
      opacity: 0;
      z-index: 25;
    }}
    .tag {{
      padding: 14px 34px;
      border-radius: 999px;
      background: rgba(6, 182, 212, 0.16);
      border: 2px solid rgba(34, 211, 238, 0.6);
      font-size: 32px;
      font-weight: 900;
      letter-spacing: 0.1em;
      text-transform: uppercase;
      color: #67e8f9;
    }}
    .hero-title {{
      font-size: 98px;
      line-height: 1.03;
      font-weight: 900;
      letter-spacing: -0.03em;
      background: linear-gradient(135deg, #ffffff 0%, #bae6fd 50%, #34d399 100%);
      -webkit-background-clip: text;
      -webkit-text-fill-color: transparent;
    }}
    .hero-sub {{
      font-size: 42px;
      line-height: 1.3;
      color: #94a3b8;
      font-weight: 600;
      max-width: 860px;
    }}

    /* Glass UI Cards */
    .ui-window {{
      width: 100%;
      border-radius: 38px;
      background: rgba(15, 23, 42, 0.86);
      border: 2px solid rgba(148, 163, 184, 0.25);
      box-shadow: 0 30px 90px rgba(0,0,0,0.65);
      overflow: hidden;
      text-align: left;
    }}
    .ui-header {{
      padding: 22px 32px;
      background: rgba(30, 41, 59, 0.75);
      border-bottom: 1px solid rgba(148, 163, 184, 0.18);
      display: flex;
      align-items: center;
      gap: 14px;
      font-size: 26px;
      font-weight: 700;
      color: #94a3b8;
    }}
    .win-dot {{ width: 16px; height: 16px; border-radius: 50%; }}
    .ui-body {{
      padding: 36px 36px;
      display: flex;
      flex-direction: column;
      gap: 24px;
    }}
    .prompt-bad {{
      padding: 24px 28px;
      border-radius: 24px;
      background: rgba(239, 68, 68, 0.14);
      border: 2px solid rgba(248, 113, 113, 0.5);
      font-size: 34px;
      font-weight: 700;
      color: #fca5a5;
    }}
    .prompt-good {{
      padding: 28px 30px;
      border-radius: 24px;
      background: rgba(16, 185, 129, 0.15);
      border: 2px solid rgba(52, 211, 153, 0.7);
      font-size: 35px;
      line-height: 1.32;
      font-weight: 800;
      color: #ecfdf5;
    }}
    .prompt-good span {{ color: #34d399; }}

    /* Scene 2: Transform PDF -> 5 Steps */
    .flow-row {{
      width: 100%;
      display: flex;
      flex-direction: column;
      gap: 22px;
    }}
    .doc-pill {{
      padding: 26px 34px;
      border-radius: 26px;
      background: rgba(30, 41, 59, 0.85);
      border: 2px solid rgba(148, 163, 184, 0.3);
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-size: 36px;
      font-weight: 800;
    }}
    .arrow-down {{
      font-size: 54px;
      color: #38bdf8;
      font-weight: 900;
    }}
    .check-list {{
      width: 100%;
      padding: 32px 36px;
      border-radius: 32px;
      background: rgba(6, 182, 212, 0.12);
      border: 2px solid rgba(34, 211, 238, 0.55);
      display: flex;
      flex-direction: column;
      gap: 18px;
      text-align: left;
    }}
    .check-item {{
      font-size: 36px;
      font-weight: 800;
      color: #e0f2fe;
      display: flex;
      align-items: center;
      gap: 18px;
    }}
    .check-badge {{
      padding: 6px 16px;
      border-radius: 12px;
      background: #06b6d4;
      color: #030712;
      font-size: 28px;
      font-weight: 900;
    }}

    /* Scene 3: Critic Score Meter */
    .score-card {{
      width: 100%;
      padding: 42px 40px;
      border-radius: 40px;
      background: rgba(15, 23, 42, 0.88);
      border: 2px solid rgba(16, 185, 129, 0.55);
      box-shadow: 0 28px 80px rgba(16, 185, 129, 0.22);
      display: flex;
      flex-direction: column;
      gap: 26px;
      align-items: center;
    }}
    .score-big {{
      font-size: 138px;
      line-height: 1;
      font-weight: 900;
      color: #34d399;
      text-shadow: 0 0 50px rgba(52, 211, 153, 0.5);
    }}
    .meter-track {{
      width: 100%;
      height: 28px;
      border-radius: 999px;
      background: rgba(255,255,255,0.12);
      overflow: hidden;
    }}
    #meter-fill {{
      height: 100%;
      width: 42%;
      border-radius: 999px;
      background: linear-gradient(90deg, #f59e0b, #10b981);
    }}
    .quote-box {{
      width: 100%;
      padding: 46px 42px;
      border-radius: 42px;
      background: linear-gradient(135deg, rgba(6, 182, 212, 0.2), rgba(99, 102, 241, 0.25));
      border: 3px solid rgba(56, 189, 248, 0.55);
      display: flex;
      flex-direction: column;
      gap: 28px;
      align-items: center;
    }}
    .cta-btn {{
      padding: 24px 52px;
      border-radius: 999px;
      background: #10b981;
      color: #030712;
      font-size: 38px;
      font-weight: 900;
      text-transform: uppercase;
      letter-spacing: 0.04em;
    }}

    /* Subtítulos karaoke */
    .caption-zone {{
      position: absolute;
      left: 52px;
      right: 52px;
      bottom: 145px;
      min-height: 205px;
      display: flex;
      align-items: center;
      justify-content: center;
      z-index: 60;
    }}
    .caption-box {{
      padding: 26px 40px;
      border-radius: 30px;
      background: rgba(3, 7, 18, 0.88);
      border: 2px solid rgba(56, 189, 248, 0.32);
      box-shadow: 0 20px 60px rgba(0, 0, 0, 0.72);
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
      color: #38bdf8;
      transform: scale(1.1);
    }}
  </style>
</head>
<body>
  <div
    id="root"
    data-composition-id="reel-ia-trucos"
    data-start="0"
    data-duration="{duration}"
    data-width="1080"
    data-height="1920"
    data-fps="30"
  >
    <div class="clip" data-start="0" data-duration="{duration}" data-track-index="0">
      <div class="tech-grid"></div>
      <div class="mesh" id="mesh-1"></div>
      <div class="mesh" id="mesh-2"></div>
    </div>

    <div class="clip" data-start="0" data-duration="{duration}" data-track-index="2">
      <div class="top-hud">
        <div class="progress-bg"><div id="progress-fill"></div></div>
        <div class="brand-row">
          <div class="chip"><span class="dot-live"></span> IA EN LA PRÁCTICA</div>
          <div class="chip" id="step-chip">3 TRUCOS</div>
        </div>
      </div>
    </div>

    <div class="clip" data-start="0" data-duration="{duration}" data-track-index="1">
      <!-- HOOK -->
      <section class="scene" id="sc-0">
        <div class="tag">DEJA DE USARLA COMO GOOGLE</div>
        <h1 class="hero-title">3 TRUCOS DE IA QUE PARECEN TRAMPA</h1>
        <p class="hero-sub">Aprovecha el 90% de su poder que casi nadie usa</p>
      </section>

      <!-- TRUCO 1 -->
      <section class="scene" id="sc-1">
        <div class="tag">TRUCO 01 • PROMPT DE EXPERTO</div>
        <div class="ui-window">
          <div class="ui-header">
            <span class="win-dot" style="background:#ef4444;"></span>
            <span class="win-dot" style="background:#f59e0b;"></span>
            <span class="win-dot" style="background:#22c55e;"></span>
            <span>AI Prompt Studio</span>
          </div>
          <div class="ui-body">
            <div class="prompt-bad" id="p-bad">✕ "Dame ideas para mi negocio"</div>
            <div class="prompt-good" id="p-good">
              ✓ "<span>Actúa como experto</span> en este tema, mi objetivo es X, y <span>hazme 3 preguntas</span> antes de responder."
            </div>
          </div>
        </div>
      </section>

      <!-- TRUCO 2 -->
      <section class="scene" id="sc-2">
        <div class="tag">TRUCO 02 • RESUMEN ACCIONABLE</div>
        <div class="flow-row">
          <div class="doc-pill">
            <span>PDF 100 págs / Video 2h</span>
            <span style="color:#f87171;">2 HORAS</span>
          </div>
          <div class="arrow-down">↓</div>
          <div class="check-list" id="checklist">
            <div class="check-item"><span class="check-badge">01</span> 5 ideas clave al grano</div>
            <div class="check-item"><span class="check-badge">02</span> Errores ocultos que evitar</div>
            <div class="check-item"><span class="check-badge">03</span> Plan de acción en 5 pasos</div>
          </div>
        </div>
      </section>

      <!-- TRUCO 3 -->
      <section class="scene" id="sc-3">
        <div class="tag">TRUCO 03 • MODO CRÍTICO</div>
        <div class="score-card">
          <div style="font-size:34px;font-weight:800;color:#94a3b8;letter-spacing:0.08em;">CALIDAD DE TU ENTREGA</div>
          <div class="score-big" id="score-val">42%</div>
          <div class="meter-track"><div id="meter-fill"></div></div>
          <div class="hero-sub" style="font-size:36px;color:#d1fae5;">
            "Critica esto sin piedad como mi cliente más exigente y dime qué mejorar"
          </div>
        </div>
      </section>

      <!-- OUTRO -->
      <section class="scene" id="sc-4">
        <div class="quote-box">
          <div class="tag">GUÁRDALO HOY</div>
          <h2 class="hero-title" style="font-size:78px;">NO TE REEMPLAZA LA IA</h2>
          <p class="hero-sub" style="color:#e2e8f0;font-size:44px;">Te reemplaza quien sí la sabe usar</p>
          <div class="cta-btn" id="cta-btn">GUARDA Y PRUÉBALO HOY</div>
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
    const CAPTION_CHUNKS = {chunks_json};
    const captionLine = document.getElementById("caption-line");
    const stepChip = document.getElementById("step-chip");
    const scoreVal = document.getElementById("score-val");

    function renderCaption(chunkIndex, activeWordIdx) {{
      const chunk = CAPTION_CHUNKS[chunkIndex];
      if (!chunk) {{
        captionLine.innerHTML = "";
        return;
      }}
      captionLine.innerHTML = chunk.words
        .map((w, idx) => `<span class="cap-word${{idx === activeWordIdx ? ' active' : ''}}">${{w.word}}</span>`)
        .join("");
    }}

    window.__timelines = window.__timelines || {{}};
    const tl = gsap.timeline({{ paused: true }});

    tl.to("#progress-fill", {{ width: "100%", duration: {duration}, ease: "none" }}, 0);
    tl.to("#mesh-1", {{ x: -160, y: 240, duration: {duration / 2:.2f}, yoyo: true, repeat: 1, ease: "sine.inOut" }}, 0);
    tl.to("#mesh-2", {{ x: 180, y: -200, duration: {duration / 2:.2f}, yoyo: true, repeat: 1, ease: "sine.inOut" }}, 0);

    function showScene(sel, start, end, c1, c2) {{
      tl.to("#mesh-1", {{ backgroundColor: c1, duration: 0.6 }}, start);
      tl.to("#mesh-2", {{ backgroundColor: c2, duration: 0.6 }}, start);
      tl.fromTo(sel, {{ opacity: 0, y: 65, scale: 0.94 }}, {{ opacity: 1, y: 0, scale: 1, duration: 0.45, ease: "power3.out" }}, start);
      if (end < {duration} - 0.1) {{
        tl.to(sel, {{ opacity: 0, y: -45, scale: 0.96, duration: 0.3, ease: "power2.in" }}, end - 0.28);
      }}
    }}

    showScene("#sc-0", {s0}, {s1}, "#06b6d4", "#6366f1");
    showScene("#sc-1", {s1}, {s2}, "#0ea5e9", "#10b981");
    showScene("#sc-2", {s2}, {s3}, "#38bdf8", "#8b5cf6");
    showScene("#sc-3", {s3}, {s4}, "#10b981", "#06b6d4");
    showScene("#sc-4", {s4}, {duration}, "#6366f1", "#10b981");

    // Micro-animaciones por escena
    tl.fromTo("#p-good", {{ y: 30, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.55, ease: "power3.out" }}, {s1 + 1.4:.2f});
    tl.fromTo("#checklist .check-item", {{ x: -40, opacity: 0 }}, {{ x: 0, opacity: 1, duration: 0.4, stagger: 0.35, ease: "power2.out" }}, {s2 + 1.2:.2f});

    // Animación del medidor 42% -> 96% en escena 3
    const scoreObj = {{ val: 42 }};
    tl.to(scoreObj, {{
      val: 96,
      duration: 2.2,
      ease: "power2.out",
      onUpdate: () => {{ scoreVal.textContent = Math.round(scoreObj.val) + "%"; }}
    }}, {s3 + 1.0:.2f});
    tl.to("#meter-fill", {{ width: "96%", duration: 2.2, ease: "power2.out" }}, {s3 + 1.0:.2f});

    tl.to("#cta-btn", {{ scale: 1.07, duration: 0.55, repeat: 10, yoyo: true, ease: "sine.inOut" }}, {s4 + 0.5:.2f});

    // Driver determinista de HUD + subtítulos
    const state = {{ t: 0 }};
    tl.to(state, {{
      t: {duration},
      duration: {duration},
      ease: "none",
      onUpdate: () => {{
        const now = state.t;
        if (now < {s1}) stepChip.textContent = "3 TRUCOS";
        else if (now < {s2}) stepChip.textContent = "01 / 03";
        else if (now < {s3}) stepChip.textContent = "02 / 03";
        else if (now < {s4}) stepChip.textContent = "03 / 03";
        else stepChip.textContent = "GUÁRDALO";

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

    window.__timelines["reel-ia-trucos"] = tl;
  </script>
</body>
</html>
"""
    out_html.write_text(doc, encoding="utf-8")


def generate_tech_bgm(output_wav: Path, duration: float) -> None:
    ffmpeg = get_ffmpeg_path()
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    # Pulso electrónico tech limpio (Am9)
    expr = (
        "(0.22*sin(2*PI*55.00*t)+0.16*sin(2*PI*110.00*t)+0.12*sin(2*PI*164.81*t)+0.09*sin(2*PI*246.94*t))"
        "*(0.72+0.28*sin(2*PI*2.0*t))"
    )
    fade_out = max(0.0, duration - 2.0)
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"aevalsrc={expr}:s=44100:d={duration:.2f}",
            "-af",
            f"lowpass=f=820,afade=t=in:st=0:d=1.0,afade=t=out:st={fade_out:.2f}:d=2.0",
            "-ac",
            "2",
            str(output_wav),
        ],
        check=True,
        capture_output=True,
        text=True,
    )


def main() -> None:
    base = "reel_ia_trucos_alex"
    audio_voice = Path("assets/audio") / f"{base}.mp3"
    bgm_wav = Path("assets/audio") / f"bgm_{base}.wav"
    subs_dir = Path("assets/subtitulos")
    comp_html = Path("compositions") / f"{base}.html"
    raw_mp4 = Path("assets") / f"{base}_sin_audio.mp4"
    final_mp4 = Path("exportados") / f"{base}.mp4"

    print(f"1/5 Generando locución con Edge TTS ({VOICE})...")
    asyncio.run(synthesize(SCRIPT_TEXT, audio_voice, VOICE, RATE, "+0Hz", save_subtitles=True))
    audio_dur = probe_info(audio_voice)["duration"]
    duration = round(math.ceil(audio_dur * 10) / 10 + 0.2, 1)
    print(f"    Audio listo: {audio_dur:.2f}s (video: {duration}s)")

    print("2/5 Transcribiendo con Whisper (base)...")
    w_res = transcribe_file(audio_voice, subs_dir, model_size="base", language="es")
    w_data = json.loads(Path(w_res["json"]).read_text(encoding="utf-8"))
    words = [
        {"word": w["word"].strip(), "start": float(w["start"]), "end": float(w["end"])}
        for w in w_data.get("words", [])
        if w["word"].strip()
    ]
    starts = detect_scene_starts(w_data.get("segments", []), duration)
    chunks = group_caption_chunks(words, chunk_size=3)
    print(f"    Escenas detectadas: {starts} | {len(words)} palabras")

    print("3/5 Construyendo composición HyperFrames estilo tech...")
    build_ai_html(chunks, starts, duration, comp_html)

    print("4/5 Generando base musical tech y renderizando con HyperFrames...")
    generate_tech_bgm(bgm_wav, duration)
    env = build_env_with_ffmpeg()
    subprocess.run(
        ["npx.cmd", "hyperframes", "render", "-c", str(comp_html), "-o", str(raw_mp4), "--fps", "30"],
        check=True,
        env=env,
    )

    print("5/5 Mezclando video + voz + base tech con FFmpeg...")
    mux_media(raw_mp4, audio_voice, final_mp4, bgm_path=bgm_wav, bgm_volume=0.14)
    info = probe_info(final_mp4)
    print("\nVIDEO DE IA LISTO:")
    print(json.dumps(info, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
