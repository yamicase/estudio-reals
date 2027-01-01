"""Generador de composición HyperFrames (1080x1920 @ 30fps) y ejecución de check/render.

Reutiliza los componentes instalados del catálogo oficial de HyperFrames en
compositions/components/ (vox-annotate, cta-close, vignette, badge-pop, blur-in,
caption-pill-karaoke, caption-editorial-emphasis, caption-kinetic-slam,
whip-pan-cut y zoom-through-transition) leyendo proyectos/<nombre>/guion.json
y estilos/<estilo>.json.
"""

from __future__ import annotations

import html
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from ffmpeg_utils import build_env_with_ffmpeg
from media import probe_info
from proyecto import ROOT_DIR
from ritmo_visual import normalize_scenes_for_composition

COMPONENTS_DIR = ROOT_DIR / "compositions" / "components"

CATALOG_DEPENDENCIES: dict[str, str] = {
    "caption-pill-karaoke": "compositions/components/caption-pill-karaoke.html",
    "caption-editorial-emphasis": "compositions/components/caption-editorial-emphasis.html",
    "caption-kinetic-slam": "compositions/components/caption-kinetic-slam.html",
    "blur-in": "compositions/components/blur-in.html",
    "whip-pan-cut": "compositions/components/whip-pan-cut.html",
    "zoom-through-transition": "compositions/components/zoom-through-transition.html",
    "vox-annotate": "compositions/components/vox-annotate.html",
    "badge-pop": "compositions/components/badge-pop.html",
    "vignette": "compositions/components/vignette.html",
    "cta-close": "compositions/components/cta-close.html",
}


def _pick_keyword(title_text: str) -> str:
    tokens = [t.strip(".,;:!?¡¿\"'") for t in title_text.split() if t.strip(".,;:!?¡¿\"'")]
    if not tokens:
        return ""
    candidates = [t for t in tokens if len(t) >= 5]
    return max(candidates, key=len) if candidates else tokens[-1]


def _extract_catalog_style(component_name: str) -> str:
    """Extrae el bloque <style> de un fragmento instalado en compositions/components/."""
    path = COMPONENTS_DIR / f"{component_name}.html"
    if not path.exists():
        return ""
    text = path.read_text(encoding="utf-8")
    styles = re.findall(r"<style>([\s\S]*?)</style>", text, flags=re.IGNORECASE)
    return "\n".join(s.strip() for s in styles)


def _verify_catalog_components(required: list[str]) -> list[str]:
    missing: list[str] = []
    verified: list[str] = []
    for name in dict.fromkeys(required):
        rel = CATALOG_DEPENDENCIES.get(name)
        if not rel:
            continue
        p = ROOT_DIR / rel
        if p.exists():
            verified.append(rel)
        else:
            missing.append(name)
    if missing:
        joined = " ".join(missing)
        raise FileNotFoundError(
            f"Faltan componentes del catálogo oficial de HyperFrames: {', '.join(missing)}. "
            f"Instálalos con: npx hyperframes add {joined} --no-clipboard"
        )
    return verified


def _stage_file(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() and dst.stat().st_size == src.stat().st_size and int(dst.stat().st_mtime) == int(src.stat().st_mtime):
        return
    shutil.copy2(src, dst)


def _stage_vox_annotate_9x16(dst: Path, estilo: dict) -> None:
    """Copia vox-annotate.html a 05_composicion/components/ y adapta su caja al lienzo 9:16 sin desbordar."""
    src = COMPONENTS_DIR / "vox-annotate.html"
    content = src.read_text(encoding="utf-8")
    colores = estilo["colores"]
    portrait_css = f"""
          /* Adaptacion 9:16 (sin modificar compositions/components/vox-annotate.html original) */
          #root {{ background: transparent !important; }}
          .va-clip {{
            align-items: start !important;
            padding-top: 280px !important;
          }}
          .va-stage {{
            max-width: 82cqw !important;
            padding: 72px 44px 36px !important;
            border-radius: 28px !important;
            background: {colores["superficie"]} !important;
            border: 2px solid {colores["borde"]} !important;
            box-shadow: 0 22px 54px rgba(0, 0, 0, 0.48) !important;
          }}
          .va-text {{ font-size: min(5.6cqw, 3.6cqh) !important; }}
          .va-anno {{
            left: 34% !important;
            bottom: calc(100% + 10px) !important;
            width: 170px !important;
            height: 54px !important;
          }}
          .va-note {{
            top: -12px !important;
            right: -6px !important;
            font-size: 28px !important;
            max-width: 280px !important;
          }}
        </style>"""
    content = content.replace("</style>", portrait_css, 1)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(content, encoding="utf-8")


def _build_titles_markup(
    titulos: list[dict],
    estilo: dict,
    comp_dir: Path,
    duration: float,
) -> tuple[str, list[dict]]:
    """Genera HTML para títulos activos, montando sub-composiciones del catálogo dentro de 05_composicion/components/."""
    html_parts: list[str] = []
    inline_titles: list[dict] = []
    nombre_estilo = estilo["nombre"]

    for idx, t in enumerate(titulos):
        if not t.get("activo", True):
            continue
        start = max(0.0, float(t.get("start", 0.0)))
        end = min(duration, float(t.get("end", start + 2.5)))
        dur = round(max(0.4, end - start), 3)
        texto = str(t.get("texto", "")).strip()
        subtexto = str(t.get("subtexto", "")).strip()
        comp = str(t.get("componente_catalogo", "badge-pop"))
        tid = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(t.get("id", f"titulo_{idx}")))

        if comp == "vox-annotate":
            _stage_vox_annotate_9x16(comp_dir / "components" / "vox-annotate.html", estilo)
            var_payload = {
                "text": texto,
                "keyword": _pick_keyword(texto),
                "note": subtexto or nombre_estilo.upper(),
                "style": "underline",
                "draw_at": round(min(0.45, dur * 0.25), 2),
                "accent": "green",
                "exit": "fade",
            }
            vars_attr = html.escape(json.dumps(var_payload, ensure_ascii=False), quote=True)
            html_parts.append(
                f"""    <div
      id="title-vox-{idx}"
      class="title-vox-host clip"
      data-composition-id="{tid}"
      data-composition-src="./components/vox-annotate.html"
      data-start="{start:.3f}"
      data-duration="{dur:.3f}"
      data-variable-values='{vars_attr}'
    ></div>"""
            )
        elif comp == "cta-close":
            _stage_file(COMPONENTS_DIR / "cta-close.html", comp_dir / "components" / "cta-close.html")
            var_payload = {
                "action_line": texto or "Guarda este reel",
                "button_label": subtexto or "Seguir ahora",
                "accent": "green",
                "exit": "none",
            }
            vars_attr = html.escape(json.dumps(var_payload, ensure_ascii=False), quote=True)
            html_parts.append(
                f"""    <div
      id="title-cta-{idx}"
      class="title-cta-host clip"
      data-composition-id="{tid}"
      data-composition-src="./components/cta-close.html"
      data-start="{start:.3f}"
      data-duration="{dur:.3f}"
      data-variable-values='{vars_attr}'
    ></div>"""
            )
            inline_titles.append({"idx": idx, "start": start, "end": end, "dur": dur, "is_cta": True})
        else:
            words_spans = "".join(f"<span>{html.escape(w)}</span>" for w in texto.split())
            badge_tag = html.escape((subtexto or nombre_estilo[:4]).upper()[:4])
            sub_label = html.escape(subtexto or nombre_estilo.upper())
            html_parts.append(
                f"""    <div id="title-wrap-{idx}" class="title-card-wrap">
      <div class="title-card">
        <div class="title-card-top">
          <div class="hf-transition-badge-pop title-badge-mini">
            <div class="hf-transition-badge-button" aria-hidden="true">
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <path d="M18 8a6 6 0 10-12 0c0 7-3 7-3 7h18s-3 0-3-7" />
                <path d="M10 20a2 2 0 004 0" />
              </svg>
            </div>
            <span class="hf-transition-badge-count" data-layout-ignore>{badge_tag}</span>
          </div>
          <span class="title-kicker">{sub_label}</span>
        </div>
        <div data-hf-ui-root class="hf-ui-blur-in title-blur-text" aria-label="{html.escape(texto, quote=True)}">
          {words_spans}
        </div>
      </div>
    </div>"""
            )
            inline_titles.append({"idx": idx, "start": start, "end": end, "dur": dur})

    return "\n".join(html_parts), inline_titles


def _caption_position_css(posicion: str) -> str:
    if posicion == "superior":
        return "top: 560px; bottom: auto;"
    if posicion == "centro_inferior":
        return "top: auto; bottom: 640px;"
    return "top: auto; bottom: 600px;"


def _build_voice_scenes_markup(
    escenas: list[dict],
    output_dir: Path,
) -> tuple[str, list[dict]]:
    """Prepara las imágenes en 05_composicion/media/escenas/ y genera el HTML de escenas para modo voz."""
    if not escenas:
        return "", []

    parts: list[str] = []
    js_meta: list[dict] = []

    for esc in escenas:
        idx = esc["index"]
        img_src: Path = esc["imagen_path"]
        safe_stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", img_src.stem).strip("_") or f"img_{idx}"
        staged_name = f"escena_{idx + 1:02d}_{safe_stem}{img_src.suffix.lower()}"
        staged_path = output_dir / "media" / "escenas" / staged_name
        _stage_file(img_src, staged_path)
        rel_src = html.escape(f"./media/escenas/{staged_name}", quote=True)

        etiqueta = html.escape(esc["etiqueta"])
        pie = html.escape(esc["pie"])
        mode = esc["modo_encuadre"]

        if mode == "llenar":
            badge_html = f'<div class="voz-scene-float-tag">{etiqueta}</div>' if etiqueta else ""
            parts.append(
                f"""        <div id="voz-scene-{idx}" class="voz-scene voz-scene-llenar">
          <img id="voz-scene-img-{idx}" class="voz-scene-full-img" src="{rel_src}" alt="{pie or etiqueta or 'Escena'}" />
          {badge_html}
        </div>"""
            )
        else:
            tag_html = f'<span class="voz-cap-tag">{etiqueta}</span>' if etiqueta else ""
            pie_html = f'<div class="voz-cap-footer">{pie}</div>' if pie else ""
            parts.append(
                f"""        <div id="voz-scene-{idx}" class="voz-scene voz-scene-captura">
          <div class="voz-cap-window">
            <div class="voz-cap-chrome">
              <div class="voz-cap-dots"><span></span><span></span><span></span></div>
              {tag_html}
            </div>
            <div class="voz-cap-viewport">
              <img id="voz-scene-img-{idx}" class="voz-cap-img" src="{rel_src}" alt="{pie or etiqueta or 'Captura'}" />
            </div>
            {pie_html}
          </div>
        </div>"""
            )

        js_meta.append(
            {
                "index": idx,
                "id": esc["id"],
                "start": esc["start"],
                "end": esc["end"],
                "modo_encuadre": mode,
                "animacion": esc["animacion"],
            }
        )

    wrapper = (
        '      <div class="voz-scenes-layer" id="voz-scenes-layer">\n'
        + "\n".join(parts)
        + "\n      </div>"
    )
    return wrapper, js_meta


def _build_voice_stage_html(estilo: dict, guion: dict, scenes_html: str = "") -> str:
    nombre = estilo["nombre"]
    proyecto_titulo = html.escape(guion.get("proyecto", "Reel").replace("_", " ").upper())

    if nombre == "noticia":
        return f"""      <div class="voz-bg voz-bg-noticia">
        <div class="voz-grid"></div>
        <div class="voz-orb voz-orb-1" id="orb-1" data-layout-allow-overflow></div>
        <div class="voz-orb voz-orb-2" id="orb-2" data-layout-allow-overflow></div>
        <div class="vf-corner vf-tl"></div>
        <div class="vf-corner vf-tr"></div>
        <div class="vf-corner vf-bl"></div>
        <div class="vf-corner vf-br"></div>
        <div class="voz-editorial-frame" id="voz-center-card">
          <div class="editorial-tag"><span class="live-dot"></span> BOLETÍN EN ESPAÑOL</div>
          <div class="editorial-wave" id="voz-wave">
            <span></span><span></span><span></span><span></span><span></span>
            <span></span><span></span><span></span><span></span><span></span>
          </div>
          <div class="editorial-meta" data-layout-ignore>{proyecto_titulo} • 1080×1920</div>
        </div>
{scenes_html}
      </div>"""

    if nombre == "storytelling":
        return f"""      <div class="voz-bg voz-bg-story">
        <div class="voz-orb voz-orb-1" id="orb-1" data-layout-allow-overflow></div>
        <div class="voz-orb voz-orb-2" id="orb-2" data-layout-allow-overflow></div>
        <div class="story-ring" id="story-ring" data-layout-allow-overflow></div>
        <div class="voz-editorial-frame story-frame" id="voz-center-card">
          <div class="editorial-tag">HISTORIA</div>
          <div class="editorial-wave" id="voz-wave">
            <span></span><span></span><span></span><span></span><span></span>
            <span></span><span></span><span></span><span></span><span></span>
          </div>
          <div class="editorial-meta" data-layout-ignore>{proyecto_titulo}</div>
        </div>
{scenes_html}
      </div>"""

    return f"""      <div class="voz-bg voz-bg-educativo">
        <div class="voz-grid"></div>
        <div class="voz-orb voz-orb-1" id="orb-1" data-layout-allow-overflow></div>
        <div class="voz-orb voz-orb-2" id="orb-2" data-layout-allow-overflow></div>
        <div class="voz-editorial-frame" id="voz-center-card">
          <div class="editorial-tag">CLASE RÁPIDA</div>
          <div class="editorial-wave" id="voz-wave">
            <span></span><span></span><span></span><span></span><span></span>
            <span></span><span></span><span></span><span></span><span></span>
          </div>
          <div class="editorial-meta" data-layout-ignore>{proyecto_titulo} • GUÍA VISUAL</div>
        </div>
{scenes_html}
      </div>"""


def _build_styles_css(
    width: int,
    height: int,
    estilo: dict,
    caption_pos_css: str,
    voz_card_top_px: int,
    scene_captura_top_px: int,
    scene_captura_height_px: int,
    vignette_css: str,
    blur_in_css: str,
    badge_pop_css: str,
) -> str:
    colores = estilo["colores"]
    typo = estilo["tipografia"]
    sub_size = int(typo.get("tamano_subtitulo", 54))
    return f"""/* Tokens de contrato de HyperFrames sincronizados con estilos/{estilo["nombre"]}.json */
:root {{
  --bg: {colores["fondo"]};
  --bg-2: {colores["fondo_secundario"]};
  --surface: {colores["superficie"]};
  --fg: {colores["texto"]};
  --muted: {colores["texto_secundario"]};
  --brand: {colores["acento"]};
  --accent: {colores["acento_secundario"]};
  --accent-2: {colores["acento"]};
  --border: {colores["borde"]};
  --font-display: "{typo["enfasis"]}", "{typo["principal"]}", system-ui, sans-serif;
  --font-body: "{typo["principal"]}", system-ui, sans-serif;
  --font-mono: ui-monospace, monospace;
  --vignette-color: rgba(0, 0, 0, 0.48);
  --vignette-size: 56%;
  --vignette-edge: 100%;
}}

*, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}
html, body {{
  width: {width}px;
  height: {height}px;
  overflow: hidden;
  background: var(--bg);
  color: var(--fg);
  font-family: var(--font-body);
}}

#root {{
  position: relative;
  width: {width}px;
  height: {height}px;
  overflow: hidden;
  background: var(--bg);
}}

.clip {{ position: absolute; inset: 0; }}

#stage-shell {{
  position: absolute;
  inset: 0;
  overflow: hidden;
  z-index: 1;
}}

#stage-mover {{
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  transform-origin: 50% 50%;
  will-change: transform, filter;
}}
#stage-mover.has-whip-filter {{
  filter: url("#wpc-blur");
}}

.bg-video {{
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: cover;
  background: #000000;
  transform-origin: 50% 35%;
  will-change: transform;
}}

.voz-bg {{
  position: absolute;
  inset: 0;
  background: radial-gradient(circle at 25% 18%, var(--bg-2) 0%, var(--bg) 68%, #04070e 100%);
  overflow: hidden;
}}
.voz-grid {{
  position: absolute;
  inset: 0;
  background-image:
    linear-gradient(rgba(255, 255, 255, 0.045) 1px, transparent 1px),
    linear-gradient(90deg, rgba(255, 255, 255, 0.045) 1px, transparent 1px);
  background-size: 72px 72px;
}}
.voz-orb {{
  position: absolute;
  border-radius: 50%;
  filter: blur(110px);
  opacity: 0.34;
}}
.voz-orb-1 {{
  width: 640px;
  height: 640px;
  background: var(--accent);
  top: -120px;
  right: -140px;
}}
.voz-orb-2 {{
  width: 620px;
  height: 620px;
  background: var(--brand);
  bottom: 80px;
  left: -180px;
  opacity: 0.22;
}}
.story-ring {{
  position: absolute;
  width: 780px;
  height: 780px;
  border-radius: 50%;
  border: 2px solid var(--border);
  left: 50%;
  top: 50%;
  transform: translate(-50%, -50%);
  opacity: 0.35;
}}
.vf-corner {{
  position: absolute;
  width: 56px;
  height: 56px;
  border-color: var(--border);
  border-style: solid;
  border-width: 0;
  opacity: 0.8;
}}
.vf-tl {{ top: 210px; left: 56px; border-top-width: 3px; border-left-width: 3px; }}
.vf-tr {{ top: 210px; right: 56px; border-top-width: 3px; border-right-width: 3px; }}
.vf-bl {{ bottom: 380px; left: 56px; border-bottom-width: 3px; border-left-width: 3px; }}
.vf-br {{ bottom: 380px; right: 56px; border-bottom-width: 3px; border-right-width: 3px; }}

.voz-editorial-frame {{
  position: absolute;
  left: 96px;
  right: 150px;
  top: {voz_card_top_px}px;
  padding: 40px 44px;
  border-radius: 30px;
  background: var(--surface);
  border: 2px solid var(--border);
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.45);
  display: flex;
  flex-direction: column;
  gap: 28px;
  align-items: center;
}}
.editorial-tag {{
  display: inline-flex;
  align-items: center;
  gap: 14px;
  font-size: 28px;
  font-weight: 800;
  letter-spacing: 0.14em;
  text-transform: uppercase;
  color: var(--brand);
}}
.live-dot {{
  width: 14px;
  height: 14px;
  border-radius: 50%;
  background: #ef4444;
  box-shadow: 0 0 14px #ef4444;
}}
.editorial-wave {{
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 16px;
  height: 112px;
  width: 100%;
}}
.editorial-wave span {{
  width: 14px;
  height: 36px;
  border-radius: 999px;
  background: linear-gradient(180deg, var(--brand) 0%, var(--accent) 100%);
  transform-origin: center;
}}
.editorial-meta {{
  font-family: var(--font-mono);
  font-size: 22px;
  letter-spacing: 0.12em;
  color: var(--muted);
}}

/* Escenas visuales con imágenes y capturas (modo voz — Mejora 2) */
.voz-scenes-layer {{
  position: absolute;
  inset: 0;
  z-index: 6;
  pointer-events: none;
}}
.voz-scene {{
  position: absolute;
  inset: 0;
  opacity: 0;
  visibility: hidden;
}}
.voz-scene-llenar {{
  overflow: hidden;
}}
.voz-scene-full-img {{
  width: 100%;
  height: 100%;
  object-fit: cover;
  transform-origin: 50% 50%;
  will-change: transform;
}}
.voz-scene-float-tag {{
  position: absolute;
  top: 520px;
  left: 72px;
  padding: 10px 22px;
  border-radius: 999px;
  background: var(--surface);
  border: 2px solid var(--border);
  color: var(--brand);
  font-size: 24px;
  font-weight: 800;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  box-shadow: 0 12px 28px rgba(0, 0, 0, 0.45);
}}
.voz-scene-captura {{
  display: flex;
  align-items: flex-start;
  justify-content: center;
  padding-top: {scene_captura_top_px}px;
  padding-left: 64px;
  padding-right: 64px;
}}
.voz-cap-window {{
  width: 100%;
  height: {scene_captura_height_px}px;
  border-radius: 26px;
  overflow: hidden;
  background: rgba(9, 15, 28, 0.96);
  border: 2px solid var(--border);
  box-shadow: 0 28px 70px rgba(0, 0, 0, 0.58);
  display: flex;
  flex-direction: column;
}}
.voz-cap-chrome {{
  height: 48px;
  padding: 0 22px;
  background: rgba(15, 23, 42, 0.96);
  border-bottom: 1px solid rgba(148, 163, 184, 0.22);
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-shrink: 0;
}}
.voz-cap-dots {{
  display: flex;
  gap: 10px;
}}
.voz-cap-dots span {{
  width: 13px;
  height: 13px;
  border-radius: 50%;
}}
.voz-cap-dots span:nth-child(1) {{ background: #f87171; }}
.voz-cap-dots span:nth-child(2) {{ background: #fbbf24; }}
.voz-cap-dots span:nth-child(3) {{ background: #34d399; }}
.voz-cap-tag {{
  font-family: var(--font-mono);
  font-size: 20px;
  font-weight: 800;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  color: var(--brand);
}}
.voz-cap-viewport {{
  position: relative;
  flex: 1;
  min-height: 0;
  overflow: hidden;
  background: #060b16;
  display: flex;
  align-items: center;
  justify-content: center;
}}
.voz-cap-img {{
  width: 100%;
  height: 100%;
  object-fit: contain;
  transform-origin: 50% 50%;
  will-change: transform;
}}
.voz-cap-footer {{
  padding: 14px 24px;
  background: rgba(15, 23, 42, 0.95);
  border-top: 1px solid rgba(148, 163, 184, 0.2);
  font-size: 24px;
  font-weight: 700;
  color: var(--fg);
  text-align: center;
  flex-shrink: 0;
}}

.scrim-top {{
  position: absolute;
  top: 0; left: 0; right: 0;
  height: 460px;
  background: linear-gradient(180deg, rgba(4, 8, 18, 0.72) 0%, rgba(4, 8, 18, 0) 100%);
  pointer-events: none;
  z-index: 15;
}}
.scrim-bottom {{
  position: absolute;
  left: 0; right: 0; bottom: 0;
  height: 680px;
  background: linear-gradient(0deg, rgba(4, 8, 18, 0.84) 0%, rgba(4, 8, 18, 0.35) 55%, rgba(4, 8, 18, 0) 100%);
  pointer-events: none;
  z-index: 15;
}}

#transition-seam {{
  position: absolute;
  top: 0; bottom: 0; left: 0;
  width: 8px;
  background: var(--brand);
  box-shadow: 0 0 28px var(--brand);
  opacity: 0;
  z-index: 45;
  pointer-events: none;
}}
#transition-flare {{
  position: absolute;
  inset: 0;
  background: linear-gradient(90deg, transparent, rgba(255, 255, 255, 0.45), transparent);
  mix-blend-mode: screen;
  transform: translateX(-115%);
  opacity: 0;
  z-index: 44;
  pointer-events: none;
}}
#transition-rgb {{
  position: absolute;
  inset: 0;
  background: linear-gradient(90deg, rgba(239, 68, 68, 0.28), transparent 45%, rgba(56, 189, 248, 0.28));
  opacity: 0;
  z-index: 43;
  pointer-events: none;
}}

.progress-track {{
  position: absolute;
  top: 196px;
  left: 72px;
  right: 72px;
  height: 6px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.16);
  overflow: hidden;
  z-index: 60;
}}
#progress-fill {{
  width: 100%;
  height: 100%;
  background: linear-gradient(90deg, var(--brand), var(--accent));
  transform-origin: left center;
  transform: scaleX(0);
}}

.title-vox-host {{
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
  z-index: 55;
  --bg: transparent;
  --fg: {colores["texto"]};
  --brand: {colores["acento"]};
  --accent: {colores["acento_secundario"]};
}}
.title-cta-host {{
  position: absolute;
  inset: 0;
  z-index: 80;
}}
.title-card-wrap {{
  position: absolute;
  top: 228px;
  left: 72px;
  right: 72px;
  z-index: 55;
  pointer-events: none;
  opacity: 0;
  visibility: hidden;
}}
.title-card {{
  padding: 26px 34px 30px;
  border-radius: 26px;
  background: var(--surface);
  border: 2px solid var(--border);
  box-shadow: 0 20px 52px rgba(0, 0, 0, 0.48);
  display: flex;
  flex-direction: column;
  gap: 18px;
}}
.title-card-top {{
  display: flex;
  align-items: center;
  gap: 20px;
}}
.title-badge-mini {{
  --hf-badge-pop-accent: {colores["acento"]};
  --hf-badge-pop-surface: #0f172a;
  --hf-badge-pop-border: {colores["borde"]};
  --hf-badge-pop-ink: {colores["texto"]};
  transform: scale(0.72);
  transform-origin: left center;
  margin-right: -14px;
}}
.title-badge-mini .hf-transition-badge-count {{
  color: #0b1120;
}}
.title-kicker {{
  font-size: 28px;
  font-weight: 800;
  letter-spacing: 0.14em;
  text-transform: uppercase;
  color: var(--brand);
}}
.title-blur-text {{
  --hf-blur-in-size: 54px;
  --hf-blur-in-color: {colores["texto"]};
  --hf-blur-in-align: flex-start;
  line-height: 1.15;
}}

.caption-safe-zone {{
  position: absolute;
  left: 72px;
  right: 170px;
  {caption_pos_css}
  min-height: 200px;
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 65;
  pointer-events: none;
}}
.caption-block {{
  position: absolute;
  left: 0;
  right: 0;
  display: flex;
  justify-content: center;
  align-items: center;
  opacity: 0;
  visibility: hidden;
}}

.cap-pill-box {{
  display: inline-flex;
  flex-wrap: wrap;
  justify-content: center;
  align-items: baseline;
  column-gap: 16px;
  row-gap: 8px;
  max-width: 100%;
  padding: 24px 38px;
  border-radius: 26px;
  background: #0f172a;
  border: 2px solid var(--border);
  box-shadow: 0 18px 46px rgba(0, 0, 0, 0.55);
  text-align: center;
}}
.cap-pill-word {{
  display: inline-block;
  font-family: "Poppins", var(--font-body);
  font-size: {sub_size}px;
  font-weight: 800;
  line-height: 1.18;
  color: #94a3b8;
}}
.cap-pill-word.is-featured {{
  padding: 2px 12px;
  border-radius: 12px;
  background: rgba(253, 224, 71, 0.16);
}}

.cap-editorial-box {{
  display: inline-flex;
  flex-wrap: wrap;
  justify-content: center;
  align-items: baseline;
  column-gap: 16px;
  row-gap: 10px;
  max-width: 100%;
  padding: 22px 34px;
  border-radius: 24px;
  background: rgba(7, 22, 24, 0.88);
  border: 1.5px solid var(--border);
  box-shadow: 0 18px 44px rgba(0, 0, 0, 0.52);
  text-align: center;
}}
.cap-ed-word {{
  display: inline-block;
  font-family: "Inter", var(--font-body);
  font-size: {sub_size}px;
  font-weight: 600;
  line-height: 1.16;
  color: #f8fafc;
  text-shadow: 0 3px 16px rgba(0, 0, 0, 0.65);
}}
.cap-ed-word.is-featured {{
  font-family: "Playfair Display", Georgia, serif;
  font-size: {sub_size + 16}px;
  font-weight: 800;
  font-style: italic;
  color: var(--brand);
}}

.cap-slam-box {{
  display: inline-flex;
  flex-wrap: wrap;
  justify-content: center;
  align-items: center;
  column-gap: 14px;
  row-gap: 10px;
  max-width: 100%;
  padding: 22px 34px;
  border-radius: 24px;
  background: rgba(9, 12, 22, 0.86);
  border: 2px solid var(--border);
  box-shadow: 0 20px 50px rgba(0, 0, 0, 0.58);
  text-align: center;
}}
.cap-slam-word {{
  display: inline-block;
  font-family: "Anton", "Montserrat", sans-serif;
  font-size: {sub_size + 6}px;
  font-weight: 900;
  letter-spacing: 0.02em;
  line-height: 1.12;
  color: #ffffff;
  text-shadow: 0 4px 16px rgba(0, 0, 0, 0.72);
}}
.cap-slam-word.is-featured {{
  position: relative;
  padding: 4px 16px;
  border-radius: 10px;
  background: var(--brand);
  color: #090c16;
  text-shadow: none;
}}

/* CSS oficial de los primitivos del catálogo (vignette, blur-in, badge-pop) */
{vignette_css}
{blur_in_css}
{badge_pop_css}
"""


def _build_timeline_js(config: dict) -> str:
    cfg_json = json.dumps(config, ensure_ascii=False)
    return f"""(function () {{
  "use strict";
  var CFG = {cfg_json};
  var tl = gsap.timeline({{ paused: true }});

  // 1) Barra de progreso + vignette (receta oficial vignette.html)
  tl.fromTo("#progress-fill", {{ scaleX: 0 }}, {{ scaleX: 1, duration: CFG.duration, ease: "none" }}, 0);
  tl.fromTo(
    "#hf-vignette",
    {{ "--vignette-color": "rgba(0, 0, 0, 0.25)" }},
    {{ "--vignette-color": "rgba(0, 0, 0, 0.50)", duration: Math.min(0.8, CFG.duration * 0.25), ease: "power2.out" }},
    0
  );

  // 2) Movimiento ambiental continuo en modo voz
  if (CFG.modo === "voz") {{
    if (document.getElementById("orb-1")) {{
      tl.to("#orb-1", {{ x: -90, y: 110, duration: CFG.duration, ease: "sine.inOut" }}, 0);
    }}
    if (document.getElementById("orb-2")) {{
      tl.to("#orb-2", {{ x: 95, y: -95, duration: CFG.duration, ease: "sine.inOut" }}, 0);
    }}
    var waveBars = document.querySelectorAll("#voz-wave span");
    waveBars.forEach(function (bar, i) {{
      var cycles = Math.max(2, Math.round(CFG.duration / 0.55));
      var peak = 0.7 + ((i * 37) % 10) * 0.22;
      tl.fromTo(
        bar,
        {{ scaleY: 0.45 }},
        {{
          scaleY: peak,
          duration: CFG.duration / (cycles * 2),
          repeat: cycles * 2 - 1,
          yoyo: true,
          ease: "sine.inOut"
        }},
        (i * 0.04) % 0.35
      );
    }});
    if (document.getElementById("story-ring")) {{
      tl.to("#story-ring", {{ rotation: 45, scale: 1.06, duration: CFG.duration, ease: "sine.inOut" }}, 0);
    }}

    // 2b) Escenas con imágenes y capturas definidas en guion.escenas (Mejora 2)
    var vozEscenas = CFG.escenas || [];
    var centerCard = document.getElementById("voz-center-card");
    if (vozEscenas.length > 0) {{
      vozEscenas.forEach(function (esc, idx) {{
        var scEl = document.getElementById("voz-scene-" + esc.index);
        var imgEl = document.getElementById("voz-scene-img-" + esc.index);
        if (!scEl) return;
        var s0 = Math.max(0, Number(esc.start) || 0);
        var s1 = Math.min(CFG.duration, Number(esc.end) || CFG.duration);
        var dur = Math.max(0.25, s1 - s0);
        var fadeIn = Math.min(0.35, dur * 0.25);
        var isLastAtEnd = idx === vozEscenas.length - 1 && s1 >= CFG.duration - 0.08;

        tl.set(scEl, {{ autoAlpha: 0 }}, 0);
        if (s0 <= 0.02) {{
          tl.set(scEl, {{ autoAlpha: 1 }}, 0);
        }} else {{
          tl.fromTo(
            scEl,
            {{ autoAlpha: 0, y: esc.modo_encuadre === "captura" ? 26 : 0 }},
            {{ autoAlpha: 1, y: 0, duration: fadeIn, ease: "power2.out" }},
            s0
          );
        }}

        if (imgEl) {{
          var anim = esc.animacion || "ken_burns_in";
          if (anim === "ken_burns_in") {{
            tl.fromTo(imgEl, {{ scale: 1.0 }}, {{ scale: 1.065, duration: dur, ease: "none" }}, s0);
          }} else if (anim === "ken_burns_out") {{
            tl.fromTo(imgEl, {{ scale: 1.065 }}, {{ scale: 1.0, duration: dur, ease: "none" }}, s0);
          }} else if (anim === "pan_lr") {{
            tl.fromTo(imgEl, {{ scale: 1.07, x: -20 }}, {{ scale: 1.07, x: 20, duration: dur, ease: "none" }}, s0);
          }} else {{
            tl.set(imgEl, {{ scale: 1.0, x: 0 }}, s0);
          }}
        }}

        if (centerCard) {{
          tl.set(centerCard, {{ autoAlpha: 0 }}, s0);
        }}

        if (!isLastAtEnd) {{
          var fadeOut = Math.min(0.28, dur * 0.2);
          tl.to(scEl, {{ autoAlpha: 0, duration: fadeOut, ease: "power2.in" }}, Math.max(s0 + 0.1, s1 - fadeOut));
          tl.set(scEl, {{ autoAlpha: 0 }}, s1);
          var nextEsc = vozEscenas[idx + 1];
          if (centerCard && (!nextEsc || Number(nextEsc.start) > s1 + 0.08)) {{
            tl.set(centerCard, {{ autoAlpha: 1 }}, s1);
          }}
        }}
      }});
    }}
  }}

  // 2c) Zoom alternado sutil en los cortes de modo camara (jump-cut punch-in — Mejora 2)
  if (CFG.modo === "camara" && CFG.ritmoCamara && CFG.ritmoCamara.activo) {{
    var bgVid = document.getElementById("bg-video");
    if (bgVid) {{
      bgVid.style.transformOrigin = "50% " + (CFG.ritmoCamara.origen_y || "35%");
      var suav = Math.max(0, Number(CFG.ritmoCamara.suavizado_seg) || 0);
      (CFG.ritmoCamara.segmentos || []).forEach(function (seg, idx) {{
        var sc = Number(seg.scale) || 1;
        var at = Math.max(0, Number(seg.start) || 0);
        if (idx === 0 || suav <= 0) {{
          tl.set(bgVid, {{ scale: sc }}, at);
        }} else {{
          tl.to(bgVid, {{ scale: sc, duration: suav, ease: "power2.out" }}, at);
        }}
      }});
    }}
  }}

  // 3) Títulos inline basados en badge-pop + blur-in del catálogo (y ocultación limpia antes de cta-close)
  CFG.inlineTitles.forEach(function (t) {{
    if (t.is_cta) {{
      tl.set(["#stage-shell", "#caption-stage"], {{ autoAlpha: 0 }}, t.start);
      return;
    }}
    var wrapSel = "#title-wrap-" + t.idx;
    var cardSel = wrapSel + " .title-card";
    var btnSel = wrapSel + " .hf-transition-badge-button";
    var cntSel = wrapSel + " .hf-transition-badge-count";
    var wordsSel = wrapSel + " .hf-ui-blur-in span";

    tl.set(wrapSel, {{ autoAlpha: 0 }}, 0);
    tl.set(wrapSel, {{ autoAlpha: 1 }}, t.start);
    tl.fromTo(cardSel, {{ y: -26, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.32, ease: "power3.out" }}, t.start);
    tl.fromTo(btnSel, {{ y: 18, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.30, ease: "power2.out" }}, t.start + 0.06);
    tl.fromTo(cntSel, {{ scale: 0, opacity: 0 }}, {{ scale: 1, opacity: 1, duration: 0.38, ease: "back.out(2.4)" }}, t.start + 0.16);
    tl.fromTo(
      wordsSel,
      {{ opacity: 0, y: 8, filter: "blur(10px)" }},
      {{ opacity: 1, y: 0, filter: "blur(0px)", duration: 0.36, stagger: 0.04, ease: "power3.out" }},
      t.start + 0.08
    );
    var outAt = Math.max(t.start + 0.45, t.end - 0.28);
    tl.to(cardSel, {{ y: -18, opacity: 0, duration: 0.25, ease: "power2.in" }}, outAt);
    tl.set(wrapSel, {{ autoAlpha: 0 }}, t.end);
  }});

  // 4) Transiciones de catálogo (blur-in, whip-pan-cut, zoom-through-transition)
  var stageMover = document.getElementById("stage-mover");
  var blurNode = document.getElementById("wpc-blur-node");
  var blurProxy = {{ v: 0 }};
  function applyWhipBlur() {{
    if (blurNode) blurNode.setAttribute("stdDeviation", blurProxy.v.toFixed(2) + " 0");
  }}
  applyWhipBlur();

  if (CFG.transiciones.some(function (tr) {{ return tr.tipo === "whip-pan-cut"; }}) && stageMover) {{
    stageMover.classList.add("has-whip-filter");
  }}

  CFG.transiciones.forEach(function (tr) {{
    var at = Math.max(0.05, Number(tr.at) || 0);
    var d = Math.max(0.18, Math.min(0.6, Number(tr.duracion) || 0.3));
    var half = d / 2;
    var t0 = Math.max(0, at - half);

    if (tr.tipo === "whip-pan-cut") {{
      tl.to(blurProxy, {{ v: 14, duration: half, ease: "power3.in", onUpdate: applyWhipBlur }}, t0);
      tl.to(blurProxy, {{ v: 0, duration: half, ease: "power3.out", onUpdate: applyWhipBlur }}, at);
      tl.fromTo(stageMover, {{ x: 0 }}, {{ x: -26, duration: half, ease: "power3.in", immediateRender: false }}, t0);
      tl.fromTo(stageMover, {{ x: 26 }}, {{ x: 0, duration: half, ease: "power3.out", immediateRender: false }}, at);
      tl.fromTo("#transition-seam", {{ x: 1080, opacity: 0.95 }}, {{ x: -20, opacity: 0, duration: d, ease: "power3.inOut", immediateRender: false }}, t0);
    }} else if (tr.tipo === "zoom-through-transition") {{
      tl.fromTo(stageMover, {{ scale: 1 }}, {{ scale: 1.07, duration: half, ease: "power3.in", immediateRender: false }}, t0);
      tl.fromTo(stageMover, {{ scale: 1.07 }}, {{ scale: 1, duration: half, ease: "power3.out", immediateRender: false }}, at);
      tl.fromTo("#transition-flare", {{ x: "-115%", opacity: 0.85 }}, {{ x: "115%", opacity: 0, duration: d, ease: "power2.inOut", immediateRender: false }}, t0);
      tl.fromTo("#transition-rgb", {{ opacity: 0 }}, {{ opacity: 0.75, duration: 0.07, yoyo: true, repeat: 1, ease: "steps(1)", immediateRender: false }}, at - 0.05);
    }} else {{
      tl.fromTo(stageMover, {{ scale: 1.035, filter: "blur(6px)" }}, {{ scale: 1, filter: "blur(0px)", duration: d, ease: "power3.out", immediateRender: false }}, at);
    }}
  }});

  // 5) Subtítulos palabra por palabra desde guion.subtitulos (3 componentes del catálogo)
  var stage = document.getElementById("caption-stage");
  var capStyle = CFG.captionComponent;
  var activeColor = CFG.colors.texto || "#ffffff";
  var accentColor = CFG.colors.acento || "#fde047";
  var inactiveColor = "#94a3b8";

  CFG.subtitulos.forEach(function (blk, bi) {{
    var blkEl = document.createElement("div");
    blkEl.className = "caption-block";
    blkEl.id = "cap-blk-" + bi;

    var box = document.createElement("div");
    box.className =
      capStyle === "caption-editorial-emphasis"
        ? "cap-editorial-box"
        : capStyle === "caption-kinetic-slam"
          ? "cap-slam-box"
          : "cap-pill-box";

    var words = blk.palabras || [];
    words.forEach(function (w, wi) {{
      var span = document.createElement("span");
      var baseCls =
        capStyle === "caption-editorial-emphasis"
          ? "cap-ed-word"
          : capStyle === "caption-kinetic-slam"
            ? "cap-slam-word"
            : "cap-pill-word";
      span.className = baseCls + (w.destacado ? " is-featured" : "");
      span.id = "cap-w-" + bi + "-" + wi;
      span.textContent = CFG.captionUppercase ? String(w.word).toUpperCase() : String(w.word);
      box.appendChild(span);
    }});

    blkEl.appendChild(box);
    stage.appendChild(blkEl);

    var nextBlk = CFG.subtitulos[bi + 1];
    var vStart = Math.max(0, Number(blk.start) || 0);
    var rawEnd = Number(blk.end) || (vStart + 0.6);
    var vEnd = nextBlk
      ? Math.min(Number(nextBlk.start), rawEnd + 0.22)
      : Math.min(CFG.duration, rawEnd + 0.35);
    vEnd = Math.max(vStart + 0.08, vEnd);

    tl.set(blkEl, {{ opacity: 1, visibility: "visible" }}, vStart);
    tl.set(blkEl, {{ opacity: 0, visibility: "hidden" }}, vEnd);

    if (capStyle === "caption-pill-karaoke") {{
      tl.fromTo(box, {{ y: 14, scale: 0.96 }}, {{ y: 0, scale: 1, duration: 0.14, ease: "power2.out" }}, vStart);
      words.forEach(function (w, wi) {{
        var wEl = document.getElementById("cap-w-" + bi + "-" + wi);
        var wStart = Math.max(vStart, (Number(w.start) || vStart) - 0.04);
        var targetColor = w.destacado ? accentColor : activeColor;
        tl.set(wEl, {{ color: wi === 0 ? targetColor : inactiveColor }}, vStart);
        if (wi > 0) {{
          tl.to(wEl, {{ color: targetColor, duration: 0.1, ease: "none" }}, wStart);
        }}
      }});
    }} else if (capStyle === "caption-editorial-emphasis") {{
      words.forEach(function (w, wi) {{
        var wEl = document.getElementById("cap-w-" + bi + "-" + wi);
        var wStart = Math.max(vStart, Number(w.start) || vStart);
        if (w.destacado) {{
          tl.set(wEl, {{ opacity: 0, x: -36 }}, vStart);
          tl.to(wEl, {{ opacity: 1, x: 0, duration: 0.18, ease: "power2.out" }}, wStart);
        }} else {{
          tl.set(wEl, {{ opacity: 0, scale: 1.12 }}, vStart);
          tl.to(wEl, {{ opacity: 1, scale: 1, duration: 0.11, ease: "power2.out" }}, wStart);
        }}
      }});
    }} else {{
      var mode = bi % 4;
      var fromVars =
        mode === 0
          ? {{ y: -42, opacity: 0 }}
          : mode === 1
            ? {{ x: -64, opacity: 0 }}
            : mode === 2
              ? {{ x: 64, opacity: 0 }}
              : {{ scale: 0.8, opacity: 0 }};
      tl.fromTo(box, fromVars, {{ x: 0, y: 0, scale: 1, opacity: 1, duration: 0.2, ease: "back.out(1.7)" }}, vStart);
      words.forEach(function (w, wi) {{
        var wEl = document.getElementById("cap-w-" + bi + "-" + wi);
        var wStart = Math.max(vStart, Number(w.start) || vStart);
        tl.set(wEl, {{ opacity: wi === 0 ? 1 : 0.45, scale: 1 }}, vStart);
        tl.to(wEl, {{ opacity: 1, scale: w.destacado ? 1.06 : 1, duration: 0.1, ease: "power2.out" }}, wStart);
      }});
    }}
  }});

  tl.set({{}}, {{}}, CFG.duration);
  tl.seek(0);

  window.__timelines = window.__timelines || {{}};
  window.__timelines[CFG.compId] = tl;
}})();
"""


def build_composition_html(
    guion_path: Path,
    estilo: dict,
    output_dir: Path,
) -> dict:
    """Genera una composición autocontenida en proyectos/<nombre>/05_composicion/ (index.html + styles.css + timeline.js + media/ + components/)."""
    guion = json.loads(guion_path.read_text(encoding="utf-8"))
    output_dir.mkdir(parents=True, exist_ok=True)
    index_html = output_dir / "index.html"
    styles_css_path = output_dir / "styles.css"
    timeline_js_path = output_dir / "timeline.js"

    modo = guion["modo"]
    res = guion["resolucion"]
    width = int(res.get("width", 1080))
    height = int(res.get("height", 1920))
    fps = int(res.get("fps", 30))
    duration = round(max(1.0, float(guion.get("duracion", 5.0))), 3)

    colores = estilo["colores"]
    typo = estilo["tipografia"]
    sub_cfg = estilo["subtitulos"]
    trans_cfg = estilo["transiciones"]

    caption_comp = sub_cfg.get("componente_catalogo", "caption-pill-karaoke")
    trans_comp = trans_cfg.get("componente_catalogo", "blur-in")
    titulos = guion.get("titulos", [])
    transiciones = guion.get("transiciones", [])
    subtitulos = guion.get("subtitulos", [])
    ritmo_camara = guion.get("ritmo_camara") or {}
    escenas_norm = (
        normalize_scenes_for_composition(
            guion.get("escenas"),
            duration=duration,
            guion_dir=guion_path.parent,
        )
        if modo == "voz"
        else []
    )

    required_components = ["vignette", "blur-in", "badge-pop", caption_comp, trans_comp]
    for t in titulos:
        if t.get("activo", True) and t.get("componente_catalogo"):
            required_components.append(str(t["componente_catalogo"]))
    verified_catalog_files = _verify_catalog_components(required_components)

    vignette_css = _extract_catalog_style("vignette")
    blur_in_css = _extract_catalog_style("blur-in")
    badge_pop_css = _extract_catalog_style("badge-pop")

    fuentes = guion.get("fuentes", {})
    video_fondo_raw = fuentes.get("video_fondo")
    audio_voz_raw = fuentes.get("audio_voz")

    stage_media_html = ""
    audio_element_html = ""
    if modo == "camara" and video_fondo_raw:
        video_path = Path(video_fondo_raw)
        if not video_path.exists():
            raise FileNotFoundError(f"No se encontró el video de fondo: {video_path}")
        staged_video = output_dir / "media" / video_path.name
        _stage_file(video_path, staged_video)
        stage_media_html = (
            f'        <video id="bg-video" class="bg-video" src="./media/{html.escape(video_path.name, quote=True)}" '
            f'data-start="0" data-duration="{duration:.3f}" data-has-audio="true" '
            f'playsinline preload="auto"></video>'
        )
    else:
        scenes_html, escenas_js = _build_voice_scenes_markup(escenas_norm, output_dir)
        stage_media_html = _build_voice_stage_html(estilo, guion, scenes_html=scenes_html)
        if audio_voz_raw:
            audio_path = Path(audio_voz_raw)
            if not audio_path.exists():
                raise FileNotFoundError(f"No se encontró el audio de voz: {audio_path}")
            staged_audio = output_dir / "media" / audio_path.name
            _stage_file(audio_path, staged_audio)
            audio_element_html = (
                f'    <audio id="voice-audio" src="./media/{html.escape(audio_path.name, quote=True)}" '
                f'data-start="0" data-duration="{duration:.3f}" data-volume="1"></audio>'
            )

    if modo == "camara":
        escenas_js = []

    titles_html, inline_titles = _build_titles_markup(titulos, estilo, output_dir, duration)
    caption_posicion = sub_cfg.get("posicion", "inferior")
    caption_pos_css = _caption_position_css(caption_posicion)
    voz_card_top_px = 900 if caption_posicion == "superior" else 590
    scene_captura_top_px = 810 if caption_posicion == "superior" else 545
    scene_captura_height_px = 640 if caption_posicion == "superior" else 555
    comp_id = f"reel-{re.sub(r'[^a-zA-Z0-9_-]+', '-', guion.get('proyecto', 'principal'))}"

    styles_css_path.write_text(
        _build_styles_css(
            width=width,
            height=height,
            estilo=estilo,
            caption_pos_css=caption_pos_css,
            voz_card_top_px=voz_card_top_px,
            scene_captura_top_px=scene_captura_top_px,
            scene_captura_height_px=scene_captura_height_px,
            vignette_css=vignette_css,
            blur_in_css=blur_in_css,
            badge_pop_css=badge_pop_css,
        ),
        encoding="utf-8",
    )

    timeline_js_path.write_text(
        _build_timeline_js(
            {
                "compId": comp_id,
                "modo": modo,
                "estilo": estilo["nombre"],
                "duration": duration,
                "fps": fps,
                "captionComponent": caption_comp,
                "captionUppercase": bool(sub_cfg.get("mayusculas", False)),
                "captionHighlight": sub_cfg.get("resaltado", "pill"),
                "captionFontSize": int(typo.get("tamano_subtitulo", 54)),
                "colors": colores,
                "subtitulos": subtitulos,
                "transiciones": transiciones,
                "inlineTitles": inline_titles,
                "ritmoCamara": ritmo_camara,
                "escenas": escenas_js,
            }
        ),
        encoding="utf-8",
    )

    fonts_href = (
        "https://fonts.googleapis.com/css2?"
        "family=Inter:ital,wght@0,500;0,700;0,800;1,600&"
        "family=Montserrat:wght@700;800;900&"
        "family=Playfair+Display:ital,wght@0,800;1,800&"
        "family=Poppins:wght@700;800&"
        "family=Anton&display=swap"
    )

    doc = f"""<!doctype html>
<html lang="es">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width={width}, height={height}" />
  <title>{html.escape(guion.get("proyecto", "Reel"))} — {html.escape(estilo["nombre"])}</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="{fonts_href}" rel="stylesheet" />
  <link rel="stylesheet" href="./styles.css" />
  <script src="https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"></script>
</head>
<body>
  <div
    id="root"
    data-composition-id="{comp_id}"
    data-start="0"
    data-duration="{duration:.3f}"
    data-width="{width}"
    data-height="{height}"
    data-fps="{fps}"
  >
    <svg width="0" height="0" aria-hidden="true" style="position: absolute">
      <defs>
        <filter id="wpc-blur" x="-20%" y="-10%" width="140%" height="120%">
          <feGaussianBlur id="wpc-blur-node" in="SourceGraphic" stdDeviation="0 0" />
        </filter>
      </defs>
    </svg>

    <div id="stage-shell">
      <div id="stage-mover">
{stage_media_html}
      </div>
      <div class="scrim-top"></div>
      <div class="scrim-bottom"></div>
    </div>

{audio_element_html}

    <div id="transition-rgb" aria-hidden="true"></div>
    <div id="transition-flare" aria-hidden="true"></div>
    <div id="transition-seam" aria-hidden="true"></div>

    <div class="progress-track" aria-hidden="true">
      <div id="progress-fill"></div>
    </div>

{titles_html}

    <div class="caption-safe-zone" id="caption-stage" data-track-kind="captions" aria-live="off"></div>

    <div
      id="hf-vignette"
      style="position: absolute; top: 0; left: 0; width: 100%; height: 100%; pointer-events: none; z-index: 90;"
    ></div>
  </div>
  <script src="./timeline.js"></script>
</body>
</html>
"""

    index_html.write_text(doc, encoding="utf-8")

    meta = {
        "composition_dir": str(output_dir),
        "composition_html": str(index_html),
        "composition_id": comp_id,
        "resolucion": {"width": width, "height": height, "fps": fps},
        "duracion": duration,
        "estilo": estilo["nombre"],
        "componentes_catalogo_usados": verified_catalog_files,
        "subtitulos_bloques": len(subtitulos),
        "titulos_activos": sum(1 for t in titulos if t.get("activo", True)),
        "transiciones": len(transiciones),
        "escenas_activas": len(escenas_js),
        "ritmo_camara_activo": bool(modo == "camara" and ritmo_camara.get("activo", False)),
    }
    (output_dir / "composicion_meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return meta


def _npx_executable() -> str:
    return "npx.cmd" if os.name == "nt" else "npx"


def run_hyperframes_check(composition_html: Path, report_path: Path) -> dict:
    """Ejecuta hyperframes check --json sobre la carpeta autocontenida de composición."""
    env = build_env_with_ffmpeg()
    env["HYPERFRAMES_NO_TELEMETRY"] = "1"
    comp_dir = composition_html.parent.resolve()

    cmd = [
        _npx_executable(),
        "hyperframes",
        "check",
        str(comp_dir),
        "--json",
        "--samples=5",
        "--no-browser-gpu",
    ]
    proc = subprocess.run(cmd, cwd=str(ROOT_DIR), env=env, text=True, capture_output=True)

    parsed: dict = {}
    stdout_text = proc.stdout.strip()
    if stdout_text:
        try:
            parsed = json.loads(stdout_text)
        except json.JSONDecodeError:
            idx = stdout_text.find("{")
            if idx >= 0:
                try:
                    parsed = json.loads(stdout_text[idx:])
                except json.JSONDecodeError:
                    parsed = {"raw_stdout": stdout_text}
            else:
                parsed = {"raw_stdout": stdout_text}

    report = {
        "exit_code": proc.returncode,
        "command": " ".join(cmd),
        "result": parsed,
        "stderr": proc.stderr.strip()[-1000:] if proc.stderr else "",
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def run_hyperframes_render(
    composition_html: Path,
    output_mp4: Path,
    fps: int = 30,
    quality: str = "looks",
    workers: int | None = None,
    skip_check: bool = False,
) -> dict:
    """Valida con hyperframes check (opcional) y renderiza la composición a MP4."""
    env = build_env_with_ffmpeg()
    env["HYPERFRAMES_NO_TELEMETRY"] = "1"
    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    comp_dir = composition_html.parent.resolve()

    check_summary: dict | None = None
    if not skip_check:
        check_report_path = output_mp4.parent / "check_report.json"
        check_summary = run_hyperframes_check(composition_html, check_report_path)

    cmd = [
        _npx_executable(),
        "hyperframes",
        "render",
        str(comp_dir),
        "-o",
        str(output_mp4.resolve()),
        "--fps",
        str(fps),
        "--quality",
        quality,
        "--no-browser-gpu",
    ]
    if workers is not None:
        cmd.extend(["--workers", str(workers)])

    proc = subprocess.run(cmd, cwd=str(ROOT_DIR), env=env, text=True, capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError(
            f"HyperFrames render falló (exit={proc.returncode}).\n"
            f"STDOUT:\n{proc.stdout[-1500:]}\nSTDERR:\n{proc.stderr[-1500:]}"
        )

    info = probe_info(output_mp4)
    return {
        "video_render": str(output_mp4),
        "quality": quality,
        "duration": round(info["duration"], 3),
        "size_bytes": info["size_bytes"],
        "video": info["video"],
        "audio": info["audio"],
        "check_exit_code": check_summary["exit_code"] if check_summary else None,
        "check_report": str(output_mp4.parent / "check_report.json") if check_summary else None,
    }
