"""Pruebas automatizadas para la Fábrica de Reels 3D (plantillas reutilizables, gancho, portada y .txt completo)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR / "scripts"))

from fabrica_reels import (
    PLANTILLAS_DIR,
    TEXTURAS_DIR,
    assemble_3d_composition,
    build_publishing_txt,
    collect_plan_textures,
    load_template_catalog,
    prepare_reel_plan,
    render_approved_project,
)
from proyecto import load_style


class TestFabricaReels3D(unittest.TestCase):
    def test_catalogo_y_modulos_de_plantillas_existen(self) -> None:
        cat = load_template_catalog()
        plantillas = cat["plantillas"]
        expected = {
            "planeta_3d",
            "orbita_3d",
            "pulso_cosmico_3d",
            "superficie_y_astro_3d",
            "cielo_silueta_3d",
            "terminal_gancho_flujo",
            "terminal_mainframe_cintas",
            "terminal_codigo_vivo",
            "terminal_homenaje_tipografico",
            "terminal_red_nodos",
            "terminal_torre_legado",
            "terminal_cierre_cursor",
        }
        self.assertEqual(set(plantillas.keys()), expected)

        for name, meta in plantillas.items():
            mod_rel = meta["modulo"].lstrip("./")
            mod_path = PLANTILLAS_DIR / "motor" / mod_rel
            self.assertTrue(mod_path.is_file(), f"Falta módulo JS de plantilla '{name}': {mod_path}")
            # Todas las texturas por defecto deben existir y figurar en assets/LICENCIAS.md
            lic_text = (ROOT_DIR / "assets" / "LICENCIAS.md").read_text(encoding="utf-8")
            defaults = meta["defaults"]
            for tex_key in list(meta.get("texturas_requeridas", [])) + list(meta.get("texturas_opcionales", [])):
                tex_name = defaults.get(tex_key)
                if tex_name:
                    self.assertTrue((TEXTURAS_DIR / tex_name).is_file(), f"Falta textura {tex_name}")
                    self.assertIn(f"assets/texturas/{tex_name}", lic_text)

    def test_preparar_crea_guion_plan_fuentes_y_espera_aprobacion(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_projects = Path(tmp)
            res = prepare_reel_plan(
                tema="3 curiosidades de Marte",
                estilo_nombre="storytelling",
                proyectos_root=tmp_projects,
            )
            self.assertFalse(res["aprobado"])
            self.assertEqual(res["origen_datos"], "paquete_verificado")
            self.assertEqual(res["escenas"], 5)
            self.assertEqual(
                res["plantillas_usadas"],
                ["planeta_3d", "orbita_3d", "pulso_cosmico_3d", "superficie_y_astro_3d", "cielo_silueta_3d"],
            )
            self.assertIn("marte.jpg", res["texturas_usadas"])

            plan_path = Path(res["plan_escenas_json"])
            plan = json.loads(plan_path.read_text(encoding="utf-8"))
            self.assertTrue(Path(res["guion_entrada_txt"]).is_file())
            self.assertTrue(Path(res["plan_escenas_md"]).is_file())

            # Cada dato científico (escenas 1..4) trae entidad y URL oficial verificada
            for esc in plan["escenas"][:4]:
                self.assertTrue(esc["fuente"]["entidad"], f"Falta entidad fuente en {esc['id']}")
                self.assertTrue(esc["fuente"]["url"].startswith("https://"), f"Falta URL fuente en {esc['id']}")

            # Gancho mejorado configurado para el primer segundo
            self.assertTrue(plan["gancho"]["activo"])
            self.assertTrue(plan["gancho"]["frase_grande"])
            self.assertTrue(plan["escenas"][0]["params"]["impulso_inicial"])

            # Bloqueo estricto: no permite renderizar sin aprobación
            with self.assertRaises(PermissionError):
                render_approved_project(Path(res["proyecto"]), aprobar=False)

    def test_ensamble_3d_reutiliza_plantillas_y_genera_publicacion_completa(self) -> None:
        estilo = load_style("storytelling")
        catalog = load_template_catalog()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            res = prepare_reel_plan(
                tema="3 curiosidades de Marte",
                estilo_nombre="storytelling",
                proyectos_root=tmp_dir,
            )
            plan = json.loads(Path(res["plan_escenas_json"]).read_text(encoding="utf-8"))
            guion_mock = {
                "duracion": 25.0,
                "escenas": [
                    {"id": f"escena_{i + 1}", "start": i * 5.0, "end": (i + 1) * 5.0}
                    for i in range(5)
                ],
                "subtitulos": [
                    {
                        "id": 1,
                        "start": 0.0,
                        "end": 1.2,
                        "texto": "En Marte existe",
                        "palabras": [
                            {"word": "En", "start": 0.0, "end": 0.3, "destacado": False},
                            {"word": "Marte", "start": 0.3, "end": 0.8, "destacado": True},
                            {"word": "existe", "start": 0.8, "end": 1.2, "destacado": False},
                        ],
                    }
                ],
            }
            comp_dir = tmp_dir / "comp_marte"
            meta = assemble_3d_composition(plan=plan, guion_data=guion_mock, estilo=estilo, comp_dir=comp_dir)
            self.assertEqual(meta["escenas"], 5)
            self.assertIn("marte.jpg", meta["texturas_usadas"])
            self.assertTrue((comp_dir / "index.html").is_file())
            self.assertTrue((comp_dir / "config_reel_3d.json").is_file())
            self.assertTrue((comp_dir / "assets" / "marte.jpg").is_file())
            self.assertTrue((comp_dir / "lib" / "three.module.js").is_file())
            self.assertTrue((comp_dir / "motor" / "escenas" / "planeta_3d.js").is_file())

            html_text = (comp_dir / "index.html").read_text(encoding="utf-8")
            self.assertIn("hook-headline", html_text)
            self.assertIn('"id":"portada"', html_text)

            # Verificar .txt de publicación (descripción + hashtags + fuentes + créditos música y texturas)
            pub_txt = build_publishing_txt(
                plan=plan,
                bgm_path=ROOT_DIR / "assets" / "musica" / "storytelling.mp3",
                musica_origen="estilo",
                estilo=estilo,
                textures_used=collect_plan_textures(plan, catalog),
            )
            self.assertIn("#Marte", pub_txt)
            self.assertIn("Fuentes:", pub_txt)
            self.assertIn("https://science.nasa.gov/mars/facts/", pub_txt)
            self.assertIn("Beauty Flow", pub_txt)
            self.assertIn("Solar System Scope", pub_txt)
            self.assertIn("Marte", pub_txt)
            self.assertIn("https://creativecommons.org/licenses/by/4.0/", pub_txt)

    def test_estilo_terminal_retro_y_glosario_cobol(self) -> None:
        estilo = load_style("terminal_retro")
        self.assertEqual(estilo["nombre"], "terminal_retro")
        self.assertEqual(estilo["colores"]["fondo"], "#030805")

        glosario = json.loads((ROOT_DIR / "glosario.json").read_text(encoding="utf-8"))
        self.assertIn("COBOL", glosario["terminos"])
        self.assertEqual(glosario["reemplazos"].get("cobol"), "COBOL")


if __name__ == "__main__":
    unittest.main()
