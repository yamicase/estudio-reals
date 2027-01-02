"""Pruebas automatizadas para Mejora 2: zoom alternado en cortes (modo camara) y escenas con imágenes/capturas (modo voz)."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR / "scripts"))

from audio_mix import build_sfx_events
from componer import build_composition_html
from ffmpeg_utils import get_ffmpeg_path
from guion import build_guion_json
from media import prepare_scene_video_clip, probe_info
from proyecto import load_style
from ritmo_visual import (
    build_camera_zoom_plan,
    build_voice_scenes,
    discover_scene_images,
    extract_scene_slot,
    format_scene_caption,
    normalize_scenes_for_composition,
)

# PNG válido mínimo 1x1 (sin dependencias externas)
MINIMAL_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
    b"\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
)


class TestCameraAlternatingZoom(unittest.TestCase):
    def test_alternates_subtle_zoom_across_cut_segments(self) -> None:
        cortes = {
            "cortes_aplicados": True,
            "segmentos": [
                {"id": 1, "new_start": 0.0, "new_end": 2.4},
                {"id": 2, "new_start": 2.4, "new_end": 5.1},
                {"id": 3, "new_start": 5.1, "new_end": 7.8},
                {"id": 4, "new_start": 7.8, "new_end": 10.0},
            ],
        }
        plan = build_camera_zoom_plan(cortes, duration=10.0, enabled=True, escala_zoom=1.08)
        self.assertTrue(plan["activo"])
        self.assertEqual([s["scale"] for s in plan["segmentos"]], [1.0, 1.08, 1.0, 1.08])
        self.assertEqual(plan["segmentos"][1]["start"], 2.4)
        self.assertEqual(plan["segmentos"][-1]["end"], 10.0)

    def test_inactive_when_single_segment_or_disabled(self) -> None:
        cortes_one = {"segmentos": [{"id": 1, "new_start": 0.0, "new_end": 4.0}]}
        p1 = build_camera_zoom_plan(cortes_one, duration=4.0, enabled=True)
        self.assertFalse(p1["activo"])
        self.assertEqual(p1["segmentos"][0]["scale"], 1.0)

        cortes_two = {
            "segmentos": [
                {"id": 1, "new_start": 0.0, "new_end": 2.0},
                {"id": 2, "new_start": 2.0, "new_end": 4.0},
            ]
        }
        p2 = build_camera_zoom_plan(cortes_two, duration=4.0, enabled=False)
        self.assertFalse(p2["activo"])


class TestVoiceImageScenes(unittest.TestCase):
    def test_discover_and_build_voice_scenes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            proj = root / "proyectos" / "demo_voz"
            caps = proj / "capturas"
            caps.mkdir(parents=True)
            img1 = caps / "01_terminal.png"
            img2 = caps / "02_panel.png"
            img1.write_bytes(MINIMAL_PNG)
            img2.write_bytes(MINIMAL_PNG)

            found = discover_scene_images(project_dir=proj, root_dir=root)
            self.assertEqual(len(found), 2)

            segments = [
                {"id": 1, "start": 0.0, "end": 4.2, "text": "Paso uno"},
                {"id": 2, "start": 4.2, "end": 8.6, "text": "Paso dos"},
            ]
            scenes = build_voice_scenes(found, segments, duration=8.6, modo_encuadre_default="captura", root_dir=root)
            self.assertEqual(len(scenes), 2)
            self.assertEqual(scenes[0]["start"], 0.0)
            self.assertEqual(scenes[0]["end"], 4.2)
            self.assertEqual(scenes[1]["start"], 4.2)
            self.assertEqual(scenes[1]["end"], 8.6)
            self.assertEqual(scenes[0]["animacion"], "ken_burns_in")
            self.assertEqual(scenes[1]["animacion"], "ken_burns_out")
            self.assertEqual(scenes[0]["modo_encuadre"], "captura")

            norm = normalize_scenes_for_composition(scenes, duration=8.6, guion_dir=proj, root_dir=root)
            self.assertEqual(len(norm), 2)
            self.assertEqual(norm[0]["imagen_path"], img1.resolve())

    def test_scene_caption_no_midword_cut_and_supports_manual_or_empty(self) -> None:
        # Caso reportado: "amanecer dorado sobre las montañas" no debe cortarse a "montañ"
        self.assertEqual(
            format_scene_caption("amanecer dorado sobre las montañas"),
            "amanecer dorado sobre las montañas",
        )
        # Si se impone un límite más corto, corta en palabra completa con "…"
        self.assertEqual(
            format_scene_caption("amanecer dorado sobre las montañas", max_chars=32),
            "amanecer dorado sobre las…",
        )
        # Textos muy largos (>84 caracteres) también cortan en palabra completa con "…"
        long_text = (
            "amanecer dorado sobre las montañas nevadas de los andes iluminando todo el valle "
            "con neblina suave al comienzo del día"
        )
        formatted_long = format_scene_caption(long_text)
        self.assertLessEqual(len(formatted_long), 84)
        self.assertTrue(formatted_long.endswith("…"))
        self.assertTrue(long_text.startswith(formatted_long[:-1]))
        # Verifica que el corte ocurrió en límite de palabra (el siguiente carácter en long_text es espacio)
        self.assertEqual(long_text[len(formatted_long[:-1])], " ")

        # None o vacío -> ""
        self.assertEqual(format_scene_caption(None), "")
        self.assertEqual(format_scene_caption("   "), "")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            proj = root / "proyectos" / "demo_pies"
            caps = proj / "capturas"
            caps.mkdir(parents=True)
            img1 = caps / "01_amanecer_dorado_sobre_las_montañas.png"
            img2 = caps / "02_amanecer_dorado_sobre_las_montañas_nevadas_de_los_andes_al_despertar_el_nuevo_dia_con_niebla.png"
            img1.write_bytes(MINIMAL_PNG)
            img2.write_bytes(MINIMAL_PNG)

            # 1) Derivado automático desde nombre de archivo: sin cortar palabras
            auto_scenes = build_voice_scenes([img1, img2], [], duration=8.0, root_dir=root)
            self.assertEqual(auto_scenes[0]["pie"], "amanecer dorado sobre las montañas")
            self.assertTrue(auto_scenes[1]["pie"].endswith("…"))
            self.assertLessEqual(len(auto_scenes[1]["pie"]), 84)

            # 2) Pie escrito a mano + pie vacío en la segunda escena
            manual_scenes = build_voice_scenes(
                [img1, img2],
                [],
                duration=8.0,
                root_dir=root,
                pies_escenas=["Amanecer en la cordillera|"],
            )
            self.assertEqual(manual_scenes[0]["pie"], "Amanecer en la cordillera")
            self.assertEqual(manual_scenes[1]["pie"], "")

            # 3) --sin-pie-escenas deja todos los pies vacíos
            empty_scenes = build_voice_scenes(
                [img1, img2],
                [],
                duration=8.0,
                root_dir=root,
                sin_pie_escenas=True,
            )
            self.assertEqual([s["pie"] for s in empty_scenes], ["", ""])

            # 4) Normalización respeta pie=None y pie="" sin convertir None en "None"
            manual_scenes[1]["pie"] = None
            norm = normalize_scenes_for_composition(manual_scenes, duration=8.0, guion_dir=proj, root_dir=root)
            self.assertEqual(norm[0]["pie"], "Amanecer en la cordillera")
            self.assertEqual(norm[1]["pie"], "")

            # 5) Composición omite .voz-cap-footer cuando el pie está vacío y soporta 2 líneas en CSS
            estilo = load_style("educativo")
            guion_path = proj / "guion.json"
            fake_audio = proj / "voz.mp3"
            fake_audio.write_bytes(b"ID3fake")
            compose_scenes = [
                dict(manual_scenes[0], imagen=str(img1)),
                dict(manual_scenes[1], imagen=str(img2)),
            ]
            guion_path.write_text(
                json.dumps(
                    {
                        "proyecto": "demo_pies",
                        "modo": "voz",
                        "estilo": "educativo",
                        "resolucion": estilo["resolucion"],
                        "duracion": 6.0,
                        "fuentes": {"video_fondo": None, "audio_voz": str(fake_audio), "musica_fondo": None},
                        "escenas": compose_scenes,
                        "titulos": [],
                        "transiciones": [],
                        "subtitulos": [],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            comp_dir = proj / "05_composicion"
            build_composition_html(guion_path, estilo, comp_dir)
            html_out = (comp_dir / "index.html").read_text(encoding="utf-8")
            css_out = (comp_dir / "styles.css").read_text(encoding="utf-8")
            self.assertEqual(html_out.count("voz-cap-footer"), 1)
            self.assertIn("Amanecer en la cordillera", html_out)
            self.assertNotIn(">None<", html_out)
            self.assertIn("-webkit-line-clamp: 2", css_out)

    def test_sync_scenes_by_phrase_blocks_grouping_and_clauses(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            img_dir = root / "proyectos" / "espacio" / "imagenes"
            img_dir.mkdir(parents=True)
            imgs = []
            for i in range(1, 7):
                p = img_dir / f"0{i}_escena.png"
                p.write_bytes(MINIMAL_PNG)
                imgs.append(p)

            # Helper para construir words sintéticos con tiempos distintos por frase
            def make_words(sentences: list[tuple[str, float, float]]) -> list[dict]:
                out: list[dict] = []
                for text, t0, t1 in sentences:
                    toks = text.split()
                    step = (t1 - t0) / len(toks)
                    for j, tok in enumerate(toks):
                        out.append(
                            {
                                "word": tok,
                                "start": round(t0 + j * step, 3),
                                "end": round(t0 + (j + 1) * step, 3),
                            }
                        )
                return out

            # 1) 6 frases reales con duraciones irregulares -> 6 imágenes 1-a-1 (frase_exacta)
            frases_6 = [
                ("En el espacio nadie escucha.", 0.0, 2.6),
                ("Venus gira al revés.", 3.0, 5.2),
                ("Un día dura más que su año.", 5.6, 9.8),
                ("En Saturno llueven diamantes.", 10.2, 13.4),
                ("Las huellas en la Luna siguen intactas.", 13.8, 18.6),
                ("Guarda este video para más datos.", 19.0, 22.0),
            ]
            words_6 = make_words(frases_6)
            scenes_6 = build_voice_scenes(
                imgs,
                [],
                duration=22.4,
                modo_encuadre_default="llenar",
                root_dir=root,
                sin_pie_escenas=True,
                words=words_6,
            )
            self.assertEqual(len(scenes_6), 6)
            self.assertTrue(all(s["sincronizacion"] == "frase_exacta" for s in scenes_6))
            # Corte entre frase 1 (end=2.6) y frase 2 (start=3.0) cae en la pausa (2.8s), NO en 22.4/6 = 3.73s
            self.assertAlmostEqual(scenes_6[0]["end"], 2.8, places=2)
            self.assertAlmostEqual(scenes_6[1]["start"], 2.8, places=2)
            # Sin pie ni etiqueta flotante en llenar + sin_pie_escenas
            self.assertTrue(all(s["pie"] == "" and s["etiqueta"] == "" for s in scenes_6))
            # Alternancia de movimiento suave de cámara en las 6 escenas
            self.assertEqual(
                [s["animacion"] for s in scenes_6],
                ["ken_burns_in", "ken_burns_out", "pan_lr", "pan_rl", "ken_burns_in", "ken_burns_out"],
            )

            # 2) Bloques del guion original (párrafos) donde escena 1 tiene 2 frases cortas de gancho
            script_6_blocks = (
                "¿Sabías esto? En el espacio nadie escucha.\n\n"
                "Venus gira al revés.\n\n"
                "Un día dura más que su año.\n\n"
                "En Saturno llueven diamantes.\n\n"
                "Las huellas en la Luna siguen intactas.\n\n"
                "Guarda este video para más datos."
            )
            words_7 = make_words(
                [
                    ("¿Sabías esto?", 0.0, 1.1),
                    ("En el espacio nadie escucha.", 1.2, 2.8),
                    ("Venus gira al revés.", 3.2, 5.2),
                    ("Un día dura más que su año.", 5.6, 9.6),
                    ("En Saturno llueven diamantes.", 10.0, 13.4),
                    ("Las huellas en la Luna siguen intactas.", 13.8, 18.6),
                    ("Guarda este video para más datos.", 19.0, 22.0),
                ]
            )
            scenes_blk = build_voice_scenes(
                imgs,
                [],
                duration=22.4,
                modo_encuadre_default="llenar",
                root_dir=root,
                sin_pie_escenas=True,
                words=words_7,
                script_text=script_6_blocks,
            )
            self.assertTrue(all(s["sincronizacion"] == "bloque_guion" for s in scenes_blk))
            self.assertIn("¿Sabías esto?", scenes_blk[0]["frase"])
            self.assertIn("nadie escucha", scenes_blk[0]["frase"])
            self.assertAlmostEqual(scenes_blk[0]["end"], 3.0, places=2)

            # 3) Más frases (7) que imágenes (5) -> agrupación balanceada respetando frases completas
            scenes_grp = build_voice_scenes(
                imgs[:5],
                [],
                duration=22.4,
                root_dir=root,
                words=words_7,
            )
            self.assertEqual(len(scenes_grp), 5)
            self.assertTrue(all(s["sincronizacion"] == "frases_agrupadas" for s in scenes_grp))

            # 4) Menos frases (2 largas con comas) que imágenes (4) -> divide por cláusula/pausa, nunca a mitad de palabra
            words_2 = make_words(
                [
                    ("En Venus el cielo arde, pero un día tarda más que un año.", 0.0, 6.0),
                    ("En la Luna no hay viento, así que cada huella dura millones de años.", 6.5, 13.0),
                ]
            )
            scenes_cl = build_voice_scenes(
                imgs[:4],
                [],
                duration=13.5,
                root_dir=root,
                words=words_2,
            )
            self.assertEqual(len(scenes_cl), 4)
            self.assertTrue(all(s["sincronizacion"] == "clausula_pausa" for s in scenes_cl))
            self.assertTrue(scenes_cl[0]["frase"].endswith(","))
            self.assertTrue(scenes_cl[2]["frase"].endswith(","))

    def test_video_clips_override_images_strip_audio_never_freeze_and_crossfade(self) -> None:
        ffmpeg = get_ffmpeg_path()

        def make_mp4_with_audio(path: Path, dur: float, color: str = "0x1e3a8a") -> Path:
            path.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                [
                    ffmpeg,
                    "-hide_banner",
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    f"testsrc2=size=320x240:rate=30:duration={dur:.2f}",
                    "-f",
                    "lavfi",
                    "-i",
                    f"sine=frequency=440:duration={dur:.2f}",
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    "-c:a",
                    "aac",
                    "-shortest",
                    str(path),
                ],
                check=True,
                capture_output=True,
            )
            return path

        self.assertEqual(extract_scene_slot(Path("01.mp4")), 1)
        self.assertEqual(extract_scene_slot(Path("02_venus_orbita.mp4")), 2)
        self.assertEqual(extract_scene_slot(Path("escena_03.mp4")), 3)
        self.assertEqual(extract_scene_slot(Path("clip_4_luna.mp4")), 4)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            proj = root / "proyectos" / "espacio_clips"
            imgs_dir = proj / "imagenes"
            clips_dir = proj / "clips"
            imgs_dir.mkdir(parents=True)
            clips_dir.mkdir(parents=True)

            # 3 imágenes base + 2 clips .mp4 (uno reemplaza la escena 1 y otro la escena 3)
            img1 = imgs_dir / "01_venus.png"
            img2 = imgs_dir / "02_sol.png"
            img3 = imgs_dir / "03_luna.png"
            for p in (img1, img2, img3):
                p.write_bytes(MINIMAL_PNG)

            clip1 = make_mp4_with_audio(clips_dir / "01_venus.mp4", dur=1.2)
            clip3 = make_mp4_with_audio(clips_dir / "escena_03.mp4", dur=5.0)

            # 1) Descubrimiento mixto: clips reemplazan imágenes del mismo número de escena
            discovered = discover_scene_images(project_dir=proj, root_dir=root)
            self.assertEqual(len(discovered), 3)
            self.assertEqual(discovered[0], clip1.resolve())
            self.assertEqual(discovered[1], img2.resolve())
            self.assertEqual(discovered[2], clip3.resolve())

            # 2) Preparación de clips: sin audio, vertical 9:16 y 3 modos de ajuste sin congelarse
            out_pp = proj / "prep_pingpong.mp4"
            res_pp = prepare_scene_video_clip(clip1, out_pp, target_duration=3.2, width=180, height=320, fps=30)
            self.assertEqual(res_pp["ajuste"], "bucle_pingpong")
            self.assertTrue(res_pp["sin_audio"])
            self.assertGreaterEqual(res_pp["duracion_preparada"], 3.2)
            p_pp = probe_info(out_pp)
            self.assertIsNone(p_pp["audio"])
            self.assertEqual((p_pp["video"]["width"], p_pp["video"]["height"]), (180, 320))

            clip_mid = make_mp4_with_audio(proj / "mid.mp4", dur=3.5)
            res_slow = prepare_scene_video_clip(clip_mid, proj / "prep_slow.mp4", target_duration=4.0, width=180, height=320, fps=30)
            self.assertEqual(res_slow["ajuste"], "velocidad_suave")
            self.assertTrue(res_slow["sin_audio"])
            self.assertGreaterEqual(res_slow["duracion_preparada"], 4.0)

            res_trim = prepare_scene_video_clip(clip3, proj / "prep_trim.mp4", target_duration=2.5, width=180, height=320, fps=30)
            self.assertEqual(res_trim["ajuste"], "recorte")
            self.assertTrue(res_trim["sin_audio"])
            self.assertGreaterEqual(res_trim["duracion_preparada"], 2.5)

            # 3) guion.json + composición mixta: sin marcos, sin títulos, fundidos cruzados 0.4 s, video silenciado
            estilo = load_style("storytelling")
            tr_json = proj / "transcripcion.json"
            tr_json.write_text(
                json.dumps(
                    {
                        "duration": 9.0,
                        "segments": [
                            {"id": 1, "start": 0.0, "end": 2.8, "text": "Frase uno."},
                            {"id": 2, "start": 3.2, "end": 5.8, "text": "Frase dos."},
                            {"id": 3, "start": 6.2, "end": 8.8, "text": "Frase tres."},
                        ],
                        "words": [
                            {"word": "Frase", "start": 0.0, "end": 1.2},
                            {"word": "uno.", "start": 1.2, "end": 2.8},
                            {"word": "Frase", "start": 3.2, "end": 4.4},
                            {"word": "dos.", "start": 4.4, "end": 5.8},
                            {"word": "Frase", "start": 6.2, "end": 7.4},
                            {"word": "tres.", "start": 7.4, "end": 8.8},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            fake_audio = proj / "voz.mp3"
            fake_audio.write_bytes(b"ID3fake")
            guion_path = proj / "guion.json"
            build_guion_json(
                nombre_proyecto="espacio_clips",
                modo="voz",
                estilo=estilo,
                transcripcion_json=tr_json,
                cortes_json=None,
                video_fondo=None,
                audio_voz=fake_audio,
                guion_out=guion_path,
                imagenes_escenas=[str(clip1), str(img2), str(clip3)],
                modo_encuadre_escenas="llenar",
                sin_pie_escenas=True,
                sin_etiqueta_escenas=True,
                sin_titulos=True,
                crossfade_escenas=0.40,
            )
            guion_data = json.loads(guion_path.read_text(encoding="utf-8"))
            self.assertEqual([e["tipo_media"] for e in guion_data["escenas"]], ["video", "imagen", "video"])
            self.assertTrue(all(not t["activo"] for t in guion_data["titulos"]))
            self.assertTrue(all(tr["tipo"] == "crossfade" and tr["duracion"] == 0.4 for tr in guion_data["transiciones"]))

            # SFX discretos mapeados al crossfade suave
            sfx_evts = build_sfx_events(guion_data, estilo, duration=9.0)
            self.assertEqual(len(sfx_evts), 2)
            self.assertTrue(all(e["archivo"].endswith("transicion_suave.wav") for e in sfx_evts))
            self.assertLessEqual(estilo["audio"]["volumen_efectos_default"], 0.16)

            # Componer en baja resolución para test rápido
            estilo_small = json.loads(json.dumps(estilo))
            guion_data["resolucion"] = {"width": 180, "height": 320, "fps": 30}
            guion_path.write_text(json.dumps(guion_data, ensure_ascii=False, indent=2), encoding="utf-8")

            comp_dir = proj / "05_composicion"
            comp_meta = build_composition_html(guion_path, estilo_small, comp_dir)
            self.assertEqual(comp_meta["escenas_video"], 2)
            self.assertEqual(comp_meta["escenas_imagen"], 1)
            self.assertEqual(comp_meta["titulos_activos"], 0)

            html_out = (comp_dir / "index.html").read_text(encoding="utf-8")
            js_out = (comp_dir / "timeline.js").read_text(encoding="utf-8")
            self.assertIn("voz-bg-fullbleed", html_out)
            self.assertNotIn("voz-center-card", html_out)
            self.assertNotIn("voz-cap-window", html_out)
            self.assertNotIn("voz-scene-float-tag", html_out)
            self.assertNotIn("progress-track", html_out)
            self.assertIn('muted playsinline preload="auto"', html_out)
            self.assertNotIn('data-has-audio="true"', html_out)
            self.assertIn('"crossfade_in": 0.4', js_out)


class TestComposeIntegrationMejora2(unittest.TestCase):
    def test_compose_generates_camera_zoom_and_voice_scenes_markup(self) -> None:
        estilo = load_style("educativo")
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            tr_json = base / "transcripcion.json"
            tr_json.write_text(
                json.dumps(
                    {
                        "duration": 6.0,
                        "segments": [
                            {"id": 1, "start": 0.0, "end": 3.0, "text": "Primera frase demo."},
                            {"id": 2, "start": 3.0, "end": 6.0, "text": "Segunda frase demo."},
                        ],
                        "words": [
                            {"word": "Primera", "start": 0.0, "end": 0.8},
                            {"word": "frase", "start": 0.8, "end": 1.6},
                            {"word": "demo.", "start": 1.6, "end": 2.8},
                            {"word": "Segunda", "start": 3.0, "end": 3.8},
                            {"word": "frase", "start": 3.8, "end": 4.8},
                            {"word": "demo.", "start": 4.8, "end": 5.9},
                        ],
                    }
                ),
                encoding="utf-8",
            )

            # 1) Modo camara: ritmo_camara en guion.json + timeline.js
            fake_vid = base / "cam.mp4"
            fake_vid.write_bytes(b"fake-mp4")
            cortes_json = base / "cortes.json"
            cortes_json.write_text(
                json.dumps(
                    {
                        "cortes_aplicados": True,
                        "tiempo_ahorrado": 1.0,
                        "segmentos": [
                            {"id": 1, "new_start": 0.0, "new_end": 3.0},
                            {"id": 2, "new_start": 3.0, "new_end": 6.0},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            cam_guion = base / "cam_guion.json"
            g_cam = build_guion_json(
                nombre_proyecto="test_cam_zoom",
                modo="camara",
                estilo=estilo,
                transcripcion_json=tr_json,
                cortes_json=cortes_json,
                video_fondo=fake_vid,
                audio_voz=fake_vid,
                guion_out=cam_guion,
                zoom_cortes_activo=True,
                zoom_cortes_escala=1.08,
            )
            self.assertTrue(g_cam["ritmo_camara_activo"])

            cam_comp_dir = base / "cam_comp"
            cam_meta = build_composition_html(cam_guion, estilo, cam_comp_dir)
            self.assertTrue(cam_meta["ritmo_camara_activo"])
            cam_js = (cam_comp_dir / "timeline.js").read_text(encoding="utf-8")
            self.assertIn('"ritmoCamara"', cam_js)
            self.assertIn("1.08", cam_js)
            self.assertIn('document.getElementById("bg-video")', cam_js)

            # 2) Modo voz: escenas con capturas en guion.json + staging en media/escenas/
            fake_audio = base / "voz.mp3"
            fake_audio.write_bytes(b"ID3fake")
            cap1 = base / "01_codigo.png"
            cap2 = base / "02_ui.png"
            cap1.write_bytes(MINIMAL_PNG)
            cap2.write_bytes(MINIMAL_PNG)

            voz_guion = base / "voz_guion.json"
            g_voz = build_guion_json(
                nombre_proyecto="test_voz_escenas",
                modo="voz",
                estilo=estilo,
                transcripcion_json=tr_json,
                cortes_json=None,
                video_fondo=None,
                audio_voz=fake_audio,
                guion_out=voz_guion,
                imagenes_escenas=[str(cap1), str(cap2)],
                modo_encuadre_escenas="captura",
            )
            self.assertEqual(g_voz["escenas"], 2)

            voz_comp_dir = base / "voz_comp"
            voz_meta = build_composition_html(voz_guion, estilo, voz_comp_dir)
            self.assertEqual(voz_meta["escenas_activas"], 2)
            staged_files = list((voz_comp_dir / "media" / "escenas").glob("*.png"))
            self.assertEqual(len(staged_files), 2)
            voz_html = (voz_comp_dir / "index.html").read_text(encoding="utf-8")
            self.assertIn('id="voz-scene-0"', voz_html)
            self.assertIn('id="voz-scene-1"', voz_html)
            self.assertIn("voz-cap-window", voz_html)


if __name__ == "__main__":
    unittest.main()
