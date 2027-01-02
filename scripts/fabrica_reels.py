"""Fábrica de Reels 3D reutilizable (Three.js + HyperFrames + Whisper + Edge TTS + FFmpeg).

Flujo en dos pasos (espera aprobación humana antes de renderizar):
  1) Preparar guion, plan de escenas 3D y fuentes verificadas:
     uv run scripts/fabrica_reels.py preparar --tema "3 curiosidades de Marte" --estilo storytelling
  2) Tras revisar y aprobar el plan, renderizar video 3D + portada PNG + .txt completo (descripción, hashtags, fuentes y créditos):
     uv run scripts/fabrica_reels.py renderizar --proyecto proyectos/3_curiosidades_de_marte --aprobar
"""

from __future__ import annotations

import argparse
import html
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from audio_mix import format_music_credit_text, resolve_style_music, run_audio_export_step
from ffmpeg_utils import build_env_with_ffmpeg
from guion import build_guion_json
from media import probe_info
from pipeline import paso_transcribir, paso_voz
from proyecto import ProyectoPaths, ROOT_DIR, load_style, resolve_non_overwriting_export, slugify_name
from ritmo_visual import build_voice_scenes

PLANTILLAS_DIR = ROOT_DIR / "plantillas_3d"
CATALOGO_PATH = PLANTILLAS_DIR / "catalogo.json"
TEXTURAS_DIR = ROOT_DIR / "assets" / "texturas"
THREE_BUILD_DIR = ROOT_DIR / "node_modules" / "three" / "build"

TEXTURE_LABELS: dict[str, str] = {
    "venus_atmosfera.jpg": "Venus (atmósfera)",
    "venus_superficie.jpg": "Venus (superficie)",
    "marte.jpg": "Marte",
    "sol.jpg": "Sol",
    "luna.jpg": "Luna",
    "tierra_dia.jpg": "Tierra",
    "tierra_nubes.jpg": "Tierra (nubes)",
    "via_lactea.jpg": "Vía Láctea",
}


def load_template_catalog(catalog_path: Path = CATALOGO_PATH) -> dict:
    if not catalog_path.is_file():
        raise FileNotFoundError(f"No se encontró el catálogo de plantillas 3D: {catalog_path}")
    return json.loads(catalog_path.read_text(encoding="utf-8"))


def _builtin_topic_blueprints() -> list[tuple[tuple[str, ...], dict]]:
    """Paquetes temáticos verificados con fuentes oficiales NASA/ESA que reutilizan las 5 plantillas 3D."""
    mars_pack = {
        "titulo_tema": "3 curiosidades de Marte",
        "estilo_recomendado": "storytelling",
        "velocidad_recomendada": "+4%",
        "gancho": {
            "activo": True,
            "subtitulo": "PLANETA ROJO",
            "frase_grande": "Un volcán 3 veces el Everest",
            "palabra_acento": "3 veces",
            "color_acento": "#fb923c",
            "duracion_seg": 2.4,
        },
        "escenas": [
            {
                "id": "escena_1",
                "plantilla": "planeta_3d",
                "frase": "En Marte existe un volcán casi tres veces más alto que el Everest.",
                "fuente": {
                    "entidad": "NASA Science — Mars Facts",
                    "dato": "Olympus Mons, el volcán más grande del sistema solar (~25–27 km de altura; más de 3 veces el Monte Everest).",
                    "url": "https://science.nasa.gov/mars/facts/",
                },
                "params": {
                    "textura": "marte.jpg",
                    "textura_secundaria": None,
                    "mezcla_secundaria": 0.0,
                    "tinte": "#ffffff",
                    "halo_color": "#fb923c",
                    "halo_noche": "#9a3412",
                    "halo_intensidad": 1.85,
                    "nubes_extra": False,
                    "velocidad_rotacion": 0.28,
                    "inclinacion_z": 12.0,
                    "nebulosa_color_a": "#1e1018",
                    "nebulosa_color_b": "#4a1d0d",
                    "brillo_solar_color": "#fb923c",
                    "impulso_inicial": True,
                },
            },
            {
                "id": "escena_2",
                "plantilla": "orbita_3d",
                "frase": "Primera: un año en Marte dura seiscientos ochenta y siete días terrestres, casi el doble que el nuestro, porque orbita mucho más lejos del Sol.",
                "fuente": {
                    "entidad": "NASA Science — Mars Facts",
                    "dato": "Una órbita completa de Marte alrededor del Sol dura 687 días terrestres (668.6 soles marcianos).",
                    "url": "https://science.nasa.gov/mars/facts/",
                },
                "params": {
                    "estrella_textura": "sol.jpg",
                    "planeta_textura": "marte.jpg",
                    "planeta_secundaria": None,
                    "planeta_halo_color": "#fb923c",
                    "planeta_halo_noche": "#9a3412",
                    "planeta_nubes_extra": False,
                    "planeta_escala": 0.54,
                    "planeta_rotacion": 0.36,
                    "orbita_rx": 2.25,
                    "orbita_rz": 2.1,
                    "orbita_color": "#fb923c",
                    "angulo_inicio": -0.95,
                    "angulo_barrido": 1.58,
                },
            },
            {
                "id": "escena_3",
                "plantilla": "pulso_cosmico_3d",
                "frase": "Segunda: sus tormentas de polvo pueden envolver todo el planeta durante meses y oscurecer el cielo por completo.",
                "fuente": {
                    "entidad": "NASA Science — Mars Facts (Dust Storms)",
                    "dato": "Los vientos en la delgada atmósfera marciana levantan polvo fino formando tormentas capaces de cubrir todo el planeta.",
                    "url": "https://science.nasa.gov/mars/facts/",
                },
                "params": {
                    "mostrar_haces": False,
                    "color_nucleo_oscuro": "#9a3412",
                    "color_nucleo_brillante": "#fdba74",
                    "color_corona_interna": "#ffedd5",
                    "color_corona_externa": "#ea580c",
                    "color_ondas_a": "#fb923c",
                    "color_ondas_b": "#fde68a",
                    "nebulosa_color_a": "#24110b",
                    "nebulosa_color_b": "#431407",
                    "radio_nucleo": 0.44,
                    "velocidad_giro": 1.45,
                    "num_ondas": 4,
                },
            },
            {
                "id": "escena_4",
                "plantilla": "superficie_y_astro_3d",
                "frase": "Tercera: los atardeceres en Marte son azules, porque el polvo fino en el aire deja pasar mejor la luz azul cerca del Sol.",
                "fuente": {
                    "entidad": "NASA / JPL — Curiosity Rover (Cráter Gale, 2015)",
                    "dato": "El polvo fino marciano dispersa la luz roja en el cielo y permite que la luz azul penetre hacia adelante, tiñendo de azul el atardecer alrededor del Sol.",
                    "url": "https://science.nasa.gov/mars/",
                },
                "params": {
                    "suelo_textura": "marte.jpg",
                    "suelo_tinte": "#dc7e52",
                    "cielo_color": "#081020",
                    "horizonte_brillo_color": "#60a5fa",
                    "horizonte_brillo_fuerza": 0.72,
                    "con_huella": False,
                    "astro_textura": "sol.jpg",
                    "astro_nubes": None,
                    "astro_es_sol": True,
                    "astro_halo_color": "#60a5fa",
                    "astro_radio": 0.56,
                    "astro_pos_y": 1.15,
                    "camara_avance": 1.15,
                },
            },
            {
                "id": "escena_5",
                "plantilla": "cielo_silueta_3d",
                "frase": "¿Cuál de estos datos de Marte te sorprendió más? Sígueme para más curiosidades.",
                "fuente": {
                    "entidad": "Cierre editorial",
                    "dato": "Llamado a la interacción con la audiencia.",
                    "url": "",
                },
                "params": {
                    "cielo_textura": "via_lactea.jpg",
                    "color_banda_azul": "#1e3a8a",
                    "color_banda_dorada": "#fb923c",
                    "color_borde_montana": "rgba(251, 146, 60, 0.28)",
                    "velocidad_cielo": 0.024,
                    "con_estrella_fugaz": True,
                    "mostrar_silueta": True,
                },
            },
        ],
        "publicacion": {
            "descripcion": (
                "Marte esconde extremos difíciles de imaginar: un volcán casi tres veces más alto que el Everest, "
                "años de 687 días terrestres, tormentas de polvo planetarias y atardeceres azules.\n\n"
                "¿Cuál de estas 3 curiosidades del planeta rojo te sorprendió más? Te leo en los comentarios."
            ),
            "hashtags": [
                "#Marte",
                "#Espacio",
                "#Astronomia",
                "#CuriosidadesDelEspacio",
                "#Ciencia",
                "#NASA",
                "#PlanetaRojo",
            ],
        },
    }

    venus_space_pack = {
        "titulo_tema": "3 curiosidades del espacio",
        "estilo_recomendado": "storytelling",
        "velocidad_recomendada": "+4%",
        "gancho": {
            "activo": True,
            "subtitulo": "ESPACIO PROFUNDO",
            "frase_grande": "Un día más largo que un año",
            "palabra_acento": "más largo",
            "color_acento": "#fbbf24",
            "duracion_seg": 2.4,
        },
        "escenas": [
            {
                "id": "escena_1",
                "plantilla": "planeta_3d",
                "frase": "En Venus, un día dura más que un año.",
                "fuente": {
                    "entidad": "NASA Science — Venus Facts",
                    "dato": "Un día sideral en Venus (243 días terrestres) es más largo que su año orbital (225 días terrestres).",
                    "url": "https://science.nasa.gov/venus/facts/",
                },
                "params": {
                    "textura": "venus_atmosfera.jpg",
                    "textura_secundaria": "venus_superficie.jpg",
                    "impulso_inicial": True,
                },
            },
            {
                "id": "escena_2",
                "plantilla": "orbita_3d",
                "frase": "Primera: Venus gira tan lento que tarda más en dar una vuelta sobre sí mismo que en rodear al Sol.",
                "fuente": {
                    "entidad": "NASA Science — Venus Facts",
                    "dato": "Venus rota en sentido retrógrado en 243 días terrestres y completa una órbita al Sol en 225 días.",
                    "url": "https://science.nasa.gov/venus/facts/",
                },
                "params": {
                    "estrella_textura": "sol.jpg",
                    "planeta_textura": "venus_atmosfera.jpg",
                    "planeta_secundaria": "venus_superficie.jpg",
                },
            },
            {
                "id": "escena_3",
                "plantilla": "pulso_cosmico_3d",
                "frase": "Segunda: una cucharadita de estrella de neutrones pesaría miles de millones de toneladas.",
                "fuente": {
                    "entidad": "NASA Imagine the Universe — Neutron Stars",
                    "dato": "La materia de una estrella de neutrones es tan densa que una sola cucharadita pesaría alrededor de mil millones de toneladas en la Tierra.",
                    "url": "https://imagine.gsfc.nasa.gov/science/objects/neutron_stars1.html",
                },
                "params": {
                    "mostrar_haces": True,
                },
            },
            {
                "id": "escena_4",
                "plantilla": "superficie_y_astro_3d",
                "frase": "Tercera: las huellas de los astronautas en la Luna pueden durar millones de años, porque allí no hay viento ni lluvia.",
                "fuente": {
                    "entidad": "NASA Science — Earth's Moon",
                    "dato": "Al carecer de atmósfera significativa, viento o lluvia, las huellas en el regolito lunar permanecen preservadas por millones de años.",
                    "url": "https://science.nasa.gov/moon/facts/",
                },
                "params": {
                    "suelo_textura": "luna.jpg",
                    "con_huella": True,
                    "astro_textura": "tierra_dia.jpg",
                    "astro_nubes": "tierra_nubes.jpg",
                    "astro_es_sol": False,
                },
            },
            {
                "id": "escena_5",
                "plantilla": "cielo_silueta_3d",
                "frase": "¿Cuál te sorprendió más? Sígueme para más curiosidades.",
                "fuente": {
                    "entidad": "Cierre editorial",
                    "dato": "Llamado a la interacción con la audiencia.",
                    "url": "",
                },
                "params": {
                    "cielo_textura": "via_lactea.jpg",
                },
            },
        ],
        "publicacion": {
            "descripcion": (
                "Tres datos reales del universo que desafían la intuición: un día más largo que un año en Venus, "
                "la densidad extrema de las estrellas de neutrones y las huellas intactas en la Luna.\n\n"
                "¿Cuál te sorprendió más? Déjalo en los comentarios."
            ),
            "hashtags": [
                "#Espacio",
                "#CuriosidadesDelEspacio",
                "#Astronomia",
                "#Universo",
                "#Ciencia",
                "#Venus",
                "#Luna",
            ],
        },
    }

    moon_earth_pack = {
        "titulo_tema": "3 curiosidades de la Luna y la Tierra",
        "estilo_recomendado": "storytelling",
        "velocidad_recomendada": "+4%",
        "gancho": {
            "activo": True,
            "subtitulo": "TIERRA Y LUNA",
            "frase_grande": "La Luna se aleja cada año",
            "palabra_acento": "se aleja",
            "color_acento": "#60a5fa",
            "duracion_seg": 2.4,
        },
        "escenas": [
            {
                "id": "escena_1",
                "plantilla": "planeta_3d",
                "frase": "La Luna se aleja de la Tierra casi cuatro centímetros cada año.",
                "fuente": {
                    "entidad": "NASA Science — Moon Facts",
                    "dato": "Mediciones láser de los retrorreflectores Apollo confirman que la Luna se aleja ~3.8 cm cada año.",
                    "url": "https://science.nasa.gov/moon/facts/",
                },
                "params": {
                    "textura": "luna.jpg",
                    "textura_secundaria": None,
                    "mezcla_secundaria": 0.0,
                    "halo_color": "#cbd5e1",
                    "halo_noche": "#475569",
                    "halo_intensidad": 1.25,
                    "nubes_extra": False,
                    "velocidad_rotacion": 0.22,
                    "impulso_inicial": True,
                },
            },
            {
                "id": "escena_2",
                "plantilla": "orbita_3d",
                "frase": "Primera: siempre vemos la misma cara de la Luna porque tarda exactamente lo mismo en girar sobre sí misma que en orbitar la Tierra.",
                "fuente": {
                    "entidad": "NASA Science — Tidal Locking",
                    "dato": "La rotación síncrona (acoplamiento de marea) hace que la Luna complete un giro y una órbita en ~27.3 días.",
                    "url": "https://science.nasa.gov/moon/facts/",
                },
                "params": {
                    "estrella_textura": "sol.jpg",
                    "planeta_textura": "tierra_dia.jpg",
                    "planeta_secundaria": "tierra_nubes.jpg",
                    "planeta_halo_color": "#60a5fa",
                    "planeta_halo_noche": "#1d4ed8",
                    "planeta_rotacion": 0.32,
                    "orbita_color": "#60a5fa",
                },
            },
            {
                "id": "escena_3",
                "plantilla": "pulso_cosmico_3d",
                "frase": "Segunda: su gravedad tira de nuestros océanos y genera las mareas que moldean las costas todos los días.",
                "fuente": {
                    "entidad": "NASA Science — Tides",
                    "dato": "La atracción gravitacional lunar produce las mareas oceánicas y frena gradualmente la rotación terrestre.",
                    "url": "https://science.nasa.gov/moon/tides/",
                },
                "params": {
                    "mostrar_haces": False,
                    "color_nucleo_oscuro": "#1d4ed8",
                    "color_nucleo_brillante": "#93c5fd",
                    "color_corona_interna": "#eff6ff",
                    "color_corona_externa": "#3b82f6",
                    "color_ondas_a": "#60a5fa",
                    "color_ondas_b": "#bfdbfe",
                },
            },
            {
                "id": "escena_4",
                "plantilla": "superficie_y_astro_3d",
                "frase": "Tercera: sin aire ni viento en su superficie, las huellas que dejaron los astronautas pueden durar millones de años.",
                "fuente": {
                    "entidad": "NASA Science — Earth's Moon",
                    "dato": "La ausencia de erosión atmosférica preserva las marcas en el regolito lunar durante millones de años.",
                    "url": "https://science.nasa.gov/moon/facts/",
                },
                "params": {
                    "suelo_textura": "luna.jpg",
                    "con_huella": True,
                    "astro_textura": "tierra_dia.jpg",
                    "astro_nubes": "tierra_nubes.jpg",
                },
            },
            {
                "id": "escena_5",
                "plantilla": "cielo_silueta_3d",
                "frase": "¿Conocías estos tres datos de nuestra Luna? Sígueme para más curiosidades.",
                "fuente": {
                    "entidad": "Cierre editorial",
                    "dato": "Llamado a la interacción con la audiencia.",
                    "url": "",
                },
                "params": {
                    "cielo_textura": "via_lactea.jpg",
                },
            },
        ],
        "publicacion": {
            "descripcion": (
                "Nuestra Luna guarda secretos fascinantes: se aleja casi 4 cm cada año, siempre muestra la misma cara "
                "y conserva las huellas humanas intactas.\n\n"
                "¿Cuál de estos datos te sorprendió más? Cuéntamelo en los comentarios."
            ),
            "hashtags": [
                "#Luna",
                "#Tierra",
                "#Espacio",
                "#Astronomia",
                "#CuriosidadesDelEspacio",
                "#Ciencia",
                "#NASA",
            ],
        },
    }

    return [
        (("marte", "planeta rojo", "olimpo", "olympus"), mars_pack),
        (("luna", "tierra", "marea"), moon_earth_pack),
        (("venus", "espacio", "neutrones"), venus_space_pack),
    ]


def _build_generic_blueprint(tema: str) -> dict:
    """Esqueleto configurable reutilizando las 5 plantillas cuando el tema no tiene paquete pre-cargado."""
    tema_limpio = tema.strip()
    return {
        "titulo_tema": tema_limpio,
        "estilo_recomendado": "storytelling",
        "velocidad_recomendada": "+4%",
        "gancho": {
            "activo": True,
            "subtitulo": "CIENCIA Y COSMOS",
            "frase_grande": tema_limpio[:42],
            "palabra_acento": tema_limpio.split()[-1] if tema_limpio.split() else "",
            "color_acento": "#fbbf24",
            "duracion_seg": 2.4,
        },
        "escenas": [
            {
                "id": "escena_1",
                "plantilla": "planeta_3d",
                "frase": f"Hoy te cuento tres datos sorprendentes sobre {tema_limpio}.",
                "fuente": {"entidad": "[COMPLETAR FUENTE VERIFICADA]", "dato": "Gancho principal", "url": ""},
                "params": {"textura": "venus_atmosfera.jpg", "impulso_inicial": True},
            },
            {
                "id": "escena_2",
                "plantilla": "orbita_3d",
                "frase": "Primera curiosidad: edita este dato real antes de aprobar el render.",
                "fuente": {"entidad": "[COMPLETAR FUENTE VERIFICADA]", "dato": "Dato 1", "url": ""},
                "params": {"estrella_textura": "sol.jpg", "planeta_textura": "marte.jpg"},
            },
            {
                "id": "escena_3",
                "plantilla": "pulso_cosmico_3d",
                "frase": "Segunda curiosidad: reemplaza este texto con tu segundo dato verificado.",
                "fuente": {"entidad": "[COMPLETAR FUENTE VERIFICADA]", "dato": "Dato 2", "url": ""},
                "params": {"mostrar_haces": True},
            },
            {
                "id": "escena_4",
                "plantilla": "superficie_y_astro_3d",
                "frase": "Tercera curiosidad: reemplaza este texto con tu tercer dato verificado.",
                "fuente": {"entidad": "[COMPLETAR FUENTE VERIFICADA]", "dato": "Dato 3", "url": ""},
                "params": {"suelo_textura": "luna.jpg", "astro_textura": "tierra_dia.jpg", "astro_nubes": "tierra_nubes.jpg"},
            },
            {
                "id": "escena_5",
                "plantilla": "cielo_silueta_3d",
                "frase": "¿Cuál dato te sorprendió más? Sígueme para más curiosidades.",
                "fuente": {"entidad": "Cierre editorial", "dato": "Llamado a la acción", "url": ""},
                "params": {"cielo_textura": "via_lactea.jpg"},
            },
        ],
        "publicacion": {
            "descripcion": f"Tres curiosidades sobre {tema_limpio}.\n\n¿Cuál te sorprendió más? Cuéntamelo en los comentarios.",
            "hashtags": ["#Espacio", "#Ciencia", "#Curiosidades", "#Astronomia"],
        },
    }


def _select_blueprint_for_topic(tema: str, datos_json: Path | None = None) -> tuple[dict, str]:
    if datos_json is not None:
        if not datos_json.is_file():
            raise FileNotFoundError(f"No se encontró el archivo --datos-json: {datos_json}")
        return json.loads(datos_json.read_text(encoding="utf-8")), "datos_json"

    low = tema.strip().lower()
    for keywords, pack in _builtin_topic_blueprints():
        if any(k in low for k in keywords):
            return json.loads(json.dumps(pack)), "paquete_verificado"
    return _build_generic_blueprint(tema), "esqueleto_generico"


def collect_plan_textures(plan: dict, catalog: dict) -> list[str]:
    """Devuelve la lista ordenada y deduplicada de texturas usadas por todas las escenas del plan."""
    plantillas = catalog.get("plantillas", {})
    found: list[str] = []
    seen: set[str] = set()
    for esc in plan.get("escenas", []):
        p_name = esc.get("plantilla", "")
        meta = plantillas.get(p_name, {})
        defaults = dict(meta.get("defaults", {}))
        merged = {**defaults, **(esc.get("params") or {})}
        for key in list(meta.get("texturas_requeridas", [])) + list(meta.get("texturas_opcionales", [])):
            val = merged.get(key)
            if isinstance(val, str) and val.strip() and val.strip() not in seen:
                seen.add(val.strip())
                found.append(val.strip())
    return found


def build_plan_markdown(plan: dict) -> str:
    lines: list[str] = [
        f"# Plan de Reel 3D — {plan['tema']}",
        "",
        f"- **Proyecto:** `proyectos/{plan['nombre_proyecto']}/`",
        f"- **Estilo / Voz:** `{plan['estilo']}` · `{plan['voz']}` (`{plan['velocidad']}`)",
        f"- **Estado de aprobación:** `{'APROBADO' if plan.get('aprobado') else 'PENDIENTE DE APROBACIÓN'}`",
        f"- **Gancho (1.er segundo):** `{plan['gancho'].get('frase_grande', '')}` (acento: `{plan['gancho'].get('palabra_acento', '')}`)",
        "",
        "## Guion y plan de escenas reutilizables",
        "",
        "| # | Plantilla 3D | Frase narrada | Fuente verificada del dato |",
        "|---|---|---|---|",
    ]
    for idx, esc in enumerate(plan.get("escenas", []), start=1):
        fuente = esc.get("fuente") or {}
        ent = fuente.get("entidad", "")
        url = fuente.get("url", "")
        dato = fuente.get("dato", "")
        src_str = f"**{ent}** — {dato}" + (f" ({url})" if url else "")
        lines.append(f"| {idx} | `{esc['plantilla']}` | {esc['frase']} | {src_str} |")

    pub = plan.get("publicacion") or {}
    lines.extend(
        [
            "",
            "## Descripción y hashtags sugeridos",
            "",
            pub.get("descripcion", ""),
            "",
            " ".join(pub.get("hashtags", [])),
            "",
            "## Siguiente paso (tras aprobar)",
            "",
            "```powershell",
            f"uv run scripts/fabrica_reels.py renderizar --proyecto proyectos/{plan['nombre_proyecto']} --aprobar",
            "```",
            "",
        ]
    )
    return "\n".join(lines)


def prepare_reel_plan(
    tema: str,
    nombre: str | None = None,
    estilo_nombre: str = "storytelling",
    voz: str | None = None,
    velocidad: str | None = None,
    datos_json: Path | None = None,
    proyectos_root: Path | None = None,
) -> dict:
    """Paso 1 de la fábrica: prepara guion_entrada.txt, plan_escenas.json y plan_escenas.md SIN renderizar."""
    catalog = load_template_catalog()
    blueprint, origen_datos = _select_blueprint_for_topic(tema, datos_json=datos_json)

    estilo_elegido = estilo_nombre or blueprint.get("estilo_recomendado", "storytelling")
    estilo = load_style(estilo_elegido)

    slug = slugify_name(nombre or tema)
    base_dir = (proyectos_root / slug) if proyectos_root is not None else (ROOT_DIR / "proyectos" / slug)
    base_dir.mkdir(parents=True, exist_ok=True)

    # Validar plantillas y completar parámetros por defecto del catálogo
    plantillas_cat = catalog["plantillas"]
    escenas_resueltas: list[dict] = []
    for idx, esc in enumerate(blueprint.get("escenas", []), start=1):
        p_name = esc.get("plantilla", "")
        if p_name not in plantillas_cat:
            raise ValueError(
                f"Plantilla '{p_name}' no existe en plantillas_3d/catalogo.json "
                f"(disponibles: {', '.join(sorted(plantillas_cat))})"
            )
        merged_params = {**plantillas_cat[p_name].get("defaults", {}), **(esc.get("params") or {})}
        escenas_resueltas.append(
            {
                "id": esc.get("id", f"escena_{idx}"),
                "plantilla": p_name,
                "frase": str(esc.get("frase", "")).strip(),
                "fuente": esc.get("fuente") or {"entidad": "", "dato": "", "url": ""},
                "params": merged_params,
            }
        )

    plan = {
        "version": "1.0",
        "aprobado": False,
        "origen_datos": origen_datos,
        "tema": tema.strip(),
        "nombre_proyecto": slug,
        "estilo": estilo["nombre"],
        "voz": voz or estilo["audio"]["voz_default"],
        "velocidad": velocidad or blueprint.get("velocidad_recomendada") or estilo["audio"]["velocidad_default"],
        "crossfade_seg": 0.40,
        "gancho": blueprint.get("gancho") or {
            "activo": True,
            "subtitulo": estilo["nombre"].upper(),
            "frase_grande": tema.strip()[:42],
            "palabra_acento": "",
            "color_acento": estilo["colores"]["acento"],
            "duracion_seg": 2.4,
        },
        "escenas": escenas_resueltas,
        "publicacion": blueprint.get("publicacion") or {
            "descripcion": tema.strip(),
            "hashtags": ["#Espacio", "#Ciencia", "#Curiosidades"],
        },
    }
    plan["texturas_usadas"] = collect_plan_textures(plan, catalog)

    guion_txt = "\n\n".join(e["frase"] for e in escenas_resueltas if e["frase"]).strip() + "\n"
    guion_txt_path = base_dir / "guion_entrada.txt"
    plan_json_path = base_dir / "plan_escenas.json"
    plan_md_path = base_dir / "plan_escenas.md"

    guion_txt_path.write_text(guion_txt, encoding="utf-8")
    plan_json_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    plan_md_path.write_text(build_plan_markdown(plan), encoding="utf-8")

    return {
        "proyecto": str(base_dir),
        "nombre_proyecto": slug,
        "origen_datos": origen_datos,
        "aprobado": False,
        "guion_entrada_txt": str(guion_txt_path),
        "plan_escenas_json": str(plan_json_path),
        "plan_escenas_md": str(plan_md_path),
        "escenas": len(escenas_resueltas),
        "plantillas_usadas": [e["plantilla"] for e in escenas_resueltas],
        "texturas_usadas": plan["texturas_usadas"],
    }


def build_publishing_txt(
    plan: dict,
    bgm_path: Path | None,
    musica_origen: str,
    estilo: dict,
    textures_used: list[str],
) -> str:
    """Genera el texto completo de publicación: descripción, hashtags, fuentes de datos y créditos."""
    pub = plan.get("publicacion") or {}
    descripcion = str(pub.get("descripcion") or plan.get("tema") or "").strip()
    hashtags = [str(h).strip() for h in pub.get("hashtags", []) if str(h).strip()]

    sections: list[str] = []
    if descripcion:
        sections.append(descripcion)
    if hashtags:
        sections.append(" ".join(hashtags))

    # Fuentes verificadas de los datos (deduplicadas por URL cuando existe)
    fuentes_lines: list[str] = []
    seen_fuentes: set[str] = set()
    for esc in plan.get("escenas", []):
        f = esc.get("fuente") or {}
        ent = str(f.get("entidad", "")).strip()
        url = str(f.get("url", "")).strip()
        if not ent or ent.lower().startswith("cierre"):
            continue
        key = url.lower() if url else ent.lower()
        if key in seen_fuentes:
            continue
        seen_fuentes.add(key)
        fuentes_lines.append(f"- {ent}: {url}" if url else f"- {ent}")

    if fuentes_lines:
        sections.append("Fuentes:\n" + "\n".join(fuentes_lines))

    # Créditos (música + texturas 3D realmente usadas)
    creditos_lines: list[str] = []
    if bgm_path is not None:
        creditos_lines.append(format_music_credit_text(bgm_path, musica_origen, estilo=estilo).strip())

    if textures_used:
        nombres = [TEXTURE_LABELS.get(t, Path(t).stem) for t in textures_used]
        nombres_unicos = list(dict.fromkeys(nombres))
        creditos_lines.append(
            f"Texturas 3D ({', '.join(nombres_unicos)}): Solar System Scope "
            f"(https://www.solarsystemscope.com/textures/), basadas en datos de la NASA.\n"
            f"Licencia Creative Commons: By Attribution 4.0 License\n"
            f"https://creativecommons.org/licenses/by/4.0/"
        )

    if creditos_lines:
        sections.append("Créditos:\n" + "\n\n".join(creditos_lines))

    return "\n\n".join(sections).strip() + "\n"


def assemble_3d_composition(
    plan: dict,
    guion_data: dict,
    estilo: dict,
    comp_dir: Path,
    texturas_dir: Path = TEXTURAS_DIR,
    three_build_dir: Path = THREE_BUILD_DIR,
) -> dict:
    """Ensambla una composición HyperFrames + Three.js autocontenida usando las plantillas de plantillas_3d/."""
    catalog = load_template_catalog()
    comp_dir.mkdir(parents=True, exist_ok=True)
    motor_dst = comp_dir / "motor"
    lib_dst = comp_dir / "lib"
    assets_dst = comp_dir / "assets"
    lib_dst.mkdir(parents=True, exist_ok=True)
    assets_dst.mkdir(parents=True, exist_ok=True)

    # Copiar motor y plantillas 3D reutilizables
    if motor_dst.exists():
        shutil.rmtree(motor_dst)
    shutil.copytree(PLANTILLAS_DIR / "motor", motor_dst)

    # Copiar Three.js local (offline, sin CDN)
    for fname in ("three.module.js", "three.core.js"):
        src_js = three_build_dir / fname
        if not src_js.is_file():
            raise FileNotFoundError(
                f"No se encontró {src_js}. Ejecuta 'npm install' para instalar Three.js."
            )
        shutil.copy2(src_js, lib_dst / fname)

    # Copiar únicamente las texturas requeridas por este reel
    textures_used = collect_plan_textures(plan, catalog)
    for tex_name in textures_used:
        src_tex = texturas_dir / tex_name
        if not src_tex.is_file():
            raise FileNotFoundError(
                f"Falta la textura 3D '{tex_name}' en {texturas_dir}. Descárgala y regístrala en assets/LICENCIAS.md."
            )
        shutil.copy2(src_tex, assets_dst / tex_name)

    duration = round(max(1.0, float(guion_data.get("duracion", 20.0))), 3)
    guion_escenas = guion_data.get("escenas") or []
    plan_escenas = plan.get("escenas") or []
    if len(guion_escenas) == len(plan_escenas):
        timings = [(float(g["start"]), float(g["end"])) for g in guion_escenas]
    else:
        n = max(1, len(plan_escenas))
        timings = [(round(duration * i / n, 3), round(duration * (i + 1) / n, 3)) for i in range(n)]

    plantillas_cat = catalog["plantillas"]
    escenas_cfg: list[dict] = []
    for idx, (esc, (t0, t1)) in enumerate(zip(plan_escenas, timings), start=1):
        p_name = esc["plantilla"]
        merged_params = {**plantillas_cat[p_name].get("defaults", {}), **(esc.get("params") or {})}
        escenas_cfg.append(
            {
                "id": esc.get("id", f"escena_{idx}"),
                "plantilla": p_name,
                "start": round(t0, 3),
                "end": round(t1, 3),
                "frase": esc.get("frase", ""),
                "params": merged_params,
            }
        )

    comp_id = f"reel-3d-{slugify_name(plan['nombre_proyecto'])}"
    config_payload = {
        "comp_id": comp_id,
        "proyecto": plan["nombre_proyecto"],
        "tema": plan["tema"],
        "estilo": estilo["nombre"],
        "tema_visual": plan.get("tema_visual") or estilo["nombre"],
        "duracion": duration,
        "crossfade_seg": float(plan.get("crossfade_seg", 0.40)),
        "colores": estilo.get("colores", {}),
        "gancho": plan.get("gancho", {}),
        "texturas_usadas": textures_used,
        "escenas": escenas_cfg,
        "subtitulos": guion_data.get("subtitulos", []),
    }
    (comp_dir / "config_reel_3d.json").write_text(
        json.dumps(config_payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # Renderizar index.html desde la plantilla base
    tpl_html = (PLANTILLAS_DIR / "motor" / "index.html").read_text(encoding="utf-8")
    rendered_html = (
        tpl_html.replace("__TITLE__", html.escape(f"{plan['tema']} — Reel 3D"))
        .replace("__COMP_ID__", html.escape(comp_id))
        .replace("__DURATION__", f"{duration:.3f}")
    )
    (comp_dir / "index.html").write_text(rendered_html, encoding="utf-8")

    return {
        "composition_dir": str(comp_dir),
        "comp_id": comp_id,
        "duracion": duration,
        "escenas": len(escenas_cfg),
        "texturas_usadas": textures_used,
        "transiciones": [
            {
                "id": f"trans_{idx}",
                "at": esc["start"],
                "duracion": float(plan.get("crossfade_seg", 0.40)),
                "tipo": "crossfade",
                "origen": "cambio_escena",
            }
            for idx, esc in enumerate(escenas_cfg[1:], start=1)
        ],
    }


def _npx_executable() -> str:
    return "npx.cmd" if os.name == "nt" else "npx"


def render_cover_png(
    comp_dir: Path,
    output_png: Path,
    at_seconds: float = 0.72,
) -> Path:
    """Captura una portada PNG 1080x1920 desde la composición 3D (con la frase grande del gancho y sin subtítulos)."""
    env = build_env_with_ffmpeg()
    env["HYPERFRAMES_NO_TELEMETRY"] = "1"
    snap_dir = comp_dir / "_cover_snapshot"
    if snap_dir.exists():
        shutil.rmtree(snap_dir, ignore_errors=True)

    cfg_path = comp_dir / "config_reel_3d.json"
    orig_cfg_text = cfg_path.read_text(encoding="utf-8") if cfg_path.is_file() else None
    try:
        if orig_cfg_text is not None:
            cfg_data = json.loads(orig_cfg_text)
            cfg_data["modo_portada"] = True
            cfg_path.write_text(json.dumps(cfg_data, ensure_ascii=False, indent=2), encoding="utf-8")

        cmd = [
            _npx_executable(),
            "hyperframes",
            "snapshot",
            str(comp_dir.resolve()),
            "--at",
            f"{at_seconds:.2f}",
            "--no-end",
            "-o",
            str(snap_dir.resolve()),
        ]
        proc = subprocess.run(cmd, cwd=str(ROOT_DIR), env=env, text=True, capture_output=True)
        if proc.returncode != 0:
            raise RuntimeError(
                f"HyperFrames snapshot para portada falló (exit={proc.returncode}):\n"
                f"STDOUT:\n{proc.stdout[-1200:]}\nSTDERR:\n{proc.stderr[-1200:]}"
            )

        pngs = sorted(snap_dir.glob("frame-*.png"))
        if not pngs:
            raise FileNotFoundError(f"No se generó PNG de portada en {snap_dir}")
        output_png.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(pngs[0], output_png)
        return output_png
    finally:
        if orig_cfg_text is not None:
            cfg_path.write_text(orig_cfg_text, encoding="utf-8")
        shutil.rmtree(snap_dir, ignore_errors=True)


def render_3d_video_raw(
    comp_dir: Path,
    output_mp4: Path,
    fps: int = 30,
    quality: str = "looks",
) -> dict:
    """Renderiza la composición Three.js + HyperFrames a MP4 1080x1920."""
    env = build_env_with_ffmpeg()
    env["HYPERFRAMES_NO_TELEMETRY"] = "1"
    output_mp4.parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        _npx_executable(),
        "hyperframes",
        "render",
        str(comp_dir.resolve()),
        "-o",
        str(output_mp4.resolve()),
        "--fps",
        str(fps),
        "--quality",
        quality,
    ]
    proc = subprocess.run(cmd, cwd=str(ROOT_DIR), env=env, text=True, capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError(
            f"HyperFrames render 3D falló (exit={proc.returncode}):\n"
            f"STDOUT:\n{proc.stdout[-1500:]}\nSTDERR:\n{proc.stderr[-1500:]}"
        )
    info = probe_info(output_mp4)
    return {
        "video_render": str(output_mp4),
        "duration": round(float(info["duration"]), 3),
        "size_bytes": info["size_bytes"],
        "video": info["video"],
    }


def render_approved_project(
    proyecto_dir: Path,
    aprobar: bool = False,
    calidad: str = "looks",
    sin_musica: bool = False,
    sin_efectos: bool = False,
    solo_preparar_composicion: bool = False,
    reusar_voz: bool = False,
    carpeta_salida: Path | None = None,
) -> dict:
    """Paso 2 de la fábrica: ejecuta voz + transcripción + ensamble 3D + render + portada PNG + .txt de publicación."""
    plan_path = proyecto_dir / "plan_escenas.json"
    if not plan_path.is_file():
        raise FileNotFoundError(
            f"No existe {plan_path}. Ejecuta primero: uv run scripts/fabrica_reels.py preparar --tema \"...\""
        )
    plan = json.loads(plan_path.read_text(encoding="utf-8"))

    if aprobar and not plan.get("aprobado"):
        plan["aprobado"] = True
        plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
        (proyecto_dir / "plan_escenas.md").write_text(build_plan_markdown(plan), encoding="utf-8")

    if not plan.get("aprobado"):
        raise PermissionError(
            f"El plan '{plan_path}' aún no está aprobado (aprobado=false). "
            "Revísalo y vuelve a correr con --aprobar cuando estés conforme."
        )

    estilo = load_style(plan.get("estilo", "storytelling"))
    slug = plan["nombre_proyecto"]
    proyecto = ProyectoPaths.for_name(slug)
    estado = proyecto.load_estado()
    guion_txt_path = proyecto_dir / "guion_entrada.txt"
    # Reescribir guion_entrada.txt desde plan_escenas.json por si el usuario editó frases allí
    frases_plan = "\n\n".join(e["frase"].strip() for e in plan["escenas"] if e.get("frase", "").strip()) + "\n"
    guion_txt_path.write_text(frases_plan, encoding="utf-8")

    # 1) Voz + Transcripción (o reutilizar si ya existen y reusar_voz=True)
    if not (reusar_voz and (proyecto.dir_voz / "voz.mp3").is_file() and (proyecto.dir_transcripcion / "transcripcion.json").is_file()):
        print(f"[1/5 voz] Sintetizando narración ({plan['voz']}, {plan['velocidad']})...")
        res_voz = paso_voz(
            modo="voz",
            entrada=str(guion_txt_path),
            estilo=estilo,
            proyecto=proyecto,
            voz=plan.get("voz"),
            velocidad=plan.get("velocidad"),
        )
        estado.setdefault("pasos_completados", {})["voz"] = res_voz
        proyecto.save_estado(estado)

        print("[2/5 transcribir] Transcribiendo y alineando palabras exactas del guion...")
        res_tr = paso_transcribir(
            modo="voz",
            entrada=str(guion_txt_path),
            proyecto=proyecto,
            estado=estado,
            modelo_whisper="small",
        )
        estado.setdefault("pasos_completados", {})["transcribir"] = res_tr
        proyecto.save_estado(estado)
    else:
        print("[1-2/5 voz/transcribir] Reutilizando audio y transcripción existentes.")

    # 2) Sincronización exacta 1-a-1 por bloque/frase usando nuestro motor ritmo_visual
    tr_path = proyecto.dir_transcripcion / "transcripcion.json"
    tr = json.loads(tr_path.read_text(encoding="utf-8"))
    duration = round(float(tr.get("duration", 20.0)), 3)
    dummy_paths = [Path(f"{idx:02d}_{e['plantilla']}.png") for idx, e in enumerate(plan["escenas"], start=1)]
    synced_scenes = build_voice_scenes(
        images=dummy_paths,
        segments=tr.get("segments", []),
        duration=duration,
        modo_encuadre_default="llenar",
        sin_pie_escenas=True,
        sin_etiqueta_escenas=True,
        words=tr.get("words", []),
        script_text=frases_plan.strip(),
        crossfade_seg=float(plan.get("crossfade_seg", 0.40)),
    )
    # Generar guion.json estándar (para subtítulos y transiciones SFX)
    build_guion_json(
        nombre_proyecto=slug,
        modo="voz",
        estilo=estilo,
        transcripcion_json=tr_path,
        cortes_json=None,
        video_fondo=None,
        audio_voz=proyecto.dir_voz / "voz.mp3",
        guion_out=proyecto.guion_json,
        forzar=True,
        sin_pie_escenas=True,
        sin_etiqueta_escenas=True,
        sin_titulos=True,
        crossfade_escenas=float(plan.get("crossfade_seg", 0.40)),
    )
    guion_data = json.loads(proyecto.guion_json.read_text(encoding="utf-8"))
    guion_data["escenas"] = synced_scenes
    guion_data["transiciones"] = [
        {
            "id": f"trans_{idx}",
            "at": round(float(sc["start"]), 3),
            "duracion": float(plan.get("crossfade_seg", 0.40)),
            "tipo": "crossfade",
            "origen": "cambio_escena",
        }
        for idx, sc in enumerate(synced_scenes[1:], start=1)
    ]
    proyecto.guion_json.write_text(json.dumps(guion_data, ensure_ascii=False, indent=2), encoding="utf-8")

    # 3) Ensamblar composición 3D reutilizando plantillas_3d/
    comp_dir = proyecto.base / "05_composicion_3d"
    print(f"[3/5 componer-3d] Ensamblando {len(plan['escenas'])} escenas 3D desde plantillas_3d/...")
    comp_meta = assemble_3d_composition(plan=plan, guion_data=guion_data, estilo=estilo, comp_dir=comp_dir)

    if solo_preparar_composicion:
        return {"proyecto": str(proyecto.base), "composicion_3d": comp_meta}

    # 4) Render 3D + Portada PNG
    raw_mp4 = comp_dir / "render_raw.mp4"
    print("[4/5 render-3d] Renderizando video 1080x1920 @ 30fps y portada PNG con HyperFrames...")
    render_info = render_3d_video_raw(comp_dir=comp_dir, output_mp4=raw_mp4, fps=30, quality=calidad)

    # 5) Audio (-14 LUFS, ducking vocal, SFX discretos) + exportación sin sobrescribir
    print("[5/5 audio + portada + publicación] Mezclando audio y generando portada PNG + .txt completo...")
    audio_rep = run_audio_export_step(
        nombre_proyecto=slug,
        render_video=raw_mp4,
        voice_source=proyecto.dir_voz / "voz.mp3",
        estilo=estilo,
        output_audio_dir=proyecto.dir_audio,
        sin_musica=sin_musica,
        sin_efectos=sin_efectos,
        guion_path=proyecto.guion_json,
        export_dir=carpeta_salida,
    )
    export_mp4 = Path(audio_rep["exportado"])
    portada_png = export_mp4.with_name(f"{export_mp4.stem}_portada.png")
    render_cover_png(comp_dir=comp_dir, output_png=portada_png, at_seconds=0.72)

    # Sobrescribir el .txt de acompañamiento con el paquete completo (descripción + hashtags + fuentes + créditos)
    bgm_used_raw = audio_rep.get("mezcla", {}).get("musica_usada")
    bgm_used = Path(bgm_used_raw) if bgm_used_raw else None
    bgm_origin = audio_rep.get("mezcla", {}).get("musica_origen", "estilo")
    pub_txt_path = export_mp4.with_suffix(".txt")
    pub_txt_content = build_publishing_txt(
        plan=plan,
        bgm_path=bgm_used,
        musica_origen=bgm_origin,
        estilo=estilo,
        textures_used=comp_meta["texturas_usadas"],
    )
    pub_txt_path.write_text(pub_txt_content, encoding="utf-8")

    return {
        "exportado": str(export_mp4),
        "portada_png": str(portada_png),
        "publicacion_txt": str(pub_txt_path),
        "duracion": audio_rep["duracion"],
        "lufs": audio_rep["lufs_final_medido"],
        "true_peak_dbtp": audio_rep["true_peak_final_dbtp"],
        "efectos_aplicados": audio_rep["mezcla"]["efectos_aplicados"],
        "plantillas_usadas": [e["plantilla"] for e in plan["escenas"]],
        "texturas_usadas": comp_meta["texturas_usadas"],
        "render": render_info,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Fábrica de Reels 3D (plantillas Three.js + HyperFrames + portada PNG + publicación .txt)."
    )
    sub = parser.add_subparsers(dest="comando", required=True)

    p_list = sub.add_parser("plantillas", help="Lista todas las plantillas 3D reutilizables y sus parámetros.")
    p_list.add_argument("--json", action="store_true", dest="as_json", help="Imprime el catálogo en JSON.")

    p_prep = sub.add_parser(
        "preparar",
        help="Genera guion, plan de escenas 3D y fuentes verificadas para un tema y espera tu aprobación.",
    )
    p_prep.add_argument("--tema", required=True, help="Tema del reel (ej. '3 curiosidades de Marte').")
    p_prep.add_argument("--nombre", default=None, help="Nombre opcional del proyecto en proyectos/<nombre>/.")
    p_prep.add_argument("--estilo", default="storytelling", help="Estilo visual/audio (storytelling, educativo, noticia).")
    p_prep.add_argument("--voz", default=None, help="Voz Edge TTS opcional.")
    p_prep.add_argument("--velocidad", default=None, help="Velocidad Edge TTS opcional (ej. +4%%).")
    p_prep.add_argument("--datos-json", type=Path, default=None, help="Archivo JSON opcional con tus propios datos/fuentes.")

    p_rend = sub.add_parser(
        "renderizar",
        help="Renderiza un proyecto aprobado: video 3D, portada PNG y .txt con descripción, hashtags y créditos.",
    )
    p_rend.add_argument("--proyecto", type=Path, required=True, help="Carpeta del proyecto (ej. proyectos/3_curiosidades_de_marte).")
    p_rend.add_argument("--aprobar", action="store_true", help="Confirma aprobación del plan antes de renderizar.")
    p_rend.add_argument("--calidad", default="looks", choices=("draft", "looks", "delivery", "standard", "high"))
    p_rend.add_argument("--sin-musica", action="store_true", help="Desactiva música de fondo.")
    p_rend.add_argument("--sin-efectos", action="store_true", help="Desactiva efectos de transición.")
    p_rend.add_argument("--reusar-voz", action="store_true", help="Reutiliza voz y transcripción si ya existen.")
    p_rend.add_argument("--solo-composicion", action="store_true", help="Solo ensambla 05_composicion_3d sin lanzar render.")
    p_rend.add_argument("--carpeta-salida", type=Path, default=None, help="Carpeta de exportación alternativa.")

    args = parser.parse_args()

    if args.comando == "plantillas":
        cat = load_template_catalog()
        if args.as_json:
            print(json.dumps(cat, ensure_ascii=False, indent=2))
        else:
            for name, meta in cat["plantillas"].items():
                print(f"- {name}: {meta['descripcion']}")
                print(f"  Params: {', '.join(sorted(meta['defaults'].keys()))}")
        return

    if args.comando == "preparar":
        res = prepare_reel_plan(
            tema=args.tema,
            nombre=args.nombre,
            estilo_nombre=args.estilo,
            voz=args.voz,
            velocidad=args.velocidad,
            datos_json=args.datos_json,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return

    if args.comando == "renderizar":
        proj_dir = args.proyecto if args.proyecto.is_absolute() else (ROOT_DIR / args.proyecto)
        res = render_approved_project(
            proyecto_dir=proj_dir,
            aprobar=args.aprobar,
            calidad=args.calidad,
            sin_musica=args.sin_musica,
            sin_efectos=args.sin_efectos,
            solo_preparar_composicion=args.solo_composicion,
            reusar_voz=args.reusar_voz,
            carpeta_salida=args.carpeta_salida,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
