"""Pipeline modular por pasos para Estudio Reals (modos: camara y voz).

Uso esperado:
  uv run scripts/pipeline.py --modo camara --entrada videos-en-bruto/x.mp4 --estilo educativo
  uv run scripts/pipeline.py --modo voz --entrada guion.txt --estilo noticia
  uv run scripts/pipeline.py --modo camara --entrada videos-en-bruto/x.mp4 --estilo educativo --paso transcribir
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from audio_mix import MUSIC_KEYWORDS, run_audio_export_step
from componer import build_composition_html, run_hyperframes_render
from cortes import run_cuts_step
from guion import build_guion_json
from media import extract_audio, probe_info, to_vertical
from proyecto import ProyectoPaths, ROOT_DIR, load_style, slugify_name
from subtitulos_align import load_glossary
from transcribe import MIN_PIPELINE_MODELS, transcribe_file
from tts import synthesize

PASOS_ORDEN = ("voz", "transcribir", "cortar", "guion", "componer", "render", "audio")


def resolve_input_path(raw: str) -> Path:
    p = Path(raw)
    if p.exists():
        return p.resolve()
    rel = ROOT_DIR / raw
    if rel.exists():
        return rel.resolve()
    return p


def paso_voz(
    modo: str,
    entrada: str,
    estilo: dict,
    proyecto: ProyectoPaths,
    voz: str | None,
    velocidad: str | None,
) -> dict:
    """Paso 1: En modo voz genera audio Edge TTS; en modo camara normaliza copia 9:16 y extrae audio WAV."""
    if modo == "voz":
        entrada_path = resolve_input_path(entrada)
        if entrada_path.is_file():
            texto = entrada_path.read_text(encoding="utf-8").strip()
            origen = str(entrada_path)
        else:
            texto = entrada.strip()
            origen = "texto_inline"
        if not texto:
            raise ValueError("El guion de texto está vacío.")

        voz_elegida = voz or estilo["audio"]["voz_default"]
        rate_elegido = velocidad or estilo["audio"]["velocidad_default"]
        audio_mp3 = proyecto.dir_voz / "voz.mp3"
        audio_wav = proyecto.dir_voz / "audio_16k.wav"
        guion_original_txt = proyecto.dir_voz / "guion_original.txt"
        guion_original_txt.write_text(texto, encoding="utf-8")

        tts_info = asyncio.run(
            synthesize(
                text=texto,
                output_audio=audio_mp3,
                voice=voz_elegida,
                rate=rate_elegido,
                pitch="+0Hz",
                save_subtitles=True,
            )
        )
        extract_audio(audio_mp3, audio_wav)
        media_info = probe_info(audio_mp3)
        return {
            "modo": "voz",
            "origen": origen,
            "guion_original_txt": str(guion_original_txt),
            "voice": voz_elegida,
            "rate": rate_elegido,
            "audio_principal": str(audio_mp3),
            "audio_whisper_wav": str(audio_wav),
            "duration": round(media_info["duration"], 3),
            "words_tts": tts_info["words_count"],
        }

    # Modo camara: NUNCA modificar el video original en videos-en-bruto/
    video_origen = resolve_input_path(entrada)
    if not video_origen.is_file():
        raise FileNotFoundError(f"No se encontró el video de entrada: {entrada}")

    res = estilo["resolucion"]
    video_9x16 = proyecto.dir_voz / "video_9x16.mp4"
    audio_wav = proyecto.dir_voz / "audio_16k.wav"

    to_vertical(
        video_origen,
        video_9x16,
        width=int(res["width"]),
        height=int(res["height"]),
        fps=int(res["fps"]),
    )
    extract_audio(video_9x16, audio_wav)
    media_info = probe_info(video_9x16)
    return {
        "modo": "camara",
        "video_original": str(video_origen),
        "video_trabajo_9x16": str(video_9x16),
        "audio_principal": str(video_9x16),
        "audio_whisper_wav": str(audio_wav),
        "duration": round(media_info["duration"], 3),
        "video": media_info["video"],
    }


def paso_transcribir(
    modo: str,
    entrada: str,
    proyecto: ProyectoPaths,
    estado: dict,
    modelo_whisper: str,
    glosario_path: Path | None = None,
    sin_glosario: bool = False,
    initial_prompt: str | None = None,
) -> dict:
    """Paso 2: Transcribe en español con faster-whisper (mínimo small, task='transcribe', tiempos por palabra).

    - En modo voz: alinea el texto exacto del guion original sobre los tiempos de Whisper.
    - En modo camara: carga glosario.json (global/proyecto/CLI) y aplica initial_prompt + reemplazos.
    """
    info_voz = estado.get("pasos_completados", {}).get("voz")
    if info_voz and Path(info_voz["audio_whisper_wav"]).exists():
        audio_wav = Path(info_voz["audio_whisper_wav"])
    else:
        audio_wav = proyecto.dir_voz / "audio_16k.wav"
        if not audio_wav.exists():
            raise FileNotFoundError(
                f"No existe {audio_wav}. Ejecuta primero el paso 'voz'."
            )

    align_script_text: str | None = None
    glossary: dict | None = None

    if modo == "voz":
        guion_orig_file = proyecto.dir_voz / "guion_original.txt"
        if info_voz and info_voz.get("guion_original_txt") and Path(info_voz["guion_original_txt"]).is_file():
            align_script_text = Path(info_voz["guion_original_txt"]).read_text(encoding="utf-8").strip()
        elif guion_orig_file.is_file():
            align_script_text = guion_orig_file.read_text(encoding="utf-8").strip()
        else:
            entrada_path = resolve_input_path(entrada)
            if entrada_path.is_file():
                align_script_text = entrada_path.read_text(encoding="utf-8").strip()
            elif entrada.strip():
                align_script_text = entrada.strip()
        if not sin_glosario:
            extra = resolve_input_path(str(glosario_path)) if glosario_path else None
            glossary = load_glossary(project_dir=proyecto.base, extra_glossary=extra)
    else:
        if not sin_glosario:
            extra = resolve_input_path(str(glosario_path)) if glosario_path else None
            if extra is not None and not extra.is_file():
                raise FileNotFoundError(f"No se encontró el archivo de glosario: {glosario_path}")
            glossary = load_glossary(project_dir=proyecto.base, extra_glossary=extra)

    return transcribe_file(
        input_path=audio_wav,
        output_dir=proyecto.dir_transcripcion,
        model_size=modelo_whisper,
        language="es",
        output_stem="transcripcion",
        enforce_min_small=True,
        initial_prompt=initial_prompt,
        glossary=glossary,
        align_script_text=align_script_text,
    )


def paso_cortar(
    modo: str,
    estilo: dict,
    proyecto: ProyectoPaths,
    estado: dict,
    max_silencio: float,
    margen_corte: float,
) -> dict:
    """Paso 3: En modo camara quita silencios > 0.6s y muletillas con margen seguro y recalcula tiempos."""
    info_tr = estado.get("pasos_completados", {}).get("transcribir")
    tr_json = Path(info_tr["json"]) if info_tr and Path(info_tr["json"]).exists() else proyecto.dir_transcripcion / "transcripcion.json"
    if not tr_json.exists():
        raise FileNotFoundError(f"No existe {tr_json}. Ejecuta primero 'transcribir'.")

    video_9x16 = None
    if modo == "camara":
        info_voz = estado.get("pasos_completados", {}).get("voz")
        video_9x16 = (
            Path(info_voz["video_trabajo_9x16"])
            if info_voz and Path(info_voz.get("video_trabajo_9x16", "")).exists()
            else proyecto.dir_voz / "video_9x16.mp4"
        )

    return run_cuts_step(
        modo=modo,
        transcripcion_json=tr_json,
        output_dir=proyecto.dir_cortes,
        video_9x16=video_9x16,
        max_silence=max_silencio,
        margin=margen_corte,
        fps=int(estilo["resolucion"]["fps"]),
    )


def paso_guion(
    modo: str,
    estilo: dict,
    proyecto: ProyectoPaths,
    estado: dict,
    forzar_guion: bool = False,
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
    """Paso 4: Genera proyectos/<nombre>/guion.json editable (cortes, ritmo_camara, escenas, subtítulos, títulos y transiciones)."""
    tr_cortada = proyecto.dir_cortes / "transcripcion_cortada.json"
    tr_orig = proyecto.dir_transcripcion / "transcripcion.json"
    tr_json = tr_cortada if tr_cortada.exists() else tr_orig
    if not tr_json.exists():
        raise FileNotFoundError("No existe transcripción. Ejecuta primero 'transcribir' (y 'cortar' en modo camara).")

    cortes_json = proyecto.dir_cortes / "cortes.json"
    if modo == "camara":
        video_cortado = proyecto.dir_cortes / "video_cortado.mp4"
        video_9x16 = proyecto.dir_voz / "video_9x16.mp4"
        video_fondo = video_cortado if video_cortado.exists() else video_9x16
        audio_voz = video_fondo
    else:
        video_fondo = None
        audio_voz = proyecto.dir_voz / "voz.mp3"

    return build_guion_json(
        nombre_proyecto=proyecto.nombre,
        modo=modo,
        estilo=estilo,
        transcripcion_json=tr_json,
        cortes_json=cortes_json if cortes_json.exists() else None,
        video_fondo=video_fondo,
        audio_voz=audio_voz,
        guion_out=proyecto.guion_json,
        forzar=forzar_guion,
        zoom_cortes_activo=zoom_cortes_activo,
        zoom_cortes_escala=zoom_cortes_escala,
        imagenes_escenas=imagenes_escenas,
        modo_encuadre_escenas=modo_encuadre_escenas,
        pies_escenas=pies_escenas,
        sin_pie_escenas=sin_pie_escenas,
        sin_etiqueta_escenas=sin_etiqueta_escenas,
        sin_titulos=sin_titulos,
        crossfade_escenas=crossfade_escenas,
    )


def paso_componer(
    estilo: dict,
    proyecto: ProyectoPaths,
) -> dict:
    """Paso 5: Genera la composición HyperFrames 1080x1920 @ 30fps desde guion.json + estilo."""
    if not proyecto.guion_json.exists():
        raise FileNotFoundError(
            f"No existe {proyecto.guion_json}. Ejecuta primero el paso 'guion'."
        )
    return build_composition_html(
        guion_path=proyecto.guion_json,
        estilo=estilo,
        output_dir=proyecto.dir_composicion,
    )


def paso_render(
    estilo: dict,
    proyecto: ProyectoPaths,
    calidad: str = "looks",
    workers: int | None = None,
    omitir_check: bool = False,
) -> dict:
    """Paso 6: Ejecuta hyperframes check y renderiza proyectos/<nombre>/05_composicion/render_raw.mp4."""
    comp_html = proyecto.dir_composicion / "index.html"
    if not comp_html.exists():
        raise FileNotFoundError(
            f"No existe {comp_html}. Ejecuta primero el paso 'componer'."
        )
    fps = int(estilo["resolucion"]["fps"])
    output_mp4 = proyecto.dir_composicion / "render_raw.mp4"
    return run_hyperframes_render(
        composition_html=comp_html,
        output_mp4=output_mp4,
        fps=fps,
        quality=calidad,
        workers=workers,
        skip_check=omitir_check,
    )


def paso_audio(
    modo: str,
    estilo: dict,
    proyecto: ProyectoPaths,
    musica: str | None = None,
    sin_musica: bool = False,
    volumen_musica: float | None = None,
    sin_efectos: bool = False,
    volumen_efectos: float | None = None,
    lufs: float | None = None,
    carpeta_salida: Path | None = None,
) -> dict:
    """Paso 7: Aplica música por estilo con ducking vocal, SFX suaves en transiciones/títulos, normaliza a -14 LUFS y exporta sin sobrescribir."""
    render_mp4 = proyecto.dir_composicion / "render_raw.mp4"
    if not render_mp4.exists():
        raise FileNotFoundError(
            f"No existe {render_mp4}. Ejecuta primero el paso 'render'."
        )

    guion_musica: str | None = None
    voice_source: Path = render_mp4
    if proyecto.guion_json.exists():
        guion = json.loads(proyecto.guion_json.read_text(encoding="utf-8"))
        fuentes = guion.get("fuentes", {})
        guion_musica = fuentes.get("musica_fondo")
        voz_raw = fuentes.get("audio_voz")
        if voz_raw and Path(voz_raw).exists():
            voice_source = Path(voz_raw)
    elif modo == "voz" and (proyecto.dir_voz / "voz.mp3").exists():
        voice_source = proyecto.dir_voz / "voz.mp3"

    musica_resuelta = None
    if musica is not None:
        token = musica.strip()
        if token.lower() in MUSIC_KEYWORDS:
            musica_resuelta = token.lower()
        else:
            musica_resuelta = str(resolve_input_path(token))

    return run_audio_export_step(
        nombre_proyecto=proyecto.nombre,
        render_video=render_mp4,
        voice_source=voice_source,
        estilo=estilo,
        output_audio_dir=proyecto.dir_audio,
        musica_arg=musica_resuelta,
        guion_musica=guion_musica,
        sin_musica=sin_musica,
        bgm_volume=volumen_musica,
        lufs_objetivo=lufs,
        export_dir=carpeta_salida,
        guion_path=proyecto.guion_json if proyecto.guion_json.exists() else None,
        sin_efectos=sin_efectos,
        sfx_volume=volumen_efectos,
    )


def compute_steps_to_run(
    paso: str | None,
    desde: str | None,
    hasta: str | None,
) -> list[str]:
    if paso:
        return [paso]
    i0 = PASOS_ORDEN.index(desde) if desde else 0
    i1 = PASOS_ORDEN.index(hasta) if hasta else len(PASOS_ORDEN) - 1
    if i0 > i1:
        raise ValueError(f"--desde '{desde}' no puede ir después de --hasta '{hasta}'.")
    return list(PASOS_ORDEN[i0 : i1 + 1])


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Pipeline modular Estudio Reals (1080x1920, 30fps) — modos camara y voz."
    )
    parser.add_argument("--modo", choices=("camara", "voz"), required=True, help="Modo de entrada.")
    parser.add_argument("--entrada", required=True, help="Video (modo camara) o archivo .txt / texto (modo voz).")
    parser.add_argument("--estilo", default="educativo", help="Nombre del estilo en estilos/<nombre>.json.")
    parser.add_argument("--nombre", default=None, help="Nombre del proyecto en proyectos/<nombre>/ (opcional).")
    parser.add_argument("--voz", default=None, help="Voz Edge TTS (solo modo voz; por defecto la del estilo).")
    parser.add_argument("--velocidad", default=None, help="Velocidad Edge TTS, ej: +10%%.")
    parser.add_argument(
        "--modelo-whisper",
        default="small",
        choices=sorted(MIN_PIPELINE_MODELS),
        help="Modelo Whisper en español (mínimo small; default: small).",
    )
    parser.add_argument(
        "--glosario",
        type=Path,
        default=None,
        help="Ruta adicional de glosario.json (se combina con glosario.json raíz y del proyecto).",
    )
    parser.add_argument(
        "--sin-glosario",
        action="store_true",
        help="Desactiva la carga de glosario.json y su initial_prompt automático.",
    )
    parser.add_argument(
        "--initial-prompt",
        default=None,
        help="Prompt inicial de contexto para mejorar términos técnicos en Whisper.",
    )
    parser.add_argument("--paso", choices=PASOS_ORDEN, default=None, help="Ejecutar únicamente este paso.")
    parser.add_argument("--desde", choices=PASOS_ORDEN, default=None, help="Iniciar desde este paso.")
    parser.add_argument("--hasta", choices=PASOS_ORDEN, default=None, help="Detener tras completar este paso.")
    parser.add_argument("--max-silencio", type=float, default=0.6, help="Silencio máximo permitido en modo camara (default: 0.6s).")
    parser.add_argument("--margen-corte", type=float, default=0.10, help="Margen de seguridad por corte en segundos (default: 0.10s).")
    parser.add_argument("--forzar-guion", action="store_true", help="Sobrescribir guion.json aunque editado_manualmente sea true.")
    parser.add_argument(
        "--zoom-cortes",
        type=float,
        default=1.08,
        help="Escala del zoom alternado sutil en los cortes de modo camara (default: 1.08; rango 1.0-1.25).",
    )
    parser.add_argument(
        "--sin-zoom-cortes",
        action="store_true",
        help="Desactiva el zoom alternado en cortes de modo camara.",
    )
    parser.add_argument(
        "--imagenes",
        "--escenas",
        dest="imagenes",
        action="append",
        default=None,
        help="Carpeta o rutas de imágenes y/o clips .mp4 para escenas en modo voz (autodetecta clips/, videos/, imagenes/, capturas/).",
    )
    parser.add_argument(
        "--encuadre-escenas",
        default="captura",
        choices=("captura", "llenar"),
        help="Encuadre por defecto de escenas en modo voz: 'captura' (ventana) o 'llenar' (pantalla completa).",
    )
    parser.add_argument(
        "--pie-escenas",
        action="append",
        default=None,
        help="Pie de imagen manual por escena en modo voz (repetible o separado por '|'; usa '' para dejar una escena sin pie).",
    )
    parser.add_argument(
        "--sin-pie-escenas",
        action="store_true",
        help="Deja vacío el pie de imagen en todas las escenas de modo voz.",
    )
    parser.add_argument(
        "--sin-etiqueta-escenas",
        action="store_true",
        help="Oculta la etiqueta flotante ('ESCENA 01'...) en las escenas de modo voz.",
    )
    parser.add_argument(
        "--sin-titulos",
        action="store_true",
        help="Desactiva las tarjetas de títulos superiores para un acabado limpio a pantalla completa sin marcos.",
    )
    parser.add_argument(
        "--crossfade-escenas",
        type=float,
        default=0.40,
        help="Duración del fundido cruzado entre escenas a pantalla completa en segundos (default: 0.40).",
    )
    parser.add_argument(
        "--calidad",
        default="looks",
        choices=("draft", "looks", "delivery", "standard", "high"),
        help="Calidad de render de HyperFrames (default: looks).",
    )
    parser.add_argument("--workers", type=int, default=None, help="Número de workers paralelos para HyperFrames render.")
    parser.add_argument("--omitir-check", action="store_true", help="Saltar hyperframes check antes de renderizar.")
    parser.add_argument(
        "--musica",
        default=None,
        help="Ruta de música de fondo (.mp3/.wav), 'estilo'/'auto' (usa la música licenciada del estilo por defecto) o 'sintetica'.",
    )
    parser.add_argument("--sin-musica", action="store_true", help="Desactiva por completo la música de fondo.")
    parser.add_argument(
        "--volumen-musica",
        type=float,
        default=None,
        help="Ganancia base de la música antes del ducking (por defecto la del estilo, ej. 0.22–0.25).",
    )
    parser.add_argument(
        "--sin-efectos",
        "--sin-sfx",
        dest="sin_efectos",
        action="store_true",
        help="Desactiva los efectos de sonido suaves en transiciones y títulos.",
    )
    parser.add_argument(
        "--volumen-efectos",
        "--volumen-sfx",
        dest="volumen_efectos",
        type=float,
        default=None,
        help="Ganancia base de los efectos suaves (por defecto la del estilo, ej. 0.24).",
    )
    parser.add_argument("--lufs", type=float, default=None, help="Objetivo integrado de volumen en LUFS (default del estilo: -14.0).")
    parser.add_argument("--carpeta-salida", type=Path, default=None, help="Carpeta alternativa de exportación (default: exportados/).")

    args = parser.parse_args()
    estilo = load_style(args.estilo)
    nombre_proyecto = slugify_name(args.nombre or args.entrada)
    proyecto = ProyectoPaths.for_name(nombre_proyecto)
    estado = proyecto.load_estado()
    estado.update({"modo": args.modo, "entrada": args.entrada, "estilo": args.estilo})

    pasos = compute_steps_to_run(args.paso, args.desde, args.hasta)
    resultados: dict[str, dict] = {}

    for step in pasos:
        if step == "voz":
            print(f"[1/7 voz] Modo={args.modo} · Proyecto={proyecto.nombre}")
            res = paso_voz(args.modo, args.entrada, estilo, proyecto, args.voz, args.velocidad)
        elif step == "transcribir":
            print(f"[2/7 transcribir] Whisper ({args.modelo_whisper}, es, task=transcribe, modo={args.modo})")
            res = paso_transcribir(
                args.modo,
                args.entrada,
                proyecto,
                estado,
                args.modelo_whisper,
                glosario_path=args.glosario,
                sin_glosario=args.sin_glosario,
                initial_prompt=args.initial_prompt,
            )
        elif step == "cortar":
            print(f"[3/7 cortar] Silencios > {args.max_silencio}s y muletillas (margen={args.margen_corte}s)")
            res = paso_cortar(args.modo, estilo, proyecto, estado, args.max_silencio, args.margen_corte)
        elif step == "guion":
            print(f"[4/7 guion] Generando {proyecto.guion_json.name} (estilo={estilo['nombre']})")
            res = paso_guion(
                args.modo,
                estilo,
                proyecto,
                estado,
                forzar_guion=args.forzar_guion,
                zoom_cortes_activo=not args.sin_zoom_cortes,
                zoom_cortes_escala=args.zoom_cortes,
                imagenes_escenas=args.imagenes,
                modo_encuadre_escenas=args.encuadre_escenas,
                pies_escenas=args.pie_escenas,
                sin_pie_escenas=args.sin_pie_escenas,
                sin_etiqueta_escenas=args.sin_etiqueta_escenas,
                sin_titulos=args.sin_titulos,
                crossfade_escenas=args.crossfade_escenas,
            )
        elif step == "componer":
            print(f"[5/7 componer] Composición HyperFrames 1080x1920 @ {estilo['resolucion']['fps']}fps (estilo={estilo['nombre']})")
            res = paso_componer(estilo, proyecto)
        elif step == "render":
            print(f"[6/7 render] Validando y renderizando con HyperFrames (calidad={args.calidad})")
            res = paso_render(
                estilo,
                proyecto,
                calidad=args.calidad,
                workers=args.workers,
                omitir_check=args.omitir_check,
            )
        elif step == "audio":
            print(f"[7/7 audio] Música por estilo + ducking vocal + SFX suaves + normalización a {args.lufs or estilo['audio']['lufs_objetivo']} LUFS")
            res = paso_audio(
                args.modo,
                estilo,
                proyecto,
                musica=args.musica,
                sin_musica=args.sin_musica,
                volumen_musica=args.volumen_musica,
                sin_efectos=args.sin_efectos,
                volumen_efectos=args.volumen_efectos,
                lufs=args.lufs,
                carpeta_salida=args.carpeta_salida,
            )
        else:
            raise NotImplementedError(
                f"El paso '{step}' se implementará en la siguiente etapa del plan."
            )

        estado.setdefault("pasos_completados", {})[step] = res
        proyecto.save_estado(estado)
        resultados[step] = res

    print("\n=== RESUMEN DE EJECUCIÓN ===")
    print(json.dumps({"proyecto": str(proyecto.base), "resultados": resultados}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
