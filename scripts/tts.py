"""Generador de voz en off (TTS) con Edge TTS + marcas de tiempo por palabra."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

import edge_tts

DEFAULT_VOICE = "es-MX-DaliaNeural"


async def list_voices(locale_prefix: str) -> None:
    voices = await edge_tts.list_voices()
    filtered = [
        v for v in voices if v.get("Locale", "").lower().startswith(locale_prefix.lower())
    ]
    for v in filtered:
        print(f"{v['ShortName']:<28} | {v['Gender']:<6} | {v['Locale']}")
    print(f"\nTotal voces ({locale_prefix}): {len(filtered)}")


async def synthesize(
    text: str,
    output_audio: Path,
    voice: str,
    rate: str,
    pitch: str,
    save_subtitles: bool,
) -> dict:
    output_audio.parent.mkdir(parents=True, exist_ok=True)
    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
    submaker = edge_tts.SubMaker()
    word_timings: list[dict] = []

    with output_audio.open("wb") as audio_file:
        async for chunk in communicate.stream():
            chunk_type = chunk.get("type")
            if chunk_type == "audio":
                audio_file.write(chunk["data"])
            elif chunk_type in ("WordBoundary", "SentenceBoundary"):
                submaker.feed(chunk)
                if chunk_type == "WordBoundary":
                    start_sec = chunk["offset"] / 10_000_000
                    dur_sec = chunk["duration"] / 10_000_000
                    word_timings.append(
                        {
                            "word": chunk["text"],
                            "start": round(start_sec, 3),
                            "end": round(start_sec + dur_sec, 3),
                        }
                    )

    result = {
        "audio": str(output_audio),
        "voice": voice,
        "words_count": len(word_timings),
    }

    if save_subtitles:
        srt_path = output_audio.with_suffix(".srt")
        json_path = output_audio.with_suffix(".timings.json")
        srt_path.write_text(submaker.get_srt(), encoding="utf-8")
        json_path.write_text(
            json.dumps({"voice": voice, "text": text, "words": word_timings}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        result["srt"] = str(srt_path)
        result["timings_json"] = str(json_path)

    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Genera locución con Edge TTS.")
    parser.add_argument("--text", "-t", help="Texto a locutar.")
    parser.add_argument("--file", "-f", type=Path, help="Archivo .txt con el guion.")
    parser.add_argument("--voice", "-v", default=DEFAULT_VOICE, help=f"Voz Edge TTS (default: {DEFAULT_VOICE}).")
    parser.add_argument("--rate", default="+0%", help="Velocidad, ej: +10% o -5%.")
    parser.add_argument("--pitch", default="+0Hz", help="Tono, ej: +2Hz o -2Hz.")
    parser.add_argument(
        "--out",
        "-o",
        type=Path,
        default=Path("assets/audio/voz.mp3"),
        help="Ruta del archivo MP3 de salida.",
    )
    parser.add_argument("--no-subs", action="store_true", help="No generar .srt ni .timings.json.")
    parser.add_argument("--list-voices", nargs="?", const="es", help="Lista voces por idioma (ej: es, en).")

    args = parser.parse_args()

    if args.list_voices:
        asyncio.run(list_voices(args.list_voices))
        return

    text = args.text
    if args.file:
        text = args.file.read_text(encoding="utf-8").strip()
    if not text:
        parser.error("Debes pasar --text '...' o --file ruta/al/guion.txt (o --list-voices).")

    res = asyncio.run(
        synthesize(
            text=text,
            output_audio=args.out,
            voice=args.voice,
            rate=args.rate,
            pitch=args.pitch,
            save_subtitles=not args.no_subs,
        )
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
