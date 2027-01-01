"""Pruebas automatizadas para Mejora 1: subtítulos precisos en modo voz y glosario/initial_prompt en modo camara."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR / "scripts"))

from subtitulos_align import (
    align_script_with_whisper_words,
    apply_glossary_to_words,
    build_initial_prompt,
    load_glossary,
    rebuild_segments_from_words,
)
import transcribe as transcribe_mod


class TestAlignScriptWithWhisper(unittest.TestCase):
    def test_aligns_garbled_technical_words_preserving_whisper_timestamps(self) -> None:
        script = "Con ReseñaYa, Supabase y Next.js ejecutas npm run dev y revisas el README en segundos."
        # Transcripción real distorsionada típica de Whisper small
        whisper_words = [
            {"word": "Con", "start": 0.10, "end": 0.30, "probability": 0.99},
            {"word": "reseña", "start": 0.30, "end": 0.72, "probability": 0.85},
            {"word": "ya,", "start": 0.72, "end": 1.05, "probability": 0.91},
            {"word": "su", "start": 1.15, "end": 1.32, "probability": 0.70},
            {"word": "pa'", "start": 1.32, "end": 1.55, "probability": 0.62},
            {"word": "base", "start": 1.55, "end": 1.92, "probability": 0.88},
            {"word": "y", "start": 1.95, "end": 2.05, "probability": 0.98},
            {"word": "NextUp", "start": 2.05, "end": 2.55, "probability": 0.55},
            {"word": "ya", "start": 2.55, "end": 2.75, "probability": 0.60},
            {"word": "ejecutas", "start": 2.80, "end": 3.30, "probability": 0.96},
            {"word": "Santiago", "start": 3.35, "end": 3.90, "probability": 0.45},
            {"word": "Rwanda", "start": 3.90, "end": 4.45, "probability": 0.42},
            {"word": "y", "start": 4.50, "end": 4.60, "probability": 0.99},
            {"word": "revisas", "start": 4.60, "end": 5.05, "probability": 0.97},
            {"word": "el", "start": 5.05, "end": 5.20, "probability": 0.99},
            {"word": "reatme", "start": 5.20, "end": 5.75, "probability": 0.51},
            {"word": "en", "start": 5.80, "end": 5.95, "probability": 0.99},
            {"word": "segundos.", "start": 5.95, "end": 6.60, "probability": 0.99},
        ]

        aligned, stats = align_script_with_whisper_words(script, whisper_words, total_duration=6.8)
        self.assertTrue(stats["alineado"])
        self.assertEqual([w["word"] for w in aligned], script.split())

        by_word = {w["word"]: w for w in aligned}
        # Anclas exactas conservan los tiempos de Whisper
        self.assertEqual(by_word["Con"]["start"], 0.10)
        self.assertEqual(by_word["ejecutas"]["start"], 2.80)
        self.assertEqual(by_word["segundos."]["end"], 6.60)

        # Palabras técnicas fusionadas/divididas heredan exactamente el rango temporal de Whisper
        self.assertGreaterEqual(by_word["Supabase"]["start"], 1.05)
        self.assertLessEqual(by_word["Supabase"]["end"], 1.95)
        self.assertEqual(by_word["README"]["start"], 5.20)
        self.assertEqual(by_word["README"]["end"], 5.75)

        # Tiempos estrictamente crecientes y dentro de [0, 6.8]
        for idx, w in enumerate(aligned):
            self.assertGreater(w["end"], w["start"])
            self.assertLessEqual(w["end"], 6.8)
            if idx > 0:
                self.assertGreaterEqual(w["start"], aligned[idx - 1]["end"])

    def test_interpolates_missing_word_between_anchors(self) -> None:
        script = "Abre ahora tu terminal."
        whisper_words = [
            {"word": "Abre", "start": 0.0, "end": 0.4, "probability": 0.98},
            {"word": "tu", "start": 0.9, "end": 1.1, "probability": 0.98},
            {"word": "terminal.", "start": 1.1, "end": 1.7, "probability": 0.99},
        ]
        aligned, stats = align_script_with_whisper_words(script, whisper_words, total_duration=2.0)
        self.assertEqual([w["word"] for w in aligned], ["Abre", "ahora", "tu", "terminal."])
        self.assertEqual(aligned[1]["start"], 0.4)
        self.assertEqual(aligned[1]["end"], 0.9)
        self.assertGreaterEqual(stats["palabras_ajustadas"], 1)


class TestGlossaryAndInitialPrompt(unittest.TestCase):
    def test_load_and_merge_global_project_and_cli_glossaries(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            proj = root / "proyectos" / "mi_reel"
            proj.mkdir(parents=True)
            cli_g = root / "custom_glosario.json"

            (root / "glosario.json").write_text(
                json.dumps(
                    {
                        "initial_prompt": "Base prompt.",
                        "terminos": ["Supabase", "GitHub"],
                        "reemplazos": {"redmi": "README", "supa base": "Supabase"},
                    }
                ),
                encoding="utf-8",
            )
            (proj / "glosario.json").write_text(
                json.dumps(
                    {
                        "terminos": ["ReseñaYa", "supabase"],
                        "reemplazos": {"redmi": "README.md"},
                    }
                ),
                encoding="utf-8",
            )
            cli_g.write_text(
                json.dumps({"terminos": ["HyperFrames"], "reemplazos": {"hiper": "HyperFrames"}}),
                encoding="utf-8",
            )

            merged = load_glossary(project_dir=proj, extra_glossary=cli_g, root_dir=root)
            self.assertEqual(len(merged["fuentes"]), 3)
            self.assertEqual(merged["reemplazos"]["redmi"], "README.md")
            self.assertEqual(merged["reemplazos"]["hiper"], "HyperFrames")
            self.assertIn("ReseñaYa", merged["terminos"])
            self.assertIn("HyperFrames", merged["terminos"])

            prompt = build_initial_prompt(merged, custom_prompt="Contexto dental.")
            self.assertIsNotNone(prompt)
            assert prompt is not None
            self.assertIn("Contexto dental.", prompt)
            self.assertIn("Base prompt.", prompt)
            self.assertIn("ReseñaYa", prompt)

    def test_apply_glossary_multiword_and_canonical_casing_preserves_punctuation_and_times(self) -> None:
        glossary = {
            "terminos": ["README", "Supabase", "Next.js"],
            "reemplazos": {
                "su pa base": "Supabase",
                "santiago rwanda": "npm run dev",
                "reseña ya": "ReseñaYa",
            },
        }
        words = [
            {"word": "¿Con", "start": 0.0, "end": 0.3, "probability": 0.99},
            {"word": "reseña", "start": 0.3, "end": 0.6, "probability": 0.9},
            {"word": "ya,", "start": 0.6, "end": 0.9, "probability": 0.9},
            {"word": "su", "start": 1.0, "end": 1.2, "probability": 0.8},
            {"word": "pa-base", "start": 1.2, "end": 1.7, "probability": 0.8},
            {"word": "corres", "start": 1.8, "end": 2.1, "probability": 0.95},
            {"word": "Santiago", "start": 2.2, "end": 2.6, "probability": 0.5},
            {"word": "Rwanda", "start": 2.6, "end": 3.1, "probability": 0.5},
            {"word": "y", "start": 3.2, "end": 3.3, "probability": 0.99},
            {"word": "readme?", "start": 3.3, "end": 3.8, "probability": 0.92},
        ]

        out, corrections = apply_glossary_to_words(words, glossary, total_duration=4.0)
        self.assertEqual(
            [w["word"] for w in out],
            ["¿Con", "ReseñaYa,", "Supabase", "corres", "npm", "run", "dev", "y", "README?"],
        )
        # "ReseñaYa," conserva el rango 0.3..0.9 y la coma final
        self.assertEqual(out[1]["start"], 0.3)
        self.assertEqual(out[1]["end"], 0.9)
        # "Supabase" fusiona "su" + "pa-base" (1.0..1.7)
        self.assertEqual(out[2]["start"], 1.0)
        self.assertEqual(out[2]["end"], 1.7)
        # "npm run dev" reparte 2.2..3.1 de forma creciente
        self.assertEqual(out[4]["start"], 2.2)
        self.assertEqual(out[6]["end"], 3.1)
        self.assertGreaterEqual(len(corrections), 4)

        segs = rebuild_segments_from_words(out)
        self.assertEqual(len(segs), 1)
        self.assertIn("Supabase", segs[0]["text"])
        self.assertIn("npm run dev", segs[0]["text"])


class TestTranscribeIntegration(unittest.TestCase):
    def test_transcribe_passes_initial_prompt_and_applies_glossary_or_script(self) -> None:
        captured_kwargs: dict = {}

        class FakeWhisperModel:
            def __init__(self, *args, **kwargs):
                pass

            def transcribe(self, path, **kwargs):
                captured_kwargs.clear()
                captured_kwargs.update(kwargs)
                seg = SimpleNamespace(
                    start=0.0,
                    end=2.5,
                    text="Con su pa-base y redmi.",
                    words=[
                        SimpleNamespace(word="Con", start=0.0, end=0.4, probability=0.98),
                        SimpleNamespace(word="su", start=0.4, end=0.6, probability=0.70),
                        SimpleNamespace(word="pa-base", start=0.6, end=1.2, probability=0.72),
                        SimpleNamespace(word="y", start=1.3, end=1.5, probability=0.99),
                        SimpleNamespace(word="redmi.", start=1.5, end=2.3, probability=0.60),
                    ],
                )
                info = SimpleNamespace(language="es", language_probability=0.99, duration=2.5)
                return iter([seg]), info

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            fake_wav = tmp_dir / "audio.wav"
            fake_wav.write_bytes(b"RIFF0000WAVE")

            glossary = {
                "fuentes": ["glosario.json"],
                "initial_prompt": "Vocabulario: Supabase, README.",
                "terminos": ["Supabase", "README"],
                "reemplazos": {"su pa base": "Supabase", "redmi": "README"},
            }

            with patch.object(transcribe_mod, "WhisperModel", FakeWhisperModel):
                # 1) Modo camara: initial_prompt + glosario
                res_cam = transcribe_mod.transcribe_file(
                    input_path=fake_wav,
                    output_dir=tmp_dir / "cam",
                    model_size="small",
                    enforce_min_small=True,
                    glossary=glossary,
                    initial_prompt="Extra contexto.",
                )
                self.assertIn("initial_prompt", captured_kwargs)
                self.assertIn("Supabase", captured_kwargs["initial_prompt"])
                self.assertIn("Extra contexto.", captured_kwargs["initial_prompt"])
                self.assertEqual(res_cam["correcciones_glosario"], 2)
                self.assertEqual(
                    Path(res_cam["txt"]).read_text(encoding="utf-8"),
                    "Con Supabase y README.",
                )
                self.assertTrue((tmp_dir / "cam" / "audio_whisper_raw.json").exists())

                # 2) Modo voz: alineación con texto original del guion
                res_voz = transcribe_mod.transcribe_file(
                    input_path=fake_wav,
                    output_dir=tmp_dir / "voz",
                    model_size="small",
                    enforce_min_small=True,
                    align_script_text="Con Supabase y README.md.",
                )
                self.assertTrue(res_voz["alineado_con_guion_original"])
                self.assertEqual(
                    Path(res_voz["txt"]).read_text(encoding="utf-8"),
                    "Con Supabase y README.md.",
                )


if __name__ == "__main__":
    unittest.main()
