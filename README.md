# Estudio Reals — Motor de Video

Motor local de creación de Reels y videos verticales (1080×1920, 9:16) armado con:

1. **HyperFrames** (`hyperframes`) — Composiciones HTML/CSS/GSAP renderizadas a MP4 frame a frame.
2. **FFmpeg** (`ffmpeg` / `ffprobe`) — Edición, recorte 9:16, extracción de audio, mezcla con música y quemado de subtítulos.
3. **Whisper** (`faster-whisper`) — Transcripción local con timestamps a nivel de palabra (`.srt`, `.txt`, `.json`).
4. **Edge TTS** (`edge-tts`) — Voces neuronales en español/inglés gratis con `.mp3` + marcas de tiempo.

## Estructura de carpetas

- `videos-en-bruto/` — Tus clips originales sin editar.
- `referencias y estilos/` — Referencias visuales, paletas y estilos.
- `exportados/` — Videos finales renderizados listos para publicar.
- `index.html` — Plantilla base de HyperFrames en formato 9:16 (1080×1920).
- `scripts/` — Scripts del motor (`tts.py`, `transcribe.py`, `media.py`, `pipeline.py`).
- `assets/` — Audios generados y subtítulos intermedios.

## Comandos rápidos

### 1. Edge TTS (generar voz en off)
```powershell
# Listar voces en español
uv run python scripts/tts.py --list-voices es

# Generar audio desde texto
uv run python scripts/tts.py --text "Hola, este es mi nuevo motor de video." --out assets/audio/voz.mp3
```

### 2. Whisper (transcribir audio o video)
```powershell
uv run python scripts/transcribe.py assets/audio/voz.mp3 --model small --language es
# O transcribir un video en bruto:
uv run python scripts/transcribe.py videos-en-bruto/mi_clip.mp4 --model small --language es
```

### 3. FFmpeg (procesar video/audio)
```powershell
# Ver información técnica de un archivo
uv run python scripts/media.py info videos-en-bruto/mi_clip.mp4

# Convertir a vertical 1080x1920 (9:16)
uv run python scripts/media.py to-vertical videos-en-bruto/mi_clip.mp4 assets/clip_9x16.mp4

# Mezclar video + voz (+ música opcional)
uv run python scripts/media.py mux assets/render.mp4 assets/audio/voz.mp3 exportados/reel.mp4
```

### 4. HyperFrames (previsualizar y renderizar composiciones)
```powershell
# Abrir vista previa en vivo en el navegador
npm run preview

# Validar la composición
npm run check

# Renderizar a MP4
npm run render
```

### 5. Pipeline completo (las 4 herramientas juntas)
```powershell
uv run python scripts/pipeline.py --text "Bienvenido a Estudio Reals. Este video fue creado automáticamente." --name demo_reel --burn-subs
```
