# Licencias y fuentes de audio (`assets/musica/` y `assets/sfx/`)

Todo el material incluido en `assets/musica/` y `assets/sfx/` cuenta con **licencia abierta y explícita que permite uso comercial, monetización y publicación en redes sociales** (TikTok, Instagram Reels, YouTube Shorts, etc.).

---

## 1. Música por estilo (`assets/musica/`)

Todas las pistas musicales provienen del catálogo oficial de **Kevin MacLeod (Incompetech)** bajo licencia **Creative Commons Attribution 4.0 International (CC BY 4.0)**.

- **Licencia oficial:** [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
- **Permisos confirmados:** Uso comercial, monetización, distribución en redes sociales y adaptación (recorte, loop y normalización de volumen) manteniendo la atribución al autor.
- **Adaptación aplicada en este repositorio:** Cada pista oficial en MP3 fue recortada a un fragmento limpio de 90 s (48 kHz estéreo, 128 kbps) con fade-in/out sutil y normalizada a `-18.0 LUFS` (`TP=-2.0 dBTP`) para mantener volumen homogéneo entre estilos y permitir looping continuo con FFmpeg.

| Archivo en el proyecto | Estilo | Obra original | Autor | ISRC | Fuente oficial | Licencia | Uso comercial y redes |
|---|---|---|---|---|---|---|---|
| `assets/musica/educativo.mp3` | `educativo` | *Inspired* | Kevin MacLeod (`incompetech.com`) | `USUAN1600022` | [Ficha oficial](https://incompetech.com/music/royalty-free/index.php?isrc=USUAN1600022) · [MP3 original](https://incompetech.com/music/royalty-free/mp3-royaltyfree/Inspired.mp3) | **CC BY 4.0** | Sí (con atribución) |
| `assets/musica/noticia.mp3` | `noticia` | *Tech Live* | Kevin MacLeod (`incompetech.com`) | `USUAN1700051` | [Ficha oficial](https://incompetech.com/music/royalty-free/index.php?isrc=USUAN1700051) · [MP3 original](https://incompetech.com/music/royalty-free/mp3-royaltyfree/Tech%20Live.mp3) | **CC BY 4.0** | Sí (con atribución) |
| `assets/musica/storytelling.mp3` | `storytelling` | *Beauty Flow* | Kevin MacLeod (`incompetech.com`) | `USUAN1900019` | [Ficha oficial](https://incompetech.com/music/royalty-free/index.php?isrc=USUAN1900019) · [MP3 original](https://incompetech.com/music/royalty-free/mp3-royaltyfree/Beauty%20Flow.mp3) | **CC BY 4.0** | Sí (con atribución) |

### Texto de atribución listo para copiar en la descripción del video

- **Estilo `educativo`:**
  > Música: "Inspired" — Kevin MacLeod (incompetech.com). Licencia Creative Commons: By Attribution 4.0 License (https://creativecommons.org/licenses/by/4.0/).
- **Estilo `noticia`:**
  > Música: "Tech Live" — Kevin MacLeod (incompetech.com). Licencia Creative Commons: By Attribution 4.0 License (https://creativecommons.org/licenses/by/4.0/).
- **Estilo `storytelling`:**
  > Música: "Beauty Flow" — Kevin MacLeod (incompetech.com). Licencia Creative Commons: By Attribution 4.0 License (https://creativecommons.org/licenses/by/4.0/).

---

## 2. Efectos de sonido suaves (`assets/sfx/`)

Todos los efectos provienen del paquete **Interface Sounds (1.0)** creado por **Kenney (`www.kenney.nl`)** bajo licencia **Creative Commons Zero v1.0 Universal (CC0 1.0 — Dominio Público)**.

- **Licencia oficial:** [CC0 1.0 Universal](https://creativecommons.org/publicdomain/zero/1.0/)
- **Página oficial del paquete:** [kenney.nl/assets/interface-sounds](https://kenney.nl/assets/interface-sounds)
- **Repositorio de descarga verificado (con `LICENSE.txt` original):** [github.com/Calinou/kenney-interface-sounds](https://github.com/Calinou/kenney-interface-sounds)
- **Permisos confirmados:** Uso personal, educativo, comercial y en redes sociales sin restricciones y sin atribución obligatoria (se acredita igualmente por transparencia).
- **Adaptación aplicada en este repositorio:** Conversión a WAV 48 kHz estéreo 16-bit con filtro paso-bajo suave (`6.5–7.5 kHz`), atenuación de `-4` a `-5 dB` y micro-fades de entrada/salida para sonar sutiles y no competir con la voz.

| Archivo en el proyecto | Uso en el pipeline | Archivo original (Kenney) | Autor | Licencia | Uso comercial y redes |
|---|---|---|---|---|---|
| `assets/sfx/titulo_pop.wav` | Aparición de títulos (`gancho` / `capitulo`) | `drop_002.wav` | Kenney (`www.kenney.nl`) | **CC0 1.0** | Sí (sin atribución obligatoria) |
| `assets/sfx/transicion_suave.wav` | Transición `blur-in` y fallback general | `open_003.wav` | Kenney (`www.kenney.nl`) | **CC0 1.0** | Sí (sin atribución obligatoria) |
| `assets/sfx/transicion_whip.wav` | Transición `whip-pan-cut` (estilo `noticia`) | `close_003.wav` | Kenney (`www.kenney.nl`) | **CC0 1.0** | Sí (sin atribución obligatoria) |
| `assets/sfx/transicion_zoom.wav` | Transición `zoom-through-transition` (estilo `storytelling`) | `open_004.wav` | Kenney (`www.kenney.nl`) | **CC0 1.0** | Sí (sin atribución obligatoria) |
| `assets/sfx/cierre_cta.wav` | Tarjeta de cierre (`cta-close`, si está activa) | `confirmation_001.wav` | Kenney (`www.kenney.nl`) | **CC0 1.0** | Sí (sin atribución obligatoria) |
