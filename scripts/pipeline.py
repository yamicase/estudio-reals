"""Orquestador del motor de video: Edge TTS -> Whisper -> HyperFrames -> FFmpeg."""

from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
from pathlib import Path

from ffmpeg_utils import build_env_with_ffmpeg
from media import burn_subtitles, mux_media, probe_info
from transcribe import transcribe_file
from tts import DEFAULT_VOICE, synthesize


def run_hyperframes_render(composition: Path, output_mp4: Path, fps: int = 30) -> None:
    env = build_env_with_ffmpeg()
    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "npx.cmd",
        "hyperframes",
        "render",
        "-c",
        str(composition),
        "-o",
        str(output_mp4),
        "--fps",
        str(fps),
    ]
    subprocess.run(cmd, check=True, env=env)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Pipeline completo: Edge TTS + Whisper + HyperFrames + FFmpeg."
    )
    parser.add_argument("--text", "-t", required=True, help="Guion para generar la voz con Edge TTS.")
    parser.add_argument("--name", "-n", default="reel_final", help="Nombre base de salida (sin extensión).")
    parser.add_argument("--voice", "-v", default=DEFAULT_VOICE, help="Voz de Edge TTS.")
    parser.add_argument("--whisper-model", "-m", default="base", help="Modelo Whisper (tiny, base, small, medium).")
    parser.add_argument("--composition", "-c", type=Path, default=Path("index.html"), help="Composición HyperFrames.")
    parser.add_argument("--bgm", type=Path, default=None, help="Música de fondo opcional.")
    parser.add_argument("--burn-subs", action="store_true", help="Quemar los subtítulos SRT en el video final.")
    parser.add_argument("--fps", type=int, default=30, help="FPS del render HyperFrames.")

    args = parser.parse_args()

    audio_path = Path("assets/audio") / f"{args.name}.mp3"
    subs_dir = Path("assets/subtitulos")
    raw_render = Path("assets") / f"{args.name}_sin_audio.mp4"
    muxed_out = Path("exportados") / f"{args.name}.mp4"

    print("1/4 Generando voz con Edge TTS...")
    tts_res = asyncio.run(
        synthesize(
            text=args.text,
            output_audio=audio_path,
            voice=args.voice,
            rate="+0%",
            pitch="+0Hz",
            save_subtitles=True,
        )
    )
    audio_info = probe_info(audio_path)
    print(f"    Audio listo ({audio_info['duration']:.2f}s): {audio_path}")

    print("2/4 Transcribiendo con Whisper (timestamps por palabra)...")
    whisper_res = transcribe_file(
        input_path=audio_path,
        output_dir=subs_dir,
        model_size=args.whisper_model,
        language="es",
    )
    print(f"    Subtítulos listos: {whisper_res['srt']} ({whisper_res['words']} palabras)")

    print("3/4 Renderizando composición con HyperFrames...")
    run_hyperframes_render(args.composition, raw_render, fps=args.fps)
    print(f"    Render visual listo: {raw_render}")

    print("4/4 Uniendo video y audio con FFmpeg...")
    if args.burn_subs:
        temp_muxed = Path("assets") / f"{args.name}_muxed.mp4"
        mux_media(raw_render, audio_path, temp_muxed, bgm_path=args.bgm)
        burn_subtitles(temp_muxed, Path(whisper_res["srt"]), muxed_out)
    else:
        mux_media(raw_render, audio_path, muxed_out, bgm_path=args.bgm)

    summary = {
        "video_final": str(muxed_out),
        "audio": tts_res["audio"],
        "srt": whisper_res["srt"],
        "subtitulos_json": whisper_res["json"],
    }
    print("\nPipeline completado:")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
