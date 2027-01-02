"""Utilidades de ritmo visual para Estudio Reals (Mejora 2).

- Modo camara: plan de zoom alternado sutil en los cortes (jump-cut punch-in 1.00x <-> 1.08x).
- Modo voz: descubrimiento, construcción y validación de escenas con imágenes y capturas en guion.json.
"""

from __future__ import annotations

import re
from pathlib import Path

from proyecto import ROOT_DIR

IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".webp"})
VIDEO_EXTENSIONS = frozenset({".mp4", ".mov", ".webm"})
SCENE_MEDIA_EXTENSIONS = IMAGE_EXTENSIONS | VIDEO_EXTENSIONS
VALID_FRAME_MODES = frozenset({"captura", "llenar"})
VALID_ANIMATIONS = frozenset({"ken_burns_in", "ken_burns_out", "pan_lr", "pan_rl", "fijo", "video_clip"})
ANIMATION_CYCLE = ("ken_burns_in", "ken_burns_out", "pan_lr", "pan_rl")
DEFAULT_CROSSFADE_SEG = 0.40
DEFAULT_MAX_PIE_CHARS = 84
_SENTENCE_END_CHARS = (".", "!", "?", "…")
_CLAUSE_END_CHARS = (",", ";", ":", "—")
_SLOT_PREFIX_RE = re.compile(r"^(?:(?:escena|clip|scene|video)[_-]*)?0*(\d+)(?:[_-]|$)", flags=re.IGNORECASE)


def build_camera_zoom_plan(
    cortes_data: dict | None,
    duration: float,
    enabled: bool = True,
    escala_base: float = 1.0,
    escala_zoom: float = 1.08,
    origen_y: str = "35%",
    suavizado_seg: float = 0.0,
) -> dict:
    """Construye el plan de zoom alternado sutil por segmento cortado para modo camara."""
    base = round(max(1.0, float(escala_base)), 4)
    zoom = round(max(base, min(1.25, float(escala_zoom))), 4)
    dur_total = round(max(0.1, float(duration)), 3)
    suav = round(max(0.0, min(0.35, float(suavizado_seg))), 3)

    seg_list = (cortes_data or {}).get("segmentos") or []
    if not enabled or zoom <= base or len(seg_list) < 2:
        return {
            "zoom_alternado": bool(enabled),
            "activo": False,
            "escala_base": base,
            "escala_zoom": zoom,
            "origen_y": str(origen_y),
            "suavizado_seg": suav,
            "segmentos": [
                {
                    "index": 0,
                    "start": 0.0,
                    "end": dur_total,
                    "scale": base,
                }
            ],
        }

    plan_segments: list[dict] = []
    for idx, seg in enumerate(seg_list):
        s_start = round(max(0.0, float(seg.get("new_start", 0.0))), 3)
        raw_end = float(seg.get("new_end", dur_total))
        s_end = round(min(dur_total, raw_end), 3)
        if idx == len(seg_list) - 1:
            s_end = max(s_end, dur_total)
        if s_end <= s_start:
            continue
        plan_segments.append(
            {
                "index": idx,
                "start": s_start,
                "end": s_end,
                "scale": zoom if (idx % 2 == 1) else base,
            }
        )

    return {
        "zoom_alternado": True,
        "activo": len(plan_segments) >= 2,
        "escala_base": base,
        "escala_zoom": zoom,
        "origen_y": str(origen_y),
        "suavizado_seg": suav,
        "segmentos": plan_segments,
    }


def is_video_scene_file(path: Path) -> bool:
    return path.suffix.lower() in VIDEO_EXTENSIONS


def extract_scene_slot(path: Path) -> int | None:
    """Extrae el número de escena de nombres como 01.mp4, 01_venus.mp4, escena_02.mp4 o clip_3.mp4."""
    m = _SLOT_PREFIX_RE.match(path.stem.strip())
    if not m:
        return None
    val = int(m.group(1))
    return val if val >= 1 else None


def _collect_media_from_target(target: Path) -> list[Path]:
    if target.is_dir():
        return sorted(
            p.resolve()
            for p in target.iterdir()
            if p.is_file() and p.suffix.lower() in SCENE_MEDIA_EXTENSIONS
        )
    if target.is_file() and target.suffix.lower() in SCENE_MEDIA_EXTENSIONS:
        return [target.resolve()]
    return []


def _merge_scene_media_candidates(candidates: list[Path]) -> list[Path]:
    """Combina imágenes y clips .mp4; si un clip comparte número de escena o nombre con una imagen, el clip la reemplaza."""
    by_slot: dict[int, Path] = {}
    by_stem: dict[str, Path] = {}
    unslotted_order: list[str] = []

    for path in candidates:
        slot = extract_scene_slot(path)
        if slot is not None:
            existing = by_slot.get(slot)
            if existing is None or (is_video_scene_file(path) and not is_video_scene_file(existing)):
                by_slot[slot] = path
        else:
            key = path.stem.lower()
            existing = by_stem.get(key)
            if existing is None:
                by_stem[key] = path
                unslotted_order.append(key)
            elif is_video_scene_file(path) and not is_video_scene_file(existing):
                by_stem[key] = path

    merged = [by_slot[s] for s in sorted(by_slot)]
    merged.extend(by_stem[k] for k in unslotted_order)
    return merged


def discover_scene_images(
    project_dir: Path | None = None,
    explicit_images: list[str] | None = None,
    root_dir: Path = ROOT_DIR,
) -> list[Path]:
    """Localiza imágenes y clips .mp4 desde CLI (--imagenes/--escenas) o carpetas del proyecto (clips/, videos/, imagenes/, capturas/).

    Si existe un clip .mp4 con el mismo número de escena (p. ej. 01.mp4 o 01_venus.mp4) que una imagen (01_venus.jpg),
    el clip reemplaza automáticamente a esa imagen en su escena.
    """
    candidates: list[Path] = []
    seen: set[Path] = set()

    def add_path(cand: Path) -> None:
        for media_file in _collect_media_from_target(cand):
            if media_file not in seen:
                seen.add(media_file)
                candidates.append(media_file)

    if explicit_images:
        for raw in explicit_images:
            for item in str(raw).split(","):
                cleaned = item.strip()
                if not cleaned:
                    continue
                p = Path(cleaned)
                if p.exists():
                    add_path(p)
                elif project_dir is not None and (project_dir / cleaned).exists():
                    add_path(project_dir / cleaned)
                elif (root_dir / cleaned).exists():
                    add_path(root_dir / cleaned)
                else:
                    raise FileNotFoundError(f"No se encontró el archivo o carpeta de escenas: {cleaned}")
        return _merge_scene_media_candidates(candidates)

    if project_dir is not None:
        for folder_name in ("clips", "videos", "capturas", "imagenes"):
            folder = project_dir / folder_name
            if folder.is_dir():
                add_path(folder)

    return _merge_scene_media_candidates(candidates)


discover_scene_media = discover_scene_images


def format_scene_caption(text: str | None, max_chars: int = DEFAULT_MAX_PIE_CHARS) -> str:
    """Limpia un pie de escena y, si supera max_chars, lo recorta en palabra completa con '…'.

    Nunca corta a mitad de palabra (salvo una única palabra más larga que max_chars).
    Devuelve '' si text es None o vacío.
    """
    if text is None:
        return ""
    clean = re.sub(r"\s+", " ", str(text)).strip()
    if not clean or max_chars <= 0 or len(clean) <= max_chars:
        return clean

    limit = max(1, max_chars - 1)  # reservar 1 carácter para "…"
    if len(clean) > limit and clean[limit] == " ":
        trimmed = clean[:limit].rstrip(" ,;:-")
    else:
        cut = clean[:limit]
        last_space = cut.rfind(" ")
        if last_space > 0:
            trimmed = cut[:last_space].rstrip(" ,;:-")
        else:
            trimmed = cut.rstrip(" ,;:-")
    return f"{trimmed}…" if trimmed else f"{clean[:limit]}…"


def parse_scene_captions(raw_captions: list[str] | None) -> list[str]:
    """Expande argumentos CLI --pie-escenas (repetibles o separados por '|') conservando vacíos."""
    if not raw_captions:
        return []
    parsed: list[str] = []
    for item in raw_captions:
        parts = str(item).split("|")
        for part in parts:
            parsed.append(part.strip())
    return parsed


def _pretty_label_from_stem(
    stem: str,
    index: int,
    max_chars: int = DEFAULT_MAX_PIE_CHARS,
) -> str:
    clean = re.sub(r"^\d+[_-]+", "", stem).replace("_", " ").replace("-", " ")
    clean = re.sub(r"\s+", " ", clean).strip()
    if not clean:
        return f"ESCENA {index:02d}"
    return format_scene_caption(clean, max_chars=max_chars)


def _word_ends_with(word: str, chars: tuple[str, ...]) -> bool:
    stripped = str(word).strip().rstrip("\"'”’)]")
    return bool(stripped) and stripped.endswith(chars)


def extract_script_scene_blocks(script_text: str | None) -> list[str]:
    """Extrae bloques de escena del guion original (por párrafos en blanco o, si no hay, por líneas)."""
    if not script_text or not script_text.strip():
        return []
    normalized = script_text.replace("\r\n", "\n").replace("\r", "\n").strip()
    paragraphs = [
        re.sub(r"\s+", " ", p).strip()
        for p in re.split(r"\n\s*\n+", normalized)
        if p.strip()
    ]
    if len(paragraphs) > 1:
        return paragraphs
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in normalized.split("\n") if ln.strip()]
    return lines if len(lines) > 1 else paragraphs


def extract_sentence_spans(
    words: list[dict] | None,
    segments: list[dict] | None,
    duration: float,
    pause_threshold: float = 0.65,
) -> list[dict]:
    """Construye frases completas con sus tiempos reales a partir de `words` (o `segments` como respaldo)."""
    dur_total = max(0.5, float(duration))
    spans: list[dict] = []

    if words:
        buf: list[dict] = []

        def flush_buf() -> None:
            if not buf:
                return
            spans.append(
                {
                    "start": round(max(0.0, float(buf[0]["start"])), 3),
                    "end": round(min(dur_total, max(float(buf[-1]["end"]), float(buf[0]["start"]) + 0.05)), 3),
                    "text": " ".join(str(w["word"]).strip() for w in buf),
                    "words": list(buf),
                }
            )
            buf.clear()

        for w in words:
            if buf:
                gap = float(w["start"]) - float(buf[-1]["end"])
                if _word_ends_with(buf[-1]["word"], _SENTENCE_END_CHARS) or gap >= pause_threshold:
                    flush_buf()
            buf.append(w)
        flush_buf()
        return spans

    for seg in segments or []:
        text = str(seg.get("text", "")).strip()
        seg_words = list(seg.get("words") or [])
        s0 = round(max(0.0, float(seg.get("start", 0.0))), 3)
        s1 = round(min(dur_total, max(s0 + 0.05, float(seg.get("end", s0 + 0.5)))), 3)
        spans.append({"start": s0, "end": s1, "text": text, "words": seg_words})
    return spans


def _spans_to_continuous_boundaries(spans: list[dict], dur_total: float) -> list[tuple[float, float]]:
    """Convierte tramos de frase en fronteras continuas [0..dur_total], cortando en la pausa previa a cada frase."""
    if not spans:
        return []
    n = len(spans)
    cuts: list[float] = [0.0]
    for i in range(1, n):
        prev_end = float(spans[i - 1]["end"])
        curr_start = float(spans[i]["start"])
        if curr_start > prev_end:
            # Cortar suavemente en el punto medio de la pausa natural entre frases
            cut = round((prev_end + curr_start) / 2.0, 3)
        else:
            cut = round(curr_start, 3)
        cut = max(cuts[-1] + 0.15, min(dur_total - 0.15 * (n - i), cut))
        cuts.append(round(cut, 3))
    cuts.append(round(dur_total, 3))
    return [(cuts[i], cuts[i + 1]) for i in range(n)]


def _align_blocks_to_words(
    blocks: list[str],
    words: list[dict],
    dur_total: float,
) -> list[dict] | None:
    """Mapea N bloques exactos del guion original sobre las palabras alineadas de transcripcion.json."""
    if not blocks or not words:
        return None
    block_counts = [len(b.split()) for b in blocks]
    total_block_words = sum(block_counts)
    if total_block_words <= 0 or any(c == 0 for c in block_counts):
        return None
    # Solo usar mapeo directo si el conteo coincide (exacto tras alineación) o casi exacto (<= 2 palabras diff)
    if abs(total_block_words - len(words)) > max(2, int(len(words) * 0.05)):
        return None

    spans: list[dict] = []
    cursor = 0
    n_words = len(words)
    for idx, (block_txt, count) in enumerate(zip(blocks, block_counts)):
        if idx == len(blocks) - 1:
            end_idx = n_words
        else:
            remaining_blocks = len(blocks) - 1 - idx
            scaled = max(1, int(round(count * (n_words / total_block_words))))
            end_idx = min(n_words - remaining_blocks, cursor + scaled)
        chunk = words[cursor:end_idx]
        if not chunk:
            return None
        spans.append(
            {
                "start": round(float(chunk[0]["start"]), 3),
                "end": round(float(chunk[-1]["end"]), 3),
                "text": block_txt,
                "words": chunk,
            }
        )
        cursor = end_idx
    return spans


def _partition_spans_balanced(spans: list[dict], k: int, dur_total: float) -> list[dict]:
    """Agrupa M frases contiguas en exactamente K escenas minimizando el desbalance de duración."""
    m = len(spans)
    if k >= m:
        return list(spans)

    # Duración efectiva de cada frase (incluyendo la pausa hasta la siguiente frase)
    weights: list[float] = []
    for i, sp in enumerate(spans):
        nxt_start = float(spans[i + 1]["start"]) if i + 1 < m else dur_total
        w = max(0.25, nxt_start - float(sp["start"]))
        weights.append(w)
    target = sum(weights) / k

    prefix = [0.0]
    for w in weights:
        prefix.append(prefix[-1] + w)

    inf = float("inf")
    dp = [[inf] * (m + 1) for _ in range(k + 1)]
    parent = [[-1] * (m + 1) for _ in range(k + 1)]
    dp[0][0] = 0.0

    for g in range(1, k + 1):
        for j in range(g, m - (k - g) + 1):
            for i in range(g - 1, j):
                cost = dp[g - 1][i] + (prefix[j] - prefix[i] - target) ** 2
                if cost < dp[g][j]:
                    dp[g][j] = cost
                    parent[g][j] = i

    groups_idx: list[tuple[int, int]] = []
    cur = m
    for g in range(k, 0, -1):
        prev = parent[g][cur]
        groups_idx.append((prev, cur))
        cur = prev
    groups_idx.reverse()

    merged: list[dict] = []
    for i0, i1 in groups_idx:
        chunk = spans[i0:i1]
        all_words: list[dict] = []
        for c in chunk:
            all_words.extend(c.get("words") or [])
        merged.append(
            {
                "start": chunk[0]["start"],
                "end": chunk[-1]["end"],
                "text": " ".join(c["text"] for c in chunk if c.get("text")).strip(),
                "words": all_words,
            }
        )
    return merged


def _split_span_on_clause_or_pause(span: dict) -> tuple[dict, dict] | None:
    """Divide una frase larga en dos mitades válidas por cláusula (','/';'/':') o mayor pausa, nunca a mitad de palabra."""
    wlist = span.get("words") or []
    if len(wlist) < 4:
        return None
    mid_time = (float(wlist[0]["start"]) + float(wlist[-1]["end"])) / 2.0
    total_dur = max(0.2, float(wlist[-1]["end"]) - float(wlist[0]["start"]))

    best_idx = -1
    best_score = -1e9
    for idx in range(2, len(wlist) - 1):
        prev_w = wlist[idx - 1]
        curr_w = wlist[idx]
        gap = max(0.0, float(curr_w["start"]) - float(prev_w["end"]))
        is_clause = _word_ends_with(prev_w["word"], _CLAUSE_END_CHARS)
        balance_penalty = abs(float(curr_w["start"]) - mid_time) / total_dur
        score = (2.0 if is_clause else 0.0) + gap * 3.0 - balance_penalty * 1.4
        if score > best_score:
            best_score = score
            best_idx = idx

    if best_idx <= 0:
        return None
    left_w = wlist[:best_idx]
    right_w = wlist[best_idx:]
    return (
        {
            "start": round(float(left_w[0]["start"]), 3),
            "end": round(float(left_w[-1]["end"]), 3),
            "text": " ".join(str(w["word"]) for w in left_w),
            "words": left_w,
        },
        {
            "start": round(float(right_w[0]["start"]), 3),
            "end": round(float(right_w[-1]["end"]), 3),
            "text": " ".join(str(w["word"]) for w in right_w),
            "words": right_w,
        },
    )


def build_voice_scenes(
    images: list[Path],
    segments: list[dict],
    duration: float,
    modo_encuadre_default: str = "captura",
    root_dir: Path = ROOT_DIR,
    pies_escenas: list[str] | None = None,
    sin_pie_escenas: bool = False,
    sin_etiqueta_escenas: bool = False,
    max_pie_chars: int = DEFAULT_MAX_PIE_CHARS,
    words: list[dict] | None = None,
    script_text: str | None = None,
    crossfade_seg: float = DEFAULT_CROSSFADE_SEG,
) -> list[dict]:
    """Distribuye imágenes/capturas en escenas sincronizadas por frase (o bloques de guion).

    Prioridad de sincronización:
    1. Bloques/párrafos del guion original cuando su cantidad coincide con el número de imágenes.
    2. Frases completas (por puntuación `.`/`!`/`?`/`…` o pausas) 1-a-1 o agrupadas por duración balanceada.
    3. División por cláusula (`,`/`;`/`:`) o mayor pausa entre palabras (nunca a mitad de palabra) si hay menos frases que imágenes.
    4. Reparto uniforme solo si no hay timestamps de palabras ni segmentos.
    """
    if not images:
        return []
    frame_mode = modo_encuadre_default if modo_encuadre_default in VALID_FRAME_MODES else "captura"
    dur_total = round(max(0.5, float(duration)), 3)
    n_imgs = len(images)
    manual_pies = parse_scene_captions(pies_escenas) if pies_escenas is not None else None

    scene_spans: list[dict] = []
    sync_mode = "uniforme"

    # Nivel 1: Bloques/párrafos explícitos del guion original (coincidencia exacta 1-a-1 con las imágenes)
    script_blocks = extract_script_scene_blocks(script_text)
    if words and len(script_blocks) == n_imgs:
        aligned = _align_blocks_to_words(script_blocks, words, dur_total)
        if aligned is not None:
            scene_spans = aligned
            sync_mode = "bloque_guion"

    # Nivel 2 y 3: Sincronización por frases reales desde words (o segments)
    if not scene_spans:
        sentence_spans = extract_sentence_spans(words, segments, dur_total)
        if sentence_spans:
            if len(sentence_spans) == n_imgs:
                scene_spans = sentence_spans
                sync_mode = "frase_exacta"
            elif len(sentence_spans) > n_imgs:
                scene_spans = _partition_spans_balanced(sentence_spans, n_imgs, dur_total)
                sync_mode = "frases_agrupadas"
            else:
                working = list(sentence_spans)
                while len(working) < n_imgs:
                    # Dividir el tramo más largo que tenga suficientes palabras
                    split_candidates = [
                        (idx, float(sp["end"]) - float(sp["start"]))
                        for idx, sp in enumerate(working)
                        if len(sp.get("words") or []) >= 4
                    ]
                    if not split_candidates:
                        break
                    longest_idx = max(split_candidates, key=lambda x: x[1])[0]
                    parts = _split_span_on_clause_or_pause(working[longest_idx])
                    if parts is None:
                        break
                    working[longest_idx : longest_idx + 1] = [parts[0], parts[1]]
                if len(working) == n_imgs:
                    scene_spans = working
                    sync_mode = "clausula_pausa"

    if scene_spans and len(scene_spans) == n_imgs:
        boundaries = _spans_to_continuous_boundaries(scene_spans, dur_total)
        frases_out = [str(sp.get("text", "")).strip() for sp in scene_spans]
    else:
        boundaries = [
            (round((dur_total * idx) / n_imgs, 3), round((dur_total * (idx + 1)) / n_imgs, 3))
            for idx in range(n_imgs)
        ]
        frases_out = [""] * n_imgs
        sync_mode = "uniforme"

    hide_etiqueta = sin_etiqueta_escenas or (sin_pie_escenas and frame_mode == "llenar")
    xfade = round(max(0.0, min(1.2, float(crossfade_seg))), 3)

    escenas: list[dict] = []
    img_anim_idx = 0
    for idx, (media_path, (t0, t1), frase_txt) in enumerate(zip(images, boundaries, frases_out), start=1):
        try:
            rel_media = str(media_path.resolve().relative_to(root_dir.resolve())).replace("\\", "/")
        except ValueError:
            rel_media = str(media_path.resolve())

        is_vid = is_video_scene_file(media_path)
        esc_frame_mode = "llenar" if is_vid else frame_mode

        if sin_pie_escenas or is_vid:
            pie = ""
        elif manual_pies is not None and (idx - 1) < len(manual_pies):
            pie = format_scene_caption(manual_pies[idx - 1], max_chars=max_pie_chars)
        else:
            pie = _pretty_label_from_stem(media_path.stem, idx, max_chars=max_pie_chars)

        if is_vid:
            anim = "video_clip"
        else:
            anim = ANIMATION_CYCLE[img_anim_idx % len(ANIMATION_CYCLE)]
            img_anim_idx += 1

        scene_entry: dict = {
            "id": f"escena_{idx}",
            "tipo_media": "video" if is_vid else "imagen",
            "start": t0,
            "end": t1,
            "modo_encuadre": esc_frame_mode,
            "animacion": anim,
            "crossfade_seg": xfade if esc_frame_mode == "llenar" else 0.0,
            "sin_audio": True if is_vid else False,
            "etiqueta": "" if (hide_etiqueta or is_vid) else f"ESCENA {idx:02d}",
            "pie": pie,
            "frase": frase_txt,
            "sincronizacion": sync_mode,
            "activo": True,
        }
        if is_vid:
            scene_entry["clip"] = rel_media
        else:
            scene_entry["imagen"] = rel_media
        escenas.append(scene_entry)
    return escenas


def resolve_scene_image_path(raw_path: str, guion_dir: Path, root_dir: Path = ROOT_DIR) -> Path:
    p = Path(raw_path)
    candidates = [p] if p.is_absolute() else [guion_dir / p, root_dir / p, p]
    for cand in candidates:
        if cand.is_file():
            return cand.resolve()
    raise FileNotFoundError(
        f"No se encontró la imagen de escena '{raw_path}' (buscada en {guion_dir} y {root_dir})."
    )


def normalize_scenes_for_composition(
    escenas: list[dict] | None,
    duration: float,
    guion_dir: Path,
    root_dir: Path = ROOT_DIR,
    max_pie_chars: int = DEFAULT_MAX_PIE_CHARS,
) -> list[dict]:
    """Valida, resuelve rutas y acota tiempos de las escenas activas antes de componer en HyperFrames."""
    if not escenas:
        return []
    dur_total = max(0.5, float(duration))
    normalized: list[dict] = []

    for idx, esc in enumerate(escenas):
        if not esc.get("activo", True):
            continue
        raw_media = str(
            esc.get("clip") or esc.get("video") or esc.get("imagen") or esc.get("archivo") or ""
        ).strip()
        if not raw_media:
            continue
        media_path = resolve_scene_image_path(raw_media, guion_dir=guion_dir, root_dir=root_dir)
        if media_path.suffix.lower() not in SCENE_MEDIA_EXTENSIONS:
            raise ValueError(
                f"Formato multimedia no soportado en escena '{esc.get('id', idx)}': {media_path.suffix}"
            )

        is_vid = is_video_scene_file(media_path)
        start = round(max(0.0, min(dur_total - 0.1, float(esc.get("start", 0.0)))), 3)
        end = round(max(start + 0.1, min(dur_total, float(esc.get("end", dur_total)))), 3)
        frame_mode = "llenar" if is_vid else str(esc.get("modo_encuadre", "captura")).strip().lower()
        if frame_mode not in VALID_FRAME_MODES:
            frame_mode = "captura"
        anim = "video_clip" if is_vid else str(esc.get("animacion", "ken_burns_in")).strip().lower()
        if anim not in VALID_ANIMATIONS:
            anim = "ken_burns_in"

        raw_xfade = esc.get("crossfade_seg")
        xfade = (
            round(max(0.0, min(1.2, float(raw_xfade))), 3)
            if raw_xfade is not None
            else (DEFAULT_CROSSFADE_SEG if frame_mode == "llenar" else 0.0)
        )

        raw_etiqueta = esc.get("etiqueta")
        raw_pie = esc.get("pie")
        etiqueta = "" if (raw_etiqueta is None or is_vid) else str(raw_etiqueta).strip()
        pie = "" if is_vid else format_scene_caption(raw_pie, max_chars=max_pie_chars)

        normalized.append(
            {
                "id": re.sub(r"[^a-zA-Z0-9_-]+", "_", str(esc.get("id", f"escena_{idx + 1}"))),
                "index": len(normalized),
                "tipo_media": "video" if is_vid else "imagen",
                "start": start,
                "end": end,
                "imagen_path": media_path,
                "media_path": media_path,
                "modo_encuadre": frame_mode,
                "animacion": anim,
                "crossfade_seg": xfade,
                "sin_audio": True if is_vid else False,
                "etiqueta": etiqueta,
                "pie": pie,
            }
        )

    normalized.sort(key=lambda e: (e["start"], e["index"]))
    for i, item in enumerate(normalized):
        item["index"] = i
    return normalized
