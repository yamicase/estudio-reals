"""Genera el guion de ~60s con Edge TTS y transcribe con Whisper."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from media import probe_info
from transcribe import transcribe_file
from tts import synthesize

SCRIPT_TEXT = (
    "Cinco datos del espacio que parecen pura ciencia ficción, pero son cien por ciento reales. "
    "Número uno: en los planetas Neptuno y Urano literalmente llueven diamantes. "
    "La presión extrema en sus atmósferas comprime el carbono hasta convertirlo en cristales gigantes que caen hacia el núcleo. "
    "Número dos: un solo día en Venus dura más que un año entero en Venus. "
    "Gira tan lento sobre su propio eje que completa una vuelta alrededor del Sol antes de terminar un solo giro. "
    "Número tres: una cucharadita de una estrella de neutrones pesaría cerca de mil millones de toneladas en la Tierra, "
    "casi lo mismo que el monte Everest entero comprimido en una sola cuchara. "
    "Número cuatro: en el espacio existe una nube gigante llamada Sagitario B dos, "
    "que contiene miles de millones de litros de alcohol y compuestos con aroma a frambuesas. "
    "Y número cinco: las huellas que dejaron los astronautas en la Luna seguirán ahí por millones de años, "
    "porque no hay viento ni agua que pueda borrarlas. "
    "Si te voló la cabeza alguno de estos datos, guarda este video y síguenos para más curiosidades del universo."
)


def main() -> None:
    audio_path = Path("assets/audio/reel_espacio_60s_alex.mp3")
    subs_dir = Path("assets/subtitulos")

    print("1/2 Generando voz con Edge TTS (es-PE-AlexNeural)...")
    asyncio.run(
        synthesize(
            text=SCRIPT_TEXT,
            output_audio=audio_path,
            voice="es-PE-AlexNeural",
            rate="+15%",
            pitch="+0Hz",
            save_subtitles=True,
        )
    )
    info = probe_info(audio_path)
    print(f"Duración audio: {info['duration']:.2f}s")

    print("2/2 Transcribiendo con Whisper (base)...")
    w = transcribe_file(
        input_path=audio_path,
        output_dir=subs_dir,
        model_size="base",
        language="es",
    )
    print(json.dumps({"duration": info["duration"], **w}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
