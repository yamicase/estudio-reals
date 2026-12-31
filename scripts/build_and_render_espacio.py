"""Genera el Reel espacial completo para cualquier voz Edge TTS: TTS -> Whisper -> HyperFrames -> FFmpeg."""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import subprocess
from pathlib import Path

from ffmpeg_utils import build_env_with_ffmpeg, get_ffmpeg_path
from media import mux_media, probe_info
from transcribe import transcribe_file
from tts import synthesize

SCRIPT_TEXT = (
    "Cinco datos del espacio que parecen pura ciencia ficción, pero son cien por ciento reales. "
    "Número uno: en los planetas Neptuno y Urano literalmente llueven diamantes. "
    "La presión extrema en sus atmósferas comprime el carbono hasta convertirlo en cristales gigantes que caen hacia el núcleo. "
    "Número dos: un solo día en Venus dura más que un año entero en Venus. "
    "Gira tan lento sobre su propio eje que completa una vuelta alrededor del Sol antes de terminar un solo giro. "
    "Número tres: una cucharadita de una estrella de neutrones pesaría cerca de mil millones de toneladas en la Tierra, "
    "casi lo mismo que el monte Everest entero comprimido en una sola cuchara. "
    "Número cuatro: en el espacio existe una nube gigante llamada Sagitario B dos, "
    "que contiene miles de millones de litros de alcohol y compuestos con aroma a frambuesas. "
    "Y número cinco: las huellas que dejaron los astronautas en la Luna seguirán ahí por millones de años, "
    "porque no hay viento ni agua que pueda borrarlas. "
    "Si te voló la cabeza alguno de estos datos, guarda este video y síguenos para más curiosidades del universo."
)

WORD_FIXES = {
    "netuno": "Neptuno",
    "urano": "Urano",
    "extreme": "extrema",
    "veré": "Everest",
    "col": "alcohol",
    "siguenos": "síguenos",
    "vídeo": "video",
    "sol": "Sol",
    "luna": "Luna",
    "tierra": "Tierra",
    "tierra,": "Tierra,",
}


def load_clean_words(whisper_json: Path) -> tuple[list[dict], list[dict]]:
    data = json.loads(whisper_json.read_text(encoding="utf-8"))
    words = []
    for w in data.get("words", []):
        txt = w["word"].strip()
        if not txt:
            continue
        low = txt.lower()
        if low in WORD_FIXES:
            txt = WORD_FIXES[low]
        if words and words[-1]["word"] == "Everest" and low == "este":
            continue
        if words and words[-1]["word"].lower() == "del" and low == "alcohol":
            words[-1]["word"] = "de"
        words.append(
            {
                "word": txt,
                "start": float(w["start"]),
                "end": float(w["end"]),
            }
        )
    return words, data.get("segments", [])


def detect_scene_starts(segments: list[dict], duration: float) -> list[float]:
    """Detecta los inicios de las 7 escenas (hook, 1..5, outro) a partir de Whisper."""
    defaults = [0.0, duration * 0.088, duration * 0.27, duration * 0.44, duration * 0.61, duration * 0.76, duration * 0.89]
    starts = list(defaults)

    def find_seg(keywords: list[str], min_t: float) -> float | None:
        for seg in segments:
            t = float(seg.get("start", 0.0))
            if t < min_t:
                continue
            txt = seg.get("text", "").lower()
            if any(k in txt for k in keywords):
                return max(0.0, round(t - 0.25, 2))
        return None

    cues = [
        (["número 1", "número uno", "neptuno", "netuno"], 2.5),
        (["número 2", "número dos", "venus"], 10.0),
        (["número 3", "número tres", "cucharadita", "neutrones"], 18.0),
        (["número 4", "número cuatro", "sagitario"], 28.0),
        (["número 5", "número cinco", "huellas"], 38.0),
        (["si te voló", "guarda este", "alguno de estos"], 45.0),
    ]
    prev = 0.0
    for idx, (kws, min_t) in enumerate(cues, start=1):
        found = find_seg(kws, max(min_t, prev + 2.0))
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
        if not grp:
            continue
        chunks.append(
            {
                "start": grp[0]["start"],
                "end": grp[-1]["end"],
                "words": grp,
            }
        )
    return chunks


def build_html(chunks: list[dict], starts: list[float], duration: float, comp_id: str, out_html: Path) -> None:
    out_html.parent.mkdir(parents=True, exist_ok=True)
    chunks_json = json.dumps(chunks, ensure_ascii=False)
    s0, s1, s2, s3, s4, s5, s6 = starts

    stars_html = []
    for i in range(45):
        x = (i * 197 + 43) % 1040 + 20
        y = (i * 313 + 71) % 1840 + 40
        size = 3 + (i % 5) * 2
        opacity = 0.25 + (i % 4) * 0.18
        stars_html.append(
            f'<div class="star" id="star-{i}" style="left:{x}px;top:{y}px;width:{size}px;height:{size}px;opacity:{opacity:.2f};"></div>'
        )
    stars_markup = "\n      ".join(stars_html)

    diamonds_html = []
    for i in range(14):
        x = 120 + (i * 63) % 840
        size = 20 + (i % 4) * 10
        diamonds_html.append(
            f'<div class="diamond" id="dm-{i}" style="left:{x}px;width:{size}px;height:{size}px;"></div>'
        )
    diamonds_markup = "\n        ".join(diamonds_html)

    doc = f"""<!doctype html>
<html lang="es">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=1080, height=1920" />
  <title>5 Datos del Espacio — {comp_id}</title>
  <script src="https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"></script>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      margin: 0;
      background: #040712;
      font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
      color: #ffffff;
      overflow: hidden;
    }}
    #root {{
      position: relative;
      width: 1080px;
      height: 1920px;
      overflow: hidden;
      background: #050816;
    }}
    .clip {{ position: absolute; inset: 0; }}
    #bg-gradient {{
      position: absolute;
      inset: 0;
      background: radial-gradient(circle at 50% 25%, #1e1b4b 0%, #090d1f 55%, #03050c 100%);
    }}
    .orb {{
      position: absolute;
      border-radius: 50%;
      filter: blur(120px);
      opacity: 0.48;
    }}
    #orb-a {{ width: 740px; height: 740px; background: #4f46e5; top: -160px; right: -180px; }}
    #orb-b {{ width: 680px; height: 680px; background: #db2777; bottom: 120px; left: -200px; }}
    .star {{
      position: absolute;
      border-radius: 50%;
      background: #ffffff;
      box-shadow: 0 0 12px rgba(255,255,255,0.85);
    }}
    .progress-track {{
      position: absolute;
      top: 56px;
      left: 64px;
      right: 64px;
      height: 10px;
      border-radius: 999px;
      background: rgba(255,255,255,0.14);
      overflow: hidden;
      z-index: 40;
    }}
    #progress-fill {{
      height: 100%;
      width: 0%;
      border-radius: 999px;
      background: linear-gradient(90deg, #38bdf8, #a855f7, #fde047);
    }}
    .brand-pill {{
      position: absolute;
      top: 96px;
      left: 50%;
      transform: translateX(-50%);
      padding: 14px 34px;
      border-radius: 999px;
      background: rgba(15, 23, 42, 0.7);
      border: 2px solid rgba(255, 255, 255, 0.18);
      font-size: 28px;
      font-weight: 700;
      letter-spacing: 0.12em;
      text-transform: uppercase;
      color: #cbd5e1;
      z-index: 35;
    }}
    .scene {{
      position: absolute;
      inset: 190px 72px 460px 72px;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      text-align: center;
      gap: 34px;
      opacity: 0;
      z-index: 20;
    }}
    .num-badge {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      padding: 14px 36px;
      border-radius: 999px;
      font-size: 36px;
      font-weight: 900;
      letter-spacing: 0.1em;
      text-transform: uppercase;
      background: rgba(255,255,255,0.12);
      border: 2px solid rgba(255,255,255,0.3);
      color: #fde047;
    }}
    .scene-title {{
      font-size: 92px;
      line-height: 1.04;
      font-weight: 900;
      letter-spacing: -0.03em;
      text-shadow: 0 12px 40px rgba(0,0,0,0.55);
    }}
    .scene-sub {{
      font-size: 42px;
      line-height: 1.3;
      color: #cbd5e1;
      font-weight: 600;
      max-width: 860px;
    }}
    .visual-stage {{
      position: relative;
      width: 440px;
      height: 440px;
      display: grid;
      place-items: center;
      margin: 8px 0;
    }}
    .planet-neptune {{
      width: 310px;
      height: 310px;
      border-radius: 50%;
      background: radial-gradient(circle at 30% 28%, #7dd3fc 0%, #2563eb 45%, #1e1b4b 92%);
      box-shadow: 0 0 90px rgba(56, 189, 248, 0.55), inset -35px -35px 60px rgba(0,0,0,0.55);
    }}
    .diamond {{
      position: absolute;
      top: -60px;
      background: linear-gradient(135deg, #ffffff 0%, #67e8f9 55%, #38bdf8 100%);
      transform: rotate(45deg);
      box-shadow: 0 0 24px rgba(103, 232, 249, 0.9);
      opacity: 0;
    }}
    .planet-venus {{
      width: 270px;
      height: 270px;
      border-radius: 50%;
      background: radial-gradient(circle at 32% 30%, #fef08a 0%, #f59e0b 48%, #7c2d12 95%);
      box-shadow: 0 0 95px rgba(245, 158, 11, 0.55), inset -30px -30px 50px rgba(0,0,0,0.45);
    }}
    .orbit-ring {{
      position: absolute;
      width: 410px;
      height: 410px;
      border-radius: 50%;
      border: 5px dashed rgba(253, 224, 71, 0.55);
    }}
    .orbit-dot {{
      position: absolute;
      top: -16px;
      left: 50%;
      transform: translateX(-50%);
      width: 32px;
      height: 32px;
      border-radius: 50%;
      background: #fde047;
      box-shadow: 0 0 26px #fde047;
    }}
    .neutron-core {{
      width: 200px;
      height: 200px;
      border-radius: 50%;
      background: radial-gradient(circle, #ffffff 0%, #c084fc 45%, #4c1d95 85%);
      box-shadow: 0 0 110px #c084fc, 0 0 40px #ffffff;
    }}
    .neutron-pulse {{
      position: absolute;
      width: 220px;
      height: 220px;
      border-radius: 50%;
      border: 6px solid rgba(216, 180, 254, 0.8);
    }}
    .stat-pill {{
      padding: 20px 44px;
      border-radius: 28px;
      background: rgba(168, 85, 247, 0.22);
      border: 3px solid rgba(216, 180, 254, 0.65);
      font-size: 46px;
      font-weight: 900;
      color: #f5d0fe;
    }}
    .nebula-cloud {{
      width: 340px;
      height: 340px;
      border-radius: 44% 56% 62% 38% / 48% 42% 58% 52%;
      background: radial-gradient(circle at 35% 35%, #fda4af 0%, #ec4899 42%, #7e22ce 78%, rgba(15,23,42,0) 100%);
      filter: blur(8px);
      box-shadow: 0 0 110px rgba(236, 72, 153, 0.7);
    }}
    .planet-moon {{
      width: 310px;
      height: 310px;
      border-radius: 50%;
      background: radial-gradient(circle at 32% 28%, #f8fafc 0%, #94a3b8 55%, #334155 95%);
      box-shadow: 0 0 85px rgba(226, 232, 240, 0.45), inset -36px -36px 55px rgba(15, 23, 42, 0.55);
      position: relative;
    }}
    .crater {{
      position: absolute;
      border-radius: 50%;
      background: rgba(51, 65, 85, 0.35);
      box-shadow: inset 4px 4px 10px rgba(15, 23, 42, 0.45);
    }}
    .cta-card {{
      padding: 44px 56px;
      border-radius: 44px;
      background: linear-gradient(135deg, rgba(79, 70, 229, 0.35), rgba(236, 72, 153, 0.35));
      border: 3px solid rgba(255, 255, 255, 0.35);
      box-shadow: 0 30px 80px rgba(0, 0, 0, 0.5);
      display: flex;
      flex-direction: column;
      gap: 24px;
      align-items: center;
    }}
    .cta-btn {{
      padding: 24px 56px;
      border-radius: 999px;
      background: #fde047;
      color: #090d1f;
      font-size: 42px;
      font-weight: 900;
      letter-spacing: 0.04em;
      text-transform: uppercase;
    }}
    .caption-zone {{
      position: absolute;
      left: 56px;
      right: 56px;
      bottom: 165px;
      min-height: 210px;
      display: flex;
      align-items: center;
      justify-content: center;
      z-index: 50;
    }}
    .caption-box {{
      padding: 28px 42px;
      border-radius: 34px;
      background: rgba(5, 8, 22, 0.82);
      border: 2px solid rgba(255, 255, 255, 0.22);
      box-shadow: 0 20px 60px rgba(0, 0, 0, 0.65);
      text-align: center;
      max-width: 960px;
    }}
    #caption-line {{
      font-size: 58px;
      line-height: 1.28;
      font-weight: 900;
      letter-spacing: 0.01em;
      text-transform: uppercase;
      display: flex;
      flex-wrap: wrap;
      justify-content: center;
      column-gap: 26px;
      row-gap: 10px;
    }}
    .cap-word {{
      display: inline-block;
      padding: 0 6px;
      color: #ffffff;
      text-shadow: 0 6px 18px rgba(0,0,0,0.85);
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
    data-composition-id="{comp_id}"
    data-start="0"
    data-duration="{duration}"
    data-width="1080"
    data-height="1920"
    data-fps="30"
  >
    <div class="clip" data-start="0" data-duration="{duration}" data-track-index="0">
      <div id="bg-gradient"></div>
      <div class="orb" id="orb-a"></div>
      <div class="orb" id="orb-b"></div>
      {stars_markup}
    </div>

    <div class="clip" data-start="0" data-duration="{duration}" data-track-index="2">
      <div class="progress-track"><div id="progress-fill"></div></div>
      <div class="brand-pill">ESTUDIO REALS • COSMOS</div>
    </div>

    <div class="clip" data-start="0" data-duration="{duration}" data-track-index="1">
      <section class="scene" id="scene-hook">
        <div class="num-badge">100% REAL</div>
        <h1 class="scene-title" style="font-size:108px;">5 DATOS DEL ESPACIO</h1>
        <p class="scene-sub">Que parecen ciencia ficción, pero son reales</p>
      </section>

      <section class="scene" id="scene-1">
        <div class="num-badge">DATO 01</div>
        <div class="visual-stage">
          <div class="planet-neptune" id="neptune"></div>
          {diamonds_markup}
        </div>
        <h2 class="scene-title">LLUEVEN DIAMANTES</h2>
        <p class="scene-sub">Neptuno y Urano comprimen carbono en cristales gigantes</p>
      </section>

      <section class="scene" id="scene-2">
        <div class="num-badge">DATO 02</div>
        <div class="visual-stage">
          <div class="orbit-ring" id="venus-orbit"><div class="orbit-dot"></div></div>
          <div class="planet-venus" id="venus"></div>
        </div>
        <h2 class="scene-title">1 DÍA &gt; 1 AÑO</h2>
        <p class="scene-sub">Venus rota más lento de lo que orbita al Sol</p>
      </section>

      <section class="scene" id="scene-3">
        <div class="num-badge">DATO 03</div>
        <div class="visual-stage">
          <div class="neutron-pulse" id="np-1"></div>
          <div class="neutron-pulse" id="np-2"></div>
          <div class="neutron-core" id="neutron"></div>
        </div>
        <h2 class="scene-title">ESTRELLA DE NEUTRONES</h2>
        <div class="stat-pill">1,000,000,000 TONELADAS</div>
      </section>

      <section class="scene" id="scene-4">
        <div class="num-badge">DATO 04</div>
        <div class="visual-stage">
          <div class="nebula-cloud" id="nebula"></div>
        </div>
        <h2 class="scene-title">SAGITARIO B2</h2>
        <p class="scene-sub">Una nube espacial gigante con aroma a frambuesas</p>
      </section>

      <section class="scene" id="scene-5">
        <div class="num-badge">DATO 05</div>
        <div class="visual-stage">
          <div class="planet-moon" id="moon">
            <div class="crater" style="width:74px;height:74px;top:64px;left:58px;"></div>
            <div class="crater" style="width:52px;height:52px;top:175px;left:180px;"></div>
            <div class="crater" style="width:40px;height:40px;top:98px;left:210px;"></div>
          </div>
        </div>
        <h2 class="scene-title">HUELLAS ETERNAS</h2>
        <p class="scene-sub">Sin viento ni agua, durarán millones de años</p>
      </section>

      <section class="scene" id="scene-outro">
        <div class="cta-card" id="cta-card">
          <div class="num-badge">¿CUÁL TE SORPRENDIÓ MÁS?</div>
          <h2 class="scene-title" style="font-size:86px;">GUARDA ESTE VIDEO</h2>
          <div class="cta-btn" id="cta-btn">SÍGUENOS PARA MÁS</div>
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

    function renderCaptionAt(chunkIndex, activeWordIdx) {{
      const chunk = CAPTION_CHUNKS[chunkIndex];
      if (!chunk) {{
        captionLine.innerHTML = "";
        return;
      }}
      captionLine.innerHTML = chunk.words
        .map((w, idx) => {{
          const cls = idx === activeWordIdx ? "cap-word active" : "cap-word";
          return `<span class="${{cls}}">${{w.word}}</span>`;
        }})
        .join("");
    }}

    window.__timelines = window.__timelines || {{}};
    const tl = gsap.timeline({{ paused: true }});

    tl.to("#progress-fill", {{ width: "100%", duration: {duration}, ease: "none" }}, 0);
    tl.to("#orb-a", {{ x: -180, y: 260, duration: {duration / 2:.2f}, ease: "sine.inOut", yoyo: true, repeat: 1 }}, 0);
    tl.to("#orb-b", {{ x: 200, y: -220, duration: {duration / 2:.2f}, ease: "sine.inOut", yoyo: true, repeat: 1 }}, 0);

    for (let i = 0; i < 45; i++) {{
      tl.to(`#star-${{i}}`, {{
        opacity: i % 2 === 0 ? 1 : 0.15,
        duration: 1.5 + (i % 4) * 0.6,
        repeat: 22,
        yoyo: true,
        ease: "sine.inOut"
      }}, (i % 7) * 0.2);
    }}

    function showScene(id, start, end, orbColorA, orbColorB) {{
      tl.to("#orb-a", {{ backgroundColor: orbColorA, duration: 0.8 }}, start);
      tl.to("#orb-b", {{ backgroundColor: orbColorB, duration: 0.8 }}, start);
      tl.fromTo(id, {{ opacity: 0, y: 70, scale: 0.94 }}, {{ opacity: 1, y: 0, scale: 1, duration: 0.55, ease: "power3.out" }}, start);
      if (end < {duration}) {{
        tl.to(id, {{ opacity: 0, y: -50, scale: 0.96, duration: 0.4, ease: "power2.in" }}, end - 0.35);
      }}
    }}

    showScene("#scene-hook", {s0}, {s1}, "#4f46e5", "#ec4899");
    showScene("#scene-1", {s1}, {s2}, "#0284c7", "#38bdf8");
    showScene("#scene-2", {s2}, {s3}, "#d97706", "#ef4444");
    showScene("#scene-3", {s3}, {s4}, "#7c3aed", "#c084fc");
    showScene("#scene-4", {s4}, {s5}, "#db2777", "#9333ea");
    showScene("#scene-5", {s5}, {s6}, "#475569", "#0ea5e9");
    showScene("#scene-outro", {s6}, {duration}, "#4f46e5", "#f59e0b");

    tl.to("#neptune", {{ y: -18, duration: 2.6, repeat: 4, yoyo: true, ease: "sine.inOut" }}, {s1});
    for (let i = 0; i < 14; i++) {{
      const dStart = {s1} + 0.2 + (i * 0.72);
      tl.fromTo(`#dm-${{i}}`,
        {{ y: -40, opacity: 0, rotation: 45 }},
        {{ y: 460, opacity: 0.95, rotation: 225, duration: 1.8, ease: "power1.in" }},
        dStart
      );
      tl.to(`#dm-${{i}}`, {{ opacity: 0, duration: 0.25 }}, dStart + 1.55);
    }}

    tl.to("#venus-orbit", {{ rotation: 360, duration: {max(4.0, s3 - s2 - 0.2):.2f}, ease: "none" }}, {s2});
    tl.to("#venus", {{ scale: 1.06, duration: 2.5, repeat: 3, yoyo: true, ease: "sine.inOut" }}, {s2});

    tl.fromTo("#np-1", {{ scale: 0.9, opacity: 0.9 }}, {{ scale: 2.1, opacity: 0, duration: 1.6, repeat: 6, ease: "power2.out" }}, {s3});
    tl.fromTo("#np-2", {{ scale: 0.9, opacity: 0.9 }}, {{ scale: 2.1, opacity: 0, duration: 1.6, repeat: 6, ease: "power2.out" }}, {s3 + 0.8:.2f});

    tl.to("#nebula", {{ rotation: 45, scale: 1.12, duration: 4.5, repeat: 1, yoyo: true, ease: "sine.inOut" }}, {s4});
    tl.to("#moon", {{ y: -22, rotation: 8, duration: 3.8, repeat: 1, yoyo: true, ease: "sine.inOut" }}, {s5});
    tl.to("#cta-btn", {{ scale: 1.07, duration: 0.65, repeat: 9, yoyo: true, ease: "sine.inOut" }}, {s6 + 0.4:.2f});

    const state = {{ t: 0 }};
    tl.to(state, {{
      t: {duration},
      duration: {duration},
      ease: "none",
      onUpdate: () => {{
        const now = state.t;
        let foundChunk = -1;
        let foundWord = -1;
        for (let c = 0; c < CAPTION_CHUNKS.length; c++) {{
          const ch = CAPTION_CHUNKS[c];
          if (now >= ch.start - 0.05 && now <= ch.end + 0.35) {{
            foundChunk = c;
            for (let wi = 0; wi < ch.words.length; wi++) {{
              if (now >= ch.words[wi].start - 0.03) {{
                foundWord = wi;
              }}
            }}
            break;
          }}
        }}
        renderCaptionAt(foundChunk, foundWord);
      }}
    }}, 0);

    window.__timelines["{comp_id}"] = tl;
  </script>
</body>
</html>
"""
    out_html.write_text(doc, encoding="utf-8")


def generate_ambient_bgm(output_wav: Path, duration: float) -> None:
    ffmpeg = get_ffmpeg_path()
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    expr = (
        "0.22*sin(2*PI*73.42*t)"
        "+0.18*sin(2*PI*110.00*t)"
        "+0.14*sin(2*PI*174.61*t)"
        "+0.10*sin(2*PI*261.63*t)"
        "+0.08*sin(2*PI*329.63*t)*(0.5+0.5*sin(2*PI*0.18*t))"
    )
    fade_out_start = max(0.0, duration - 2.5)
    af = f"lowpass=f=850,afade=t=in:st=0:d=1.8,afade=t=out:st={fade_out_start:.2f}:d=2.5"
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"aevalsrc={expr}:s=44100:d={duration:.2f}",
            "-af",
            af,
            str(output_wav),
        ],
        check=True,
        capture_output=True,
        text=True,
    )


def render_hyperframes(composition: Path, output_mp4: Path) -> None:
    env = build_env_with_ffmpeg()
    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "npx.cmd",
            "hyperframes",
            "render",
            "-c",
            str(composition),
            "-o",
            str(output_mp4),
            "--fps",
            "30",
        ],
        check=True,
        env=env,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Genera el Reel espacial completo con cualquier voz Edge TTS.")
    parser.add_argument("--voice", "-v", default="es-PE-CamilaNeural", help="Voz Edge TTS.")
    parser.add_argument("--slug", "-s", default="camila", help="Sufijo de archivo.")
    parser.add_argument("--rate", default="+15%", help="Velocidad de voz Edge TTS.")
    args = parser.parse_args()

    base = f"reel_espacio_60s_{args.slug}"
    audio_voice = Path("assets/audio") / f"{base}.mp3"
    bgm_wav = Path("assets/audio") / f"bgm_{base}.wav"
    subs_dir = Path("assets/subtitulos")
    whisper_json = subs_dir / f"{base}.json"
    comp_html = Path("compositions") / f"{base}.html"
    raw_video = Path("assets") / f"{base}_sin_audio.mp4"
    final_video = Path("exportados") / f"{base}.mp4"

    print(f"1/5 Generando voz con Edge TTS ({args.voice})...")
    asyncio.run(
        synthesize(
            text=SCRIPT_TEXT,
            output_audio=audio_voice,
            voice=args.voice,
            rate=args.rate,
            pitch="+0Hz",
            save_subtitles=True,
        )
    )
    audio_dur = probe_info(audio_voice)["duration"]
    duration = round(math.ceil(audio_dur * 10) / 10 + 0.1, 1)
    print(f"    Audio listo: {audio_dur:.2f}s (video: {duration}s)")

    print("2/5 Transcribiendo con Whisper (base)...")
    transcribe_file(input_path=audio_voice, output_dir=subs_dir, model_size="base", language="es")

    print("3/5 Construyendo composición HyperFrames sincronizada...")
    words, segments = load_clean_words(whisper_json)
    starts = detect_scene_starts(segments, duration)
    chunks = group_caption_chunks(words, chunk_size=3)
    build_html(chunks, starts, duration, f"reel-espacio-{args.slug}", comp_html)
    print(f"    Escenas: {starts} | {len(words)} palabras")

    print("4/5 Generando música ambiental y renderizando con HyperFrames...")
    generate_ambient_bgm(bgm_wav, duration)
    render_hyperframes(comp_html, raw_video)

    print("5/5 Mezclando video + voz + música ambiental con FFmpeg...")
    mux_media(raw_video, audio_voice, final_video, bgm_path=bgm_wav, bgm_volume=0.14)
    info = probe_info(final_video)
    print("\nVIDEO FINAL LISTO:")
    print(json.dumps(info, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
