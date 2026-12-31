"""Gestión de rutas de proyecto (proyectos/<nombre>/), estilos y salida sin sobrescribir."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
ESTILOS_DIR = ROOT_DIR / "estilos"
PROYECTOS_DIR = ROOT_DIR / "proyectos"
EXPORTADOS_DIR = ROOT_DIR / "exportados"


def slugify_name(raw: str) -> str:
    stem = Path(raw).stem if any(sep in raw for sep in ("/", "\\")) or "." in raw else raw
    clean = re.sub(r"[^a-zA-Z0-9_-]+", "_", stem.strip()).strip("_").lower()
    return clean or "reel"


def load_style(nombre_estilo: str) -> dict:
    style_path = ESTILOS_DIR / f"{nombre_estilo}.json"
    if not style_path.exists():
        disponibles = sorted(p.stem for p in ESTILOS_DIR.glob("*.json"))
        raise FileNotFoundError(
            f"Estilo '{nombre_estilo}' no encontrado en {ESTILOS_DIR}. "
            f"Disponibles: {', '.join(disponibles)}"
        )
    return json.loads(style_path.read_text(encoding="utf-8"))


def resolve_non_overwriting_export(nombre: str, ext: str = ".mp4", export_dir: Path | None = None) -> Path:
    """Devuelve exportados/<nombre>.mp4 o <nombre>_2.mp4, _3.mp4... sin sobrescribir nunca."""
    target_dir = export_dir if export_dir is not None else EXPORTADOS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    candidate = target_dir / f"{nombre}{ext}"
    if not candidate.exists():
        return candidate
    idx = 2
    while True:
        alt = target_dir / f"{nombre}_{idx}{ext}"
        if not alt.exists():
            return alt
        idx += 1


@dataclass(frozen=True)
class ProyectoPaths:
    nombre: str
    base: Path
    dir_voz: Path
    dir_transcripcion: Path
    dir_cortes: Path
    dir_composicion: Path
    dir_audio: Path
    guion_json: Path
    estado_json: Path

    @classmethod
    def for_name(cls, nombre: str) -> "ProyectoPaths":
        slug = slugify_name(nombre)
        base = PROYECTOS_DIR / slug
        paths = cls(
            nombre=slug,
            base=base,
            dir_voz=base / "01_voz",
            dir_transcripcion=base / "02_transcripcion",
            dir_cortes=base / "03_cortes",
            dir_composicion=base / "05_composicion",
            dir_audio=base / "06_audio",
            guion_json=base / "guion.json",
            estado_json=base / "estado.json",
        )
        for d in (
            paths.base,
            paths.dir_voz,
            paths.dir_transcripcion,
            paths.dir_cortes,
            paths.dir_composicion,
            paths.dir_audio,
        ):
            d.mkdir(parents=True, exist_ok=True)
        return paths

    def load_estado(self) -> dict:
        if self.estado_json.exists():
            return json.loads(self.estado_json.read_text(encoding="utf-8"))
        return {"nombre": self.nombre, "pasos_completados": {}}

    def save_estado(self, estado: dict) -> None:
        self.estado_json.write_text(json.dumps(estado, ensure_ascii=False, indent=2), encoding="utf-8")
