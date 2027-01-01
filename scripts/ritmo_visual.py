"""Utilidades de ritmo visual para Estudio Reals (Mejora 2).

- Modo camara: plan de zoom alternado sutil en los cortes (jump-cut punch-in 1.00x <-> 1.08x).
- Modo voz: descubrimiento, construcción y validación de escenas con imágenes y capturas en guion.json.
"""

from __future__ import annotations

import re
from pathlib import Path

from proyecto import ROOT_DIR

IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".webp"})
VALID_FRAME_MODES = frozenset({"captura", "llenar"})
VALID_ANIMATIONS = frozenset({"ken_burns_in", "ken_burns_out", "pan_lr", "fijo"})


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


def _collect_images_from_target(target: Path) -> list[Path]:
    if target.is_dir():
        return sorted(
            p.resolve()
            for p in target.iterdir()
            if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
        )
    if target.is_file() and target.suffix.lower() in IMAGE_EXTENSIONS:
        return [target.resolve()]
    return []


def discover_scene_images(
    project_dir: Path | None = None,
    explicit_images: list[str] | None = None,
    root_dir: Path = ROOT_DIR,
) -> list[Path]:
    """Localiza imágenes/capturas desde CLI (--imagenes) o carpetas del proyecto (capturas/, imagenes/)."""
    found: list[Path] = []
    seen: set[Path] = set()

    def add_path(cand: Path) -> None:
        for img in _collect_images_from_target(cand):
            if img not in seen:
                seen.add(img)
                found.append(img)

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
                    raise FileNotFoundError(f"No se encontró la imagen o carpeta de escenas: {cleaned}")
        return found

    if project_dir is not None:
        for folder_name in ("capturas", "imagenes"):
            folder = project_dir / folder_name
            if folder.is_dir():
                add_path(folder)

    return found


def _pretty_label_from_stem(stem: str, index: int) -> str:
    clean = re.sub(r"^\d+[_-]+", "", stem).replace("_", " ").replace("-", " ").strip()
    if not clean:
        return f"ESCENA {index:02d}"
    return clean[:32]


def build_voice_scenes(
    images: list[Path],
    segments: list[dict],
    duration: float,
    modo_encuadre_default: str = "captura",
    root_dir: Path = ROOT_DIR,
) -> list[dict]:
    """Distribuye imágenes/capturas en escenas sincronizadas con los segmentos o la duración total."""
    if not images:
        return []
    frame_mode = modo_encuadre_default if modo_encuadre_default in VALID_FRAME_MODES else "captura"
    dur_total = round(max(0.5, float(duration)), 3)
    n_imgs = len(images)

    # Elegir puntos de corte usando segmentos cuando calzan naturalmente; si no, reparto uniforme
    boundaries: list[tuple[float, float]] = []
    if segments and len(segments) >= n_imgs:
        per_scene = len(segments) / n_imgs
        for idx in range(n_imgs):
            s_i = int(round(idx * per_scene))
            e_i = int(round((idx + 1) * per_scene)) - 1
            s_i = max(0, min(len(segments) - 1, s_i))
            e_i = max(s_i, min(len(segments) - 1, e_i))
            t_start = 0.0 if idx == 0 else float(segments[s_i].get("start", 0.0))
            t_end = dur_total if idx == n_imgs - 1 else float(segments[min(len(segments) - 1, e_i + 1)].get("start", dur_total))
            if t_end <= t_start + 0.25:
                t_start = (dur_total * idx) / n_imgs
                t_end = (dur_total * (idx + 1)) / n_imgs
            boundaries.append((round(t_start, 3), round(t_end, 3)))
    else:
        for idx in range(n_imgs):
            boundaries.append((round((dur_total * idx) / n_imgs, 3), round((dur_total * (idx + 1)) / n_imgs, 3)))

    escenas: list[dict] = []
    for idx, (img_path, (t0, t1)) in enumerate(zip(images, boundaries), start=1):
        try:
            rel_img = str(img_path.resolve().relative_to(root_dir.resolve())).replace("\\", "/")
        except ValueError:
            rel_img = str(img_path.resolve())

        escenas.append(
            {
                "id": f"escena_{idx}",
                "start": t0,
                "end": t1,
                "imagen": rel_img,
                "modo_encuadre": frame_mode,
                "animacion": "ken_burns_in" if (idx % 2 == 1) else "ken_burns_out",
                "etiqueta": f"ESCENA {idx:02d}",
                "pie": _pretty_label_from_stem(img_path.stem, idx),
                "activo": True,
            }
        )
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
) -> list[dict]:
    """Valida, resuelve rutas y acota tiempos de las escenas activas antes de componer en HyperFrames."""
    if not escenas:
        return []
    dur_total = max(0.5, float(duration))
    normalized: list[dict] = []

    for idx, esc in enumerate(escenas):
        if not esc.get("activo", True):
            continue
        raw_img = str(esc.get("imagen", "")).strip()
        if not raw_img:
            continue
        img_path = resolve_scene_image_path(raw_img, guion_dir=guion_dir, root_dir=root_dir)
        if img_path.suffix.lower() not in IMAGE_EXTENSIONS:
            raise ValueError(
                f"Formato de imagen no soportado en escena '{esc.get('id', idx)}': {img_path.suffix}"
            )

        start = round(max(0.0, min(dur_total - 0.1, float(esc.get("start", 0.0)))), 3)
        end = round(max(start + 0.1, min(dur_total, float(esc.get("end", dur_total)))), 3)
        frame_mode = str(esc.get("modo_encuadre", "captura")).strip().lower()
        if frame_mode not in VALID_FRAME_MODES:
            frame_mode = "captura"
        anim = str(esc.get("animacion", "ken_burns_in")).strip().lower()
        if anim not in VALID_ANIMATIONS:
            anim = "ken_burns_in"

        normalized.append(
            {
                "id": re.sub(r"[^a-zA-Z0-9_-]+", "_", str(esc.get("id", f"escena_{idx + 1}"))),
                "index": len(normalized),
                "start": start,
                "end": end,
                "imagen_path": img_path,
                "modo_encuadre": frame_mode,
                "animacion": anim,
                "etiqueta": str(esc.get("etiqueta", "")).strip(),
                "pie": str(esc.get("pie", "")).strip(),
            }
        )

    normalized.sort(key=lambda e: (e["start"], e["index"]))
    for i, item in enumerate(normalized):
        item["index"] = i
    return normalized
