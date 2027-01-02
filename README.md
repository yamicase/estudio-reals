# Estudio Reals — Motor de Video 9:16

Motor automatizado para convertir un video grabado a cámara o un guion de texto en un **Reel vertical listo para publicar (`1080×1920`, `30 fps`, `-14 LUFS`)** con un solo comando.

Combina 4 herramientas locales:
1. **HyperFrames** (`hyperframes`) — Composiciones HTML/CSS/GSAP reutilizando componentes de su catálogo oficial (`compositions/components/`), con validación automática (`hyperframes check`) y render determinista a MP4.
2. **FFmpeg / FFprobe** — Normalización a 9:16 30 fps, cortes frame-accurate de silencios y muletillas, ducking de música con `sidechaincompress` y masterización EBU R128 en 2 pasadas (`loudnorm` a `-14 LUFS`).
3. **Whisper (`faster-whisper`)** — Transcripción local en español (`language="es"`, `task="transcribe"`, nunca traduce), modelo **`small` como mínimo**, con tiempos exactos por palabra.
4. **Edge TTS (`edge-tts`)** — Voces neuronales en español (`es-PE-AlexNeural`, `es-PE-CamilaNeural`, etc.) para el modo `voz`.

---

## Uso rápido (1 solo comando)

### Modo `camara` (video tuyo en `videos-en-bruto/`)
Incluye automáticamente la **música licenciada del estilo** con ducking bajo tu voz y **efectos suaves** en transiciones y títulos:
```powershell
uv run scripts/pipeline.py --modo camara --entrada videos-en-bruto/mi_video.mp4 --estilo educativo
```

Para desactivar la música, los efectos o ambos:
```powershell
# Solo voz + efectos suaves (sin música)
uv run scripts/pipeline.py --modo camara --entrada videos-en-bruto/mi_video.mp4 --estilo educativo --sin-musica

# Voz + música del estilo (sin efectos en transiciones/títulos)
uv run scripts/pipeline.py --modo camara --entrada videos-en-bruto/mi_video.mp4 --estilo educativo --sin-efectos

# Solo voz limpia a -14 LUFS (sin música ni efectos)
uv run scripts/pipeline.py --modo camara --entrada videos-en-bruto/mi_video.mp4 --estilo educativo --sin-musica --sin-efectos
```

### Modo `voz` (guion en `.txt` o texto directo con Edge TTS)
```powershell
uv run scripts/pipeline.py --modo voz --entrada mi_guion.txt --estilo noticia
```

O pasando el texto directamente:
```powershell
uv run scripts/pipeline.py --modo voz --entrada "Tres trucos rápidos para editar tus reels en minutos." --nombre trucos_reels --estilo storytelling
```

---

## Pasos del pipeline (`scripts/pipeline.py`)

El flujo se divide en **7 pasos independientes**, guardando todos los archivos intermedios en `proyectos/<nombre>/` para que puedas repetir un solo paso sin rehacer los anteriores:

| # | Paso | Qué hace | Salida en `proyectos/<nombre>/` |
|---|---|---|---|
| 1 | `voz` | **Modo `voz`:** genera narración con Edge TTS y extrae WAV 16 kHz.<br>**Modo `camara`:** crea una copia de trabajo `1080×1920 @ 30fps` (sin tocar tu video original) y extrae WAV 16 kHz. | `01_voz/` |
| 2 | `transcribir` | Transcribe con `faster-whisper` en español (`small` mínimo, `task="transcribe"`), generando `.json`, `.srt` y `.txt` con tiempos por palabra. En modo `voz` alinea el **texto exacto del guion original** sobre los tiempos de Whisper; en modo `camara` aplica `glosario.json` e `initial_prompt`. | `02_transcripcion/` |
| 3 | `cortar` | **Solo modo `camara`:** elimina silencios mayores a `0.6 s` y muletillas en español con margen seguro (`0.10 s`), corta video+audio con micro-fades (`10 ms`) y recalcula todos los tiempos. | `03_cortes/` |
| 4 | `guion` | Genera `guion.json` editable con cortes, `ritmo_camara` (zoom alternado sutil en cortes de modo `camara`), `escenas` (imágenes y capturas en modo `voz`), subtítulos por palabra, destacados, títulos y transiciones. | `guion.json` |
| 5 | `componer` | Genera una composición autocontenida de HyperFrames (`index.html`, `styles.css`, `timeline.js`, `components/`, `media/`) reutilizando los componentes instalados del catálogo oficial. | `05_composicion/` |
| 6 | `render` | Ejecuta `hyperframes check` (lint, contraste WCAG, layout, craft, audio) y renderiza `1080×1920 @ 30fps`. | `05_composicion/render_raw.mp4` |
| 7 | `audio` | Aplica la **música licenciada del estilo** con EQ de bolsillo vocal y **ducking automático** (`sidechaincompress`) bajo la voz, suma **efectos suaves** (`assets/sfx/`) en transiciones y títulos activos, normaliza en 2 pasadas a **`-14 LUFS`** (`TP=-1.5 dBTP`), exporta a `exportados/<nombre>.mp4` **sin sobrescribir nunca** archivos existentes (`_2.mp4`, `_3.mp4`...) y, cuando lleva música, genera junto al video `exportados/<nombre>.txt` con el crédito listo para pegar en la descripción. | `06_audio/`, `exportados/<nombre>.mp4` y `exportados/<nombre>.txt` |

---

## Flujo recomendado: corregir `guion.json` a mano antes de renderizar

1. Ejecuta solo hasta el paso `guion`:
   ```powershell
   uv run scripts/pipeline.py --modo camara --entrada videos-en-bruto/mi_video.mp4 --estilo educativo --hasta guion
   ```
2. Abre `proyectos/mi_video/guion.json` y ajusta lo que quieras:
   - Corregir palabras de subtítulos o marcar/desmarcar `"destacado": true`.
   - Editar textos o tiempos de `"titulos"` (o activar `"cierre_cta": { "activo": true }` para montar el componente `cta-close`).
   - Cambiar `"transiciones"` o definir `"fuentes": { "musica_fondo": "ruta/cancion.mp3" }`.
   - Marca `"editado_manualmente": true` para proteger tus cambios (si luego vuelves a correr `--paso guion`, no se sobrescribirá salvo que pases `--forzar-guion`).
3. Renderiza y exporta retomando desde `componer`:
   ```powershell
   uv run scripts/pipeline.py --modo camara --entrada videos-en-bruto/mi_video.mp4 --estilo educativo --desde componer --musica auto
   ```

### Repetir un solo paso
```powershell
# Solo re-transcribir con un modelo Whisper más grande (medium)
uv run scripts/pipeline.py --modo camara --entrada videos-en-bruto/mi_video.mp4 --estilo educativo --paso transcribir --modelo-whisper medium

# Solo re-cortar con otro umbral de silencio
uv run scripts/pipeline.py --modo camara --entrada videos-en-bruto/mi_video.mp4 --estilo educativo --paso cortar --max-silencio 0.5 --margen-corte 0.12

# Solo cambiar la música / volumen y volver a exportar (crea <nombre>_2.mp4 sin pisar el anterior)
uv run scripts/pipeline.py --modo camara --entrada videos-en-bruto/mi_video.mp4 --estilo educativo --paso audio --musica ruta/otra_musica.mp3 --volumen-musica 0.22
```

---

## Estilos disponibles (`estilos/`)

Cada archivo JSON en `estilos/` define resolución, paleta, tipografía, componente de subtítulos, transiciones, voz por defecto y parámetros de ducking/LUFS:

| Estilo | Archivo | Música incluida (`CC BY 4.0`) | Subtítulos (catálogo) | Títulos / Transiciones (catálogo) | Voz por defecto |
|---|---|---|---|---|---|
| `educativo` | `estilos/educativo.json` | `assets/musica/educativo.mp3` (*Inspired*) | `caption-pill-karaoke` | `vox-annotate`, `blur-in`, `cta-close`, `vignette` | `es-PE-AlexNeural` (`+10%`) |
| `noticia` | `estilos/noticia.json` | `assets/musica/noticia.mp3` (*Tech Live*) | `caption-editorial-emphasis` | `badge-pop`, `blur-in`, `whip-pan-cut`, `cta-close`, `vignette` | `es-PE-AlexNeural` (`+13%`) |
| `storytelling` | `estilos/storytelling.json` | `assets/musica/storytelling.mp3` (*Beauty Flow*) | `caption-kinetic-slam` | `badge-pop`, `blur-in`, `zoom-through-transition`, `cta-close`, `vignette` | `es-PE-CamilaNeural` (`+12%`) |

> **Licencias y atribución:** Todas las pistas musicales (`CC BY 4.0`, Kevin MacLeod) y los efectos suaves (`CC0 1.0`, Kenney) permiten uso comercial y publicación en redes sociales. Consulta fuentes, enlaces y textos de atribución listos para copiar en [`assets/LICENCIAS.md`](assets/LICENCIAS.md).

Para crear un estilo nuevo, copia cualquiera de los 3 archivos en `estilos/mi_estilo.json`, edita sus colores/fuentes y úsalo con `--estilo mi_estilo`.

---

## Opciones principales de `scripts/pipeline.py`

| Bandera | Default | Descripción |
|---|---|---|
| `--modo` | *(obligatorio)* | `camara` o `voz`. |
| `--entrada` | *(obligatorio)* | Video en `videos-en-bruto/` (modo `camara`) o archivo `.txt` / texto directo (modo `voz`). |
| `--estilo` | `educativo` | Nombre del JSON dentro de `estilos/`. |
| `--nombre` | *(del archivo)* | Nombre de la carpeta en `proyectos/<nombre>/` y del archivo en `exportados/`. |
| `--voz` / `--velocidad` | *(del estilo)* | Voz Edge TTS y velocidad (ej. `es-PE-CamilaNeural`, `+12%`) en modo `voz`. |
| `--modelo-whisper` | `small` | Modelo Whisper en español: `small`, `medium`, `large-v2`, `large-v3`, `turbo`. |
| `--glosario` / `--sin-glosario` | `glosario.json` | Glosario adicional de términos técnicos y reemplazos (se combina con `glosario.json` raíz y `proyectos/<nombre>/glosario.json`). |
| `--initial-prompt` | `None` | Contexto adicional para `initial_prompt` de Whisper (modo `camara` y `voz`). |
| `--max-silencio` / `--margen-corte` | `0.6` / `0.10` | Umbral de silencio y margen de seguridad en segundos (modo `camara`). |
| `--paso` / `--desde` / `--hasta` | todos | Ejecuta un solo paso o un rango de pasos (`voz`, `transcribir`, `cortar`, `guion`, `componer`, `render`, `audio`). |
| `--forzar-guion` | `false` | Sobrescribe `guion.json` aunque `editado_manualmente` sea `true`. |
| `--zoom-cortes` / `--sin-zoom-cortes` | `1.08` | Escala del zoom alternado sutil (`1.00× ↔ 1.08×`) en los cortes de modo `camara` (o desactivarlo). |
| `--imagenes` / `--escenas` / `--encuadre-escenas` | `captura` | Carpeta o lista de imágenes y/o clips `.mp4` para `escenas` en modo `voz` (autodetecta `clips/`, `videos/`, `imagenes/` y `capturas/`; si un `.mp4` comparte número como `01.mp4` o `01_tema.mp4` con una imagen, la reemplaza automáticamente, sin audio, a pantalla completa y ajustado a la duración de la frase sin congelarse). Encuadre: `captura` o `llenar`. |
| `--pie-escenas` / `--sin-pie-escenas` / `--sin-etiqueta-escenas` | *(del nombre)* | Pie manual por escena (`"Pie 1\|Pie 2"`), `--sin-pie-escenas` para omitir pies (y etiquetas en `llenar`), o `--sin-etiqueta-escenas` para ocultar `"ESCENA 01"`. También editable en `guion.json`. |
| `--sin-titulos` / `--crossfade-escenas` | `false` / `0.40` | Desactiva las tarjetas de título superiores (acabado limpio sin marcos) y ajusta la duración del fundido cruzado entre escenas a pantalla completa (default `0.4 s`). |
| `--calidad` / `--workers` | `looks` / auto | Calidad de render HyperFrames (`draft`, `looks`, `delivery`, `standard`, `high`) y número de workers. |
| `--omitir-check` | `false` | Salta `hyperframes check` antes del render para iterar más rápido. |
| `--musica` / `--sin-musica` | *(música del estilo)* | Por defecto usa `assets/musica/<estilo>.mp3`. También acepta una ruta `.mp3`/`.wav`, `'estilo'`/`'auto'`, `'sintetica'` o `--sin-musica` para desactivar la música. |
| `--volumen-musica` / `--lufs` | *(del estilo)* / `-14.0` | Ganancia previa al ducking (default `0.22–0.25`) y loudness objetivo en LUFS. |
| `--sin-efectos` / `--sin-sfx` | `false` | Desactiva los efectos de sonido suaves en transiciones y títulos. |
| `--volumen-efectos` / `--volumen-sfx` | *(del estilo)* | Ganancia base de los efectos de sonido suaves (default `0.24`). |

---

## Estructura de carpetas

- `videos-en-bruto/` — Tus grabaciones originales (**el pipeline nunca las modifica ni borra**).
- `exportados/` — Reels finales exportados (**nunca sobrescribe archivos existentes**).
- `proyectos/<nombre>/` — Carpeta aislada por reel con todos sus intermedios y `guion.json` (ignorada en Git).
- `assets/musica/` y `assets/sfx/` — Librería curada de música por estilo y efectos suaves con licencias documentadas en `assets/LICENCIAS.md`.
- `assets/texturas/` — Texturas planetarias 2K (`CC BY 4.0`, Solar System Scope) documentadas en `assets/LICENCIAS.md`.
- `plantillas_3d/` — Fábrica de escenas 3D reutilizables y configurables (`planeta_3d`, `orbita_3d`, `pulso_cosmico_3d`, `superficie_y_astro_3d`, `cielo_silueta_3d`) sobre Three.js + HyperFrames.
- `estilos/` — Perfiles visuales y de audio (`educativo.json`, `noticia.json`, `storytelling.json`).

---

## Fábrica de Reels 3D (`scripts/fabrica_reels.py`)

Permite generar nuevos reels 3D reutilizando las 5 plantillas animadas, con **gancho rápido en el primer segundo** (impulso de cámara + frase principal grande), **portada PNG 1080×1920** y **`.txt` con descripción, hashtags, fuentes y créditos**:

```powershell
# 1. Preparar guion, plan de escenas 3D y fuentes verificadas (NO renderiza todavía)
uv run scripts/fabrica_reels.py preparar --tema "3 curiosidades de Marte" --estilo storytelling

# 2. Tras revisar proyectos/3_curiosidades_de_marte/plan_escenas.md y aprobarlo:
uv run scripts/fabrica_reels.py renderizar --proyecto proyectos/3_curiosidades_de_marte --aprobar

# Ver todas las plantillas 3D y sus parámetros configurables
uv run scripts/fabrica_reels.py plantillas
```
- `glosario.json` — Términos técnicos, `initial_prompt` y reemplazos para subtítulos en español (se puede complementar con `proyectos/<nombre>/glosario.json`).
- `tests/` — Pruebas automatizadas (`uv run python -m unittest discover -s tests -v`).
- `compositions/components/` — Componentes instalados del catálogo oficial de HyperFrames (`hyperframes.json` y `hyperframes.lock.json`).
- `scripts/` — Módulos del motor (`pipeline.py`, `proyecto.py`, `tts.py`, `transcribe.py`, `cortes.py`, `guion.py`, `componer.py`, `audio_mix.py`, `media.py`, `ffmpeg_utils.py`).
- `referencias y estilos/` — Videos de referencia para estilos visuales.

---

## Requisitos e instalación (Windows)

```powershell
# Dependencias Node (HyperFrames CLI + Chromium headless)
npm install
npm run browser:ensure

# Dependencias Python (aisladas con uv; usa --link-mode=copy si el repo está en OneDrive)
uv sync --link-mode=copy

# Verificar entorno HyperFrames y listar voces Edge TTS
npm run doctor
uv run scripts/tts.py --list-voices es
```

*(FFmpeg/FFprobe se detectan automáticamente desde `PATH` o WinGet `Gyan.FFmpeg` mediante `scripts/ffmpeg_utils.py`.)*
