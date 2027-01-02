"""Generador de guion.json editable (cortes, subtítulos, títulos y transiciones) a partir de la transcripción y estilo."""

from __future__ import annotations

import json
import re
from pathlib import Path

from ritmo_visual import (
    build_camera_zoom_plan,
    build_voice_scenes,
    discover_scene_images,
)

STOPWORDS_ES = frozenset(
    {
        "de", "la", "que", "el", "en", "y", "a", "los", "del", "se", "las", "por", "un",
        "para", "con", "no", "una", "su", "al", "lo", "como", "más", "pero", "sus", "le",
        "ya", "o", "este", "sí", "porque", "esta", "entre", "cuando", "muy", "sin", "sobre",
        "también", "me", "hasta", "hay", "donde", "quien", "desde", "todo", "nos", "durante",
        "todos", "uno", "les", "ni", "contra", "otros", "ese", "eso", "ante", "ellos", "e",
        "esto", "mí", "antes", "algunos", "qué", "unos", "yo", "otro", "otras", "otra", "él",
        "tanto", "esa", "estos", "mucho", "quienes", "nada", "muchos", "cual", "poco", "ella",
        "estar", "estas", "algunas", "algo", "nosotros", "te", "tus", "tu", "mi", "mis", "es",
        "son", "fue", "era", "hoy", "luego", "primero", "cada",
    }
)


def _clean_alpha(word: str) -> str:
    return re.sub(r"[^a-záéíóúüñ0-9]+", "", word.lower())


def _is_highlight_candidate(word: str) -> bool:
    clean = _clean_alpha(word)
    if not clean or clean in STOPWORDS_ES:
        return False
    if any(ch.isdigit() for ch in clean):
        return True
    return len(clean) >= 6


def _smart_short_title(text: str, max_words: int = 6) -> str:
    tokens = text.strip().split()
    if not tokens:
        return ""
    chosen = tokens[:max_words]
    while len(chosen) > 2 and _clean_alpha(chosen[-1]) in STOPWORDS_ES:
        chosen.pop()
    return " ".join(chosen).rstrip(",.;:")


def _group_subtitles(words: list[dict], palabras_por_bloque: int) -> list[dict]:
    bloques: list[dict] = []
    current: list[dict] = []

    def flush() -> None:
        if not current:
            return
        palabras_fmt = []
        has_hl = False
        for w in current:
            dest = _is_highlight_candidate(w["word"]) and not has_hl
            if dest:
                has_hl = True
            palabras_fmt.append(
                {
                    "word": w["word"],
                    "start": round(float(w["start"]), 3),
                    "end": round(float(w["end"]), 3),
                    "destacado": dest,
                }
            )
        bloques.append(
            {
                "id": len(bloques) + 1,
                "start": palabras_fmt[0]["start"],
                "end": palabras_fmt[-1]["end"],
                "texto": " ".join(p["word"] for p in palabras_fmt),
                "palabras": palabras_fmt,
            }
        )
        current.clear()

    for w in words:
        if current:
            gap = float(w["start"]) - float(current[-1]["end"])
            prev_ends_sentence = current[-1]["word"].endswith((".", "!", "?"))
            if len(current) >= palabras_por_bloque or gap > 0.45 or prev_ends_sentence:
                flush()
        current.append(w)
    flush()
    return bloques


def _build_titles(segments: list[dict], duration: float, estilo: dict) -> list[dict]:
    titulos: list[dict] = []
    trans_cfg = estilo.get("transiciones", {})
    comp_titulo = trans_cfg.get("anotacion_catalogo", "badge-pop")
    comp_cierre = trans_cfg.get("cierre_catalogo", "cta-close")

    if segments:
        first_text = segments[0].get("text", "").strip()
        hook_title = _smart_short_title(first_text, max_words=6)
        hook_end = min(duration, max(2.2, min(3.8, float(segments[0].get("end", 3.0)))))
        titulos.append(
            {
                "id": "titulo_gancho",
                "tipo": "gancho",
                "start": 0.0,
                "end": round(hook_end, 3),
                "texto": hook_title or "Reel",
                "subtexto": estilo.get("nombre", "").upper(),
                "componente_catalogo": comp_titulo,
                "activo": True,
            }
        )

    # Títulos intermedios solo si hay segmentos suficientes y duración > 12s
    if len(segments) >= 3 and duration >= 12.0:
        for idx, seg in enumerate(segments[1:-1], start=1):
            seg_txt = seg.get("text", "").strip()
            if len(seg_txt.split()) < 4:
                continue
            s_start = round(float(seg.get("start", 0.0)), 3)
            s_end = round(min(duration, s_start + 2.4), 3)
            titulos.append(
                {
                    "id": f"capitulo_{idx}",
                    "tipo": "capitulo",
                    "start": s_start,
                    "end": s_end,
                    "texto": _smart_short_title(seg_txt, max_words=5),
                    "subtexto": f"0{idx}",
                    "componente_catalogo": comp_titulo,
                    "activo": True,
                }
            )

    # Tarjeta de cierre sutil en los últimos 2.2s si el clip dura >= 6s
    if duration >= 6.0:
        cta_dur = 2.2 if duration >= 7.0 else 1.8
        titulos.append(
            {
                "id": "cierre_cta",
                "tipo": "cierre",
                "start": round(max(0.0, duration - cta_dur), 3),
                "end": round(duration, 3),
                "texto": "Guarda y síguenos",
                "subtexto": "Seguir ahora",
                "componente_catalogo": comp_cierre,
                "activo": False,  # Desactivado por defecto en clips muy cortos; actívalo en guion.json si lo deseas
            }
        )

    return titulos


def _build_transitions(
    cortes_data: dict,
    segments: list[dict],
    estilo: dict,
    escenas: list[dict] | None = None,
) -> list[dict]:
    trans_cfg = estilo.get("transiciones", {})
    comp = trans_cfg.get("componente_catalogo", "blur-in")
    dur = float(trans_cfg.get("duracion_seg", 0.30))
    transiciones: list[dict] = []

    seg_list = cortes_data.get("segmentos", [])
    if seg_list and len(seg_list) > 1:
        for idx, seg in enumerate(seg_list[1:], start=1):
            transiciones.append(
                {
                    "id": f"trans_{idx}",
                    "at": round(float(seg["new_start"]), 3),
                    "duracion": dur,
                    "tipo": comp,
                    "origen": "corte_camara",
                }
            )
    elif escenas and len(escenas) > 1:
        all_llenar = all(e.get("modo_encuadre") == "llenar" for e in escenas)
        for idx, esc in enumerate(escenas[1:], start=1):
            xfade = float(esc.get("crossfade_seg", 0.40))
            tr_tipo = "crossfade" if (all_llenar and xfade > 0.0) else comp
            tr_dur = xfade if tr_tipo == "crossfade" else dur
            transiciones.append(
                {
                    "id": f"trans_{idx}",
                    "at": round(float(esc["start"]), 3),
                    "duracion": round(tr_dur, 3),
                    "tipo": tr_tipo,
                    "origen": "cambio_escena",
                }
            )
    elif len(segments) > 1:
        for idx, seg in enumerate(segments[1:], start=1):
            transiciones.append(
                {
                    "id": f"trans_{idx}",
                    "at": round(float(seg["start"]), 3),
                    "duracion": dur,
                    "tipo": comp,
                    "origen": "cambio_frase",
                }
            )

    return transiciones


def build_guion_json(
    nombre_proyecto: str,
    modo: str,
    estilo: dict,
    transcripcion_json: Path,
    cortes_json: Path | None,
    video_fondo: Path | None,
    audio_voz: Path,
    guion_out: Path,
    forzar: bool = False,
    zoom_cortes_activo: bool = True,
    zoom_cortes_escala: float = 1.08,
    imagenes_escenas: list[str] | None = None,
    modo_encuadre_escenas: str = "captura",
    pies_escenas: list[str] | None = None,
    sin_pie_escenas: bool = False,
    sin_etiqueta_escenas: bool = False,
    sin_titulos: bool = False,
    crossfade_escenas: float = 0.40,
) -> dict:
    """Genera proyectos/<nombre>/guion.json editable. Respeta ediciones manuales si editado_manualmente=true."""
    if guion_out.exists() and not forzar:
        existing = json.loads(guion_out.read_text(encoding="utf-8"))
        if existing.get("editado_manualmente") is True:
            return {
                "guion_json": str(guion_out),
                "regenerado": False,
                "motivo": "editado_manualmente=true (usa --forzar-guion para sobrescribir)",
                "subtitulos_bloques": len(existing.get("subtitulos", [])),
                "titulos": len(existing.get("titulos", [])),
                "transiciones": len(existing.get("transiciones", [])),
                "escenas": len(existing.get("escenas", [])),
                "ritmo_camara_activo": bool(existing.get("ritmo_camara", {}).get("activo", False)),
            }

    tr = json.loads(transcripcion_json.read_text(encoding="utf-8"))
    cortes_data = json.loads(cortes_json.read_text(encoding="utf-8")) if (cortes_json and cortes_json.exists()) else {}

    duration = round(float(tr.get("duration", 0.0)), 3)
    words = tr.get("words", [])
    segments = tr.get("segments", [])
    ppb = int(estilo.get("subtitulos", {}).get("palabras_por_bloque", 4))

    subtitulos = _group_subtitles(words, palabras_por_bloque=ppb)
    titulos = _build_titles(segments, duration, estilo)
    if sin_titulos:
        for t in titulos:
            t["activo"] = False
    ritmo_camara = build_camera_zoom_plan(
        cortes_data=cortes_data if modo == "camara" else None,
        duration=duration,
        enabled=(modo == "camara" and zoom_cortes_activo),
        escala_zoom=zoom_cortes_escala,
    )
    escenas: list[dict] = []
    if modo == "voz":
        imgs = discover_scene_images(project_dir=guion_out.parent, explicit_images=imagenes_escenas)
        script_txt_path = guion_out.parent / "01_voz" / "guion_original.txt"
        script_text = script_txt_path.read_text(encoding="utf-8").strip() if script_txt_path.is_file() else None
        escenas = build_voice_scenes(
            images=imgs,
            segments=segments,
            duration=duration,
            modo_encuadre_default=modo_encuadre_escenas,
            pies_escenas=pies_escenas,
            sin_pie_escenas=sin_pie_escenas,
            sin_etiqueta_escenas=sin_etiqueta_escenas,
            words=words,
            script_text=script_text,
            crossfade_seg=crossfade_escenas,
        )
    transiciones = _build_transitions(cortes_data, segments, estilo, escenas=escenas)

    payload = {
        "version": "1.1",
        "editado_manualmente": False,
        "notas": "Puedes corregir textos, tiempos, destacados, títulos, escenas (imágenes/capturas), ritmo_camara o transiciones y correr --desde componer.",
        "proyecto": nombre_proyecto,
        "modo": modo,
        "estilo": estilo["nombre"],
        "resolucion": estilo["resolucion"],
        "duracion": duration,
        "fuentes": {
            "video_fondo": str(video_fondo) if video_fondo else None,
            "audio_voz": str(audio_voz),
            "musica_fondo": None,
        },
        "cortes": {
            "aplicados": bool(cortes_data.get("cortes_aplicados", False)),
            "tiempo_ahorrado": cortes_data.get("tiempo_ahorrado", 0.0),
            "segmentos": cortes_data.get("segmentos", []),
            "muletillas_eliminadas": cortes_data.get("muletillas_eliminadas", []),
        },
        "ritmo_camara": ritmo_camara,
        "escenas": escenas,
        "titulos": titulos,
        "transiciones": transiciones,
        "subtitulos": subtitulos,
    }

    guion_out.parent.mkdir(parents=True, exist_ok=True)
    guion_out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "guion_json": str(guion_out),
        "regenerado": True,
        "duracion": duration,
        "subtitulos_bloques": len(subtitulos),
        "titulos": len(titulos),
        "transiciones": len(transiciones),
        "escenas": len(escenas),
        "ritmo_camara_activo": bool(ritmo_camara.get("activo", False)),
    }
