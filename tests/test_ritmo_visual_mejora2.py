"""Pruebas automatizadas para Mejora 2: zoom alternado en cortes (modo camara) y escenas con imágenes/capturas (modo voz)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR / "scripts"))

from componer import build_composition_html
from guion import build_guion_json
from proyecto import load_style
from ritmo_visual import (
    build_camera_zoom_plan,
    build_voice_scenes,
    discover_scene_images,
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
