"""Pruebas automatizadas para la Mejora 3 (Audio: música por estilo, SFX suaves, ducking vocal y licencias)."""

from __future__ import annotations

import json
import math
import struct
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT_DIR / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from audio_mix import (
    build_sfx_events,
    format_music_credit_text,
    mix_with_ducking,
    resolve_style_music,
    run_audio_export_step,
)
from ffmpeg_utils import get_ffmpeg_path
from proyecto import load_style


def _write_wav(path: Path, samples_l: list[float], samples_r: list[float] | None = None, sr: int = 48000) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if samples_r is None:
        samples_r = samples_l
    buf = bytearray()
    for l_val, r_val in zip(samples_l, samples_r):
        s_l = max(-32767, min(32767, int(l_val * 32767)))
        s_r = max(-32767, min(32767, int(r_val * 32767)))
        buf.extend(struct.pack("<hh", s_l, s_r))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(bytes(buf))
    return path


def _make_voice_with_pause_wav(path: Path, duration: float = 5.0, sr: int = 48000) -> Path:
    """Genera una señal tipo voz: activa en [0.3, 2.2] y [3.6, 4.7], silenciosa en [2.2, 3.6]."""
    n_total = int(duration * sr)
    samples: list[float] = []
    for n in range(n_total):
        t = n / sr
        speaking = (0.3 <= t <= 2.2) or (3.6 <= t <= 4.7)
        if speaking:
            # Armónicos en rango vocal (220 Hz + 440 Hz + 880 Hz)
            val = 0.30 * math.sin(2.0 * math.pi * 220.0 * t)
            val += 0.14 * math.sin(2.0 * math.pi * 440.0 * t)
            val += 0.06 * math.sin(2.0 * math.pi * 880.0 * t)
            samples.append(val)
        else:
            samples.append(0.0)
    return _write_wav(path, samples, sr=sr)


def _make_constant_bgm_wav(path: Path, duration: float = 5.5, sr: int = 48000) -> Path:
    """Genera una cama musical estable (440 Hz + 660 Hz) para medir la atenuación exacta del ducking."""
    n_total = int(duration * sr)
    samples = [
        0.25 * math.sin(2.0 * math.pi * 330.0 * (n / sr))
        + 0.15 * math.sin(2.0 * math.pi * 495.0 * (n / sr))
        for n in range(n_total)
    ]
    return _write_wav(path, samples, sr=sr)


def _make_dummy_video_mp4(path: Path, duration: float = 5.0) -> Path:
    ffmpeg = get_ffmpeg_path()
    subprocess.run(
        [
            ffmpeg,
            "-hide_banner",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"color=c=0x0b1220:s=360x640:r=30:d={duration:.2f}",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(path),
        ],
        check=True,
        capture_output=True,
    )
    return path


def _read_mono_f32(wav_path: Path, t0: float, t1: float) -> list[float]:
    ffmpeg = get_ffmpeg_path()
    proc = subprocess.run(
        [
            ffmpeg,
            "-hide_banner",
            "-ss",
            f"{t0:.3f}",
            "-to",
            f"{t1:.3f}",
            "-i",
            str(wav_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "48000",
            "-f",
            "s16le",
            "-",
        ],
        check=True,
        capture_output=True,
    )
    raw = struct.unpack(f"<{len(proc.stdout) // 2}h", proc.stdout)
    return [x / 32768.0 for x in raw]


def _rms_db(samples: list[float]) -> float:
    rms = math.sqrt(sum(x * x for x in samples) / max(1, len(samples)))
    return 20.0 * math.log10(max(rms, 1e-7))


class TestAudioMejora3(unittest.TestCase):
    def test_licencias_y_assets_de_todos_los_estilos_existen(self) -> None:
        licencias_md = ROOT_DIR / "assets" / "LICENCIAS.md"
        self.assertTrue(licencias_md.is_file(), "Debe existir assets/LICENCIAS.md")
        lic_text = licencias_md.read_text(encoding="utf-8")

        self.assertIn("CC BY 4.0", lic_text)
        self.assertIn("CC0 1.0", lic_text)
        self.assertIn("Kevin MacLeod", lic_text)
        self.assertIn("Kenney", lic_text)

        music_paths: set[Path] = set()
        for nombre in ("educativo", "noticia", "storytelling"):
            estilo = load_style(nombre)
            audio_cfg = estilo["audio"]
            musica_rel = audio_cfg["musica_default"]
            musica_abs = ROOT_DIR / musica_rel
            self.assertTrue(musica_abs.is_file(), f"Falta música del estilo {nombre}: {musica_abs}")
            self.assertIn(musica_rel, lic_text, f"{musica_rel} debe estar documentado en assets/LICENCIAS.md")
            music_paths.add(musica_abs.resolve())

            sfx_mapa = audio_cfg["sfx_mapa"]
            for key, sfx_rel in sfx_mapa.items():
                sfx_abs = ROOT_DIR / sfx_rel
                self.assertTrue(sfx_abs.is_file(), f"Falta SFX '{key}' del estilo {nombre}: {sfx_abs}")
                self.assertIn(sfx_rel, lic_text, f"{sfx_rel} debe estar documentado en assets/LICENCIAS.md")

        # Cada uno de los 3 estilos tiene su propia música distinta
        self.assertEqual(len(music_paths), 3)

        # Todos los archivos físicos en assets/musica y assets/sfx están anotados en LICENCIAS.md
        for folder in ("musica", "sfx"):
            for f in (ROOT_DIR / "assets" / folder).iterdir():
                if f.is_file():
                    rel = f"assets/{folder}/{f.name}"
                    self.assertIn(rel, lic_text, f"El archivo {rel} no figura en assets/LICENCIAS.md")

    def test_resolve_style_music_precedencia_y_desactivacion(self) -> None:
        estilo = load_style("storytelling")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)

            # Por defecto carga la música licenciada del estilo
            path, origen = resolve_style_music(estilo, tmp_dir, duration=4.0)
            self.assertEqual(origen, "estilo")
            self.assertIsNotNone(path)
            self.assertEqual(path.name, "storytelling.mp3")

            # --sin-musica desactiva siempre, incluso si guion o CLI piden música
            path_off, origen_off = resolve_style_music(
                estilo, tmp_dir, duration=4.0, musica_arg="auto", sin_musica=True
            )
            self.assertIsNone(path_off)
            self.assertEqual(origen_off, "desactivada")

            # Palabra clave 'ninguna' también desactiva
            path_none, origen_none = resolve_style_music(
                estilo, tmp_dir, duration=4.0, musica_arg="ninguna"
            )
            self.assertIsNone(path_none)
            self.assertEqual(origen_none, "desactivada")

            # 'auto' prefiere la pista licenciada del estilo
            path_auto, origen_auto = resolve_style_music(
                estilo, tmp_dir, duration=4.0, musica_arg="auto"
            )
            self.assertEqual(origen_auto, "estilo")
            self.assertEqual(path_auto.name, "storytelling.mp3")

            # 'sintetica' genera cama sintética de respaldo
            path_syn, origen_syn = resolve_style_music(
                estilo, tmp_dir, duration=2.0, musica_arg="sintetica"
            )
            self.assertEqual(origen_syn, "auto_sintetica")
            self.assertTrue(path_syn.is_file())

            # Ruta inexistente falla explícitamente
            with self.assertRaises(FileNotFoundError):
                resolve_style_music(estilo, tmp_dir, duration=4.0, musica_arg="no_existe_xyz.mp3")

    def test_build_sfx_events_titulos_transiciones_y_dedup(self) -> None:
        estilo_noticia = load_style("noticia")
        guion = {
            "titulos": [
                {"id": "titulo_gancho", "tipo": "gancho", "start": 0.0, "end": 2.5, "activo": True},
                {"id": "capitulo_1", "tipo": "capitulo", "start": 3.05, "end": 5.0, "activo": True},
                {"id": "cierre_off", "tipo": "cierre", "start": 7.0, "end": 9.0, "activo": False},
                {"id": "cierre_on", "tipo": "cierre", "start": 7.5, "end": 9.0, "activo": True},
            ],
            "transiciones": [
                {"id": "trans_1", "at": 3.0, "duracion": 0.3, "tipo": "whip-pan-cut"},
                {"id": "trans_2", "at": 5.5, "duracion": 0.3, "tipo": "zoom-through-transition"},
            ],
        }

        events = build_sfx_events(guion, estilo_noticia, duration=9.0, sin_efectos=False)
        # capitulo_1 (3.05s) colisiona dentro de 0.25s con trans_1 (3.0s) -> gana trans_1
        # cierre_off (activo=False) se ignora -> quedan 4 eventos: gancho, trans_1, trans_2, cierre_on
        self.assertEqual([e["id"] for e in events], ["titulo_gancho", "trans_1", "trans_2", "cierre_on"])
        self.assertAlmostEqual(events[0]["at"], 0.04, places=2)
        self.assertTrue(events[0]["archivo"].endswith("titulo_pop.wav"))
        self.assertTrue(events[1]["archivo"].endswith("transicion_whip.wav"))
        self.assertTrue(events[2]["archivo"].endswith("transicion_zoom.wav"))
        self.assertTrue(events[3]["archivo"].endswith("cierre_cta.wav"))

        # --sin-efectos devuelve lista vacía
        self.assertEqual(build_sfx_events(guion, estilo_noticia, duration=9.0, sin_efectos=True), [])

        # Override en guion.json también desactiva SFX
        guion_no_sfx = dict(guion, audio={"efectos": False})
        self.assertEqual(build_sfx_events(guion_no_sfx, estilo_noticia, duration=9.0), [])

    def test_ducking_reduce_musica_cuando_hay_voz(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            voice_wav = _make_voice_with_pause_wav(tmp_dir / "voice.wav", duration=5.0)
            bgm_wav = _make_constant_bgm_wav(tmp_dir / "bgm.wav", duration=5.5)

            voice_only_wav = tmp_dir / "only_voice.wav"
            mixed_wav = tmp_dir / "mixed.wav"

            mix_with_ducking(
                voice_source=voice_wav,
                bgm_source=None,
                output_wav=voice_only_wav,
                duration=5.0,
            )
            mix_info = mix_with_ducking(
                voice_source=voice_wav,
                bgm_source=bgm_wav,
                output_wav=mixed_wav,
                duration=5.0,
                bgm_volume=0.30,
                ducking_threshold=0.018,
                ducking_ratio=8.0,
                attack_ms=15.0,
                release_ms=250.0,
            )
            self.assertTrue(mix_info["ducking_aplicado"])
            self.assertTrue(mix_info["vocal_pocket_eq"])

            # Aislar la señal musical residual durante habla [0.7, 2.0] restando la voz exacta
            v_speech = _read_mono_f32(voice_only_wav, 0.7, 2.0)
            m_speech = _read_mono_f32(mixed_wav, 0.7, 2.0)
            bgm_during_speech = [m - v for m, v in zip(m_speech, v_speech)]

            # En la pausa [2.7, 3.4] la voz es 0 -> la señal medida es solo música recuperada
            bgm_during_pause = _read_mono_f32(mixed_wav, 2.7, 3.4)

            db_speech = _rms_db(bgm_during_speech)
            db_pause = _rms_db(bgm_during_pause)
            # La música debe bajar de forma clara (>= 5 dB) cuando entra la voz
            self.assertLess(
                db_speech,
                db_pause - 5.0,
                f"Se esperaba ducking claro (>=5 dB), medido habla={db_speech:.2f} dB vs pausa={db_pause:.2f} dB",
            )

    def test_export_completo_y_banderas_desactivar_musica_o_efectos(self) -> None:
        estilo_noticia = load_style("noticia")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            video = _make_dummy_video_mp4(tmp_dir / "render_raw.mp4", duration=5.0)
            voice = _make_voice_with_pause_wav(tmp_dir / "voice.wav", duration=5.0)
            export_dir = tmp_dir / "exportados"
            guion_path = tmp_dir / "guion.json"
            guion_path.write_text(
                json.dumps(
                    {
                        "estilo": "noticia",
                        "duracion": 5.0,
                        "fuentes": {"audio_voz": str(voice), "musica_fondo": None},
                        "titulos": [
                            {"id": "titulo_gancho", "tipo": "gancho", "start": 0.0, "end": 2.0, "activo": True},
                            {"id": "cierre_cta", "tipo": "cierre", "start": 3.5, "end": 5.0, "activo": False},
                        ],
                        "transiciones": [
                            {"id": "trans_1", "at": 2.6, "duracion": 0.3, "tipo": "whip-pan-cut"}
                        ],
                    }
                ),
                encoding="utf-8",
            )

            # 1) Completo (música del estilo noticia + SFX suaves)
            rep_full = run_audio_export_step(
                nombre_proyecto="clip_test",
                render_video=video,
                voice_source=voice,
                estilo=estilo_noticia,
                output_audio_dir=tmp_dir / "out_full",
                export_dir=export_dir,
                guion_path=guion_path,
            )
            self.assertTrue(Path(rep_full["exportado"]).is_file())
            self.assertTrue(rep_full["mezcla"]["ducking_aplicado"])
            self.assertEqual(rep_full["mezcla"]["musica_origen"], "estilo")
            self.assertTrue(rep_full["mezcla"]["musica_usada"].endswith("noticia.mp3"))
            self.assertEqual(rep_full["mezcla"]["efectos_aplicados"], 2)
            self.assertGreaterEqual(rep_full["lufs_final_medido"], -15.8)
            self.assertLessEqual(rep_full["lufs_final_medido"], -12.5)
            self.assertLessEqual(rep_full["true_peak_final_dbtp"], -0.5)
            # Crédito .txt junto al video cuando lleva música
            credito_full = Path(rep_full["credito_txt"])
            self.assertEqual(credito_full, Path(rep_full["exportado"]).with_suffix(".txt"))
            self.assertTrue(credito_full.is_file())
            credito_text = credito_full.read_text(encoding="utf-8")
            self.assertIn("Tech Live", credito_text)
            self.assertIn("Kevin MacLeod", credito_text)
            self.assertIn("https://creativecommons.org/licenses/by/4.0/", credito_text)

            # 2) --sin-musica (voz + SFX, sin música -> NO genera .txt de crédito)
            rep_no_music = run_audio_export_step(
                nombre_proyecto="clip_test",
                render_video=video,
                voice_source=voice,
                estilo=estilo_noticia,
                output_audio_dir=tmp_dir / "out_nomusic",
                sin_musica=True,
                export_dir=export_dir,
                guion_path=guion_path,
            )
            self.assertFalse(rep_no_music["mezcla"]["ducking_aplicado"])
            self.assertIsNone(rep_no_music["mezcla"]["musica_usada"])
            self.assertEqual(rep_no_music["mezcla"]["efectos_aplicados"], 2)
            self.assertTrue(rep_no_music["exportado"].endswith("clip_test_2.mp4"))
            self.assertIsNone(rep_no_music["credito_txt"])
            self.assertFalse(Path(rep_no_music["exportado"]).with_suffix(".txt").exists())

            # 3) --sin-efectos (voz + música con ducking, sin SFX -> SÍ genera clip_test_3.txt)
            rep_no_sfx = run_audio_export_step(
                nombre_proyecto="clip_test",
                render_video=video,
                voice_source=voice,
                estilo=estilo_noticia,
                output_audio_dir=tmp_dir / "out_nosfx",
                sin_efectos=True,
                export_dir=export_dir,
                guion_path=guion_path,
            )
            self.assertTrue(rep_no_sfx["mezcla"]["ducking_aplicado"])
            self.assertTrue(rep_no_sfx["mezcla"]["efectos_desactivados"])
            self.assertEqual(rep_no_sfx["mezcla"]["efectos_aplicados"], 0)
            self.assertTrue(rep_no_sfx["exportado"].endswith("clip_test_3.mp4"))
            self.assertTrue(rep_no_sfx["credito_txt"].endswith("clip_test_3.txt"))
            self.assertTrue(Path(rep_no_sfx["credito_txt"]).is_file())

            # 4) --sin-musica --sin-efectos (solo voz limpia -> NO genera .txt)
            rep_voice_only = run_audio_export_step(
                nombre_proyecto="clip_test",
                render_video=video,
                voice_source=voice,
                estilo=estilo_noticia,
                output_audio_dir=tmp_dir / "out_voice",
                sin_musica=True,
                sin_efectos=True,
                export_dir=export_dir,
                guion_path=guion_path,
            )
            self.assertFalse(rep_voice_only["mezcla"]["ducking_aplicado"])
            self.assertEqual(rep_voice_only["mezcla"]["efectos_aplicados"], 0)
            self.assertTrue(rep_voice_only["exportado"].endswith("clip_test_4.mp4"))
            self.assertIsNone(rep_voice_only["credito_txt"])

    def test_format_music_credit_text_por_estilo_y_personalizada(self) -> None:
        self.assertIn("Inspired", format_music_credit_text(Path("assets/musica/educativo.mp3"), "estilo"))
        self.assertIn("Tech Live", format_music_credit_text(Path("assets/musica/noticia.mp3"), "estilo"))
        self.assertIn("Beauty Flow", format_music_credit_text(Path("assets/musica/storytelling.mp3"), "estilo"))
        custom = format_music_credit_text(Path("mi_pista_propia.mp3"), "manual")
        self.assertIn("mi_pista_propia", custom)
        synth = format_music_credit_text(Path("bgm_auto.wav"), "auto_sintetica")
        self.assertIn("Estudio Reals", synth)


if __name__ == "__main__":
    unittest.main()
