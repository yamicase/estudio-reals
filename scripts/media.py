"""Herramientas de FFmpeg para el motor de video (Reels 9:16, audio, muxing, subtítulos)."""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

from ffmpeg_utils import get_ffmpeg_path, get_ffprobe_path


def run_cmd(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, check=True, text=True, capture_output=True)


def probe_info(input_path: Path) -> dict:
    ffprobe = get_ffprobe_path()
    res = run_cmd(
        [
            ffprobe,
            "-v",
            "quiet",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(input_path),
        ]
    )
    data = json.loads(res.stdout)
    video_stream = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    audio_stream = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    return {
        "file": str(input_path),
        "duration": float(data.get("format", {}).get("duration", 0)),
        "size_bytes": int(data.get("format", {}).get("size", 0)),
        "video": (
            {
                "codec": video_stream.get("codec_name"),
                "width": video_stream.get("width"),
                "height": video_stream.get("height"),
                "fps": video_stream.get("r_frame_rate"),
            }
            if video_stream
            else None
        ),
        "audio": (
            {
                "codec": audio_stream.get("codec_name"),
                "sample_rate": audio_stream.get("sample_rate"),
                "channels": audio_stream.get("channels"),
            }
            if audio_stream
            else None
        ),
    }


def to_vertical(input_path: Path, output_path: Path, width: int = 1080, height: int = 1920, fps: int = 30) -> None:
    ffmpeg = get_ffmpeg_path()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    vf = (
        f"scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},fps={fps}"
    )
    run_cmd(
        [
            ffmpeg,
            "-y",
            "-i",
            str(input_path),
            "-vf",
            vf,
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            str(output_path),
        ]
    )


def extract_audio(input_path: Path, output_path: Path) -> None:
    ffmpeg = get_ffmpeg_path()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    run_cmd(
        [
            ffmpeg,
            "-y",
            "-i",
            str(input_path),
            "-vn",
            "-acodec",
            "pcm_s16le",
            "-ar",
            "16000",
            "-ac",
            "1",
            str(output_path),
        ]
    )


def mux_media(
    video_path: Path,
    audio_path: Path,
    output_path: Path,
    bgm_path: Path | None = None,
    bgm_volume: float = 0.15,
) -> None:
    ffmpeg = get_ffmpeg_path()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if bgm_path:
        filter_complex = (
            f"[1:a]volume=1.0[voice];"
            f"[2:a]volume={bgm_volume}[bgm];"
            f"[voice][bgm]amix=inputs=2:duration=first:dropout_transition=2[aout]"
        )
        cmd = [
            ffmpeg,
            "-y",
            "-i",
            str(video_path),
            "-i",
            str(audio_path),
            "-i",
            str(bgm_path),
            "-filter_complex",
            filter_complex,
            "-map",
            "0:v:0",
            "-map",
            "[aout]",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-ar",
            "44100",
            "-ac",
            "2",
            "-movflags",
            "+faststart",
            "-shortest",
            str(output_path),
        ]
    else:
        cmd = [
            ffmpeg,
            "-y",
            "-i",
            str(video_path),
            "-i",
            str(audio_path),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-ar",
            "44100",
            "-ac",
            "2",
            "-movflags",
            "+faststart",
            "-shortest",
            str(output_path),
        ]
    run_cmd(cmd)


def burn_subtitles(video_path: Path, srt_path: Path, output_path: Path) -> None:
    ffmpeg = get_ffmpeg_path()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    escaped_srt = str(srt_path.resolve()).replace("\\", "/").replace(":", "\\:")
    vf = (
        f"subtitles='{escaped_srt}':force_style="
        "'FontName=Arial,FontSize=20,Bold=1,PrimaryColour=&H00FFFFFF,"
        "OutlineColour=&H00000000,Outline=2,Shadow=1,Alignment=2,MarginV=65'"
    )
    run_cmd(
        [
            ffmpeg,
            "-y",
            "-i",
            str(video_path),
            "-vf",
            vf,
            "-c:v",
            "libx264",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "copy",
            str(output_path),
        ]
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Utilidades FFmpeg para estudio-reals.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_info = sub.add_parser("info", help="Muestra metadatos de un video/audio.")
    p_info.add_argument("input", type=Path)

    p_vert = sub.add_parser("to-vertical", help="Convierte un video a 1080x1920 (9:16).")
    p_vert.add_argument("input", type=Path)
    p_vert.add_argument("output", type=Path)
    p_vert.add_argument("--fps", type=int, default=30)

    p_ext = sub.add_parser("extract-audio", help="Extrae audio WAV 16kHz mono para Whisper.")
    p_ext.add_argument("input", type=Path)
    p_ext.add_argument("output", type=Path)

    p_mux = sub.add_parser("mux", help="Une video renderizado con locución y música opcional.")
    p_mux.add_argument("video", type=Path)
    p_mux.add_argument("audio", type=Path)
    p_mux.add_argument("output", type=Path)
    p_mux.add_argument("--bgm", type=Path, default=None)
    p_mux.add_argument("--bgm-volume", type=float, default=0.15)

    p_burn = sub.add_parser("burn-subs", help="Quema subtítulos .srt sobre un video.")
    p_burn.add_argument("video", type=Path)
    p_burn.add_argument("srt", type=Path)
    p_burn.add_argument("output", type=Path)

    args = parser.parse_args()

    if args.command == "info":
        print(json.dumps(probe_info(args.input), ensure_ascii=False, indent=2))
    elif args.command == "to-vertical":
        to_vertical(args.input, args.output, fps=args.fps)
        print(f"OK -> {args.output}")
    elif args.command == "extract-audio":
        extract_audio(args.input, args.output)
        print(f"OK -> {args.output}")
    elif args.command == "mux":
        mux_media(args.video, args.audio, args.output, bgm_path=args.bgm, bgm_volume=args.bgm_volume)
        print(f"OK -> {args.output}")
    elif args.command == "burn-subs":
        burn_subtitles(args.video, args.srt, args.output)
        print(f"OK -> {args.output}")


if __name__ == "__main__":
    main()
