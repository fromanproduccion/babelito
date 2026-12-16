# Babelito 🎬🇪🇸

**Subtítulos en tiempo real en español para VLC Player**, al estilo del traductor automático de YouTube.

Babelito escucha el audio del video que estás viendo en VLC, lo transcribe localmente en tu PC usando **Whisper (`faster-whisper`)** sin API keys ni costos, lo traduce al **español** en tiempo real y lo muestra en un **overlay flotante estilo YouTube** sobre VLC — además de guardar automáticamente un archivo `.es.babelito.srt` junto al video.

---

## 🌍 Idiomas soportados

| Idioma origen | Código | Traducción |
|---|---|---|
| **Automático** (detección inteligente) | `auto` | → Español (`es`) |
| **Inglés** | `en` | → Español (`es`) |
| **Alemán** | `de` | → Español (`es`) |
| **Chino** | `zh` | → Español (`es`) |
| **Japonés** | `ja` | → Español (`es`) |
| **Francés** | `fr` | → Español (`es`) |

---

## ✨ Características principales

- **Extensión nativa para VLC (`Ver → Babelito`)**: elegí el idioma del video, el tamaño del modelo Whisper y controlá inicio, sincronización y parada sin salir de VLC.
- **Procesamiento por adelantado (Lookahead)**: analiza bloques de audio unos segundos antes de donde estás viendo, logrando subtítulos sincronizados con latencia mínima.
- **Sin instalar `ffmpeg` por separado**: usa `PyAV` con librerías FFmpeg integradas para leer `.mp4`, `.mkv`, `.avi`, `.webm`, `.mov` y streams.
- **Overlay estilo YouTube**: fondo oscuro limpio, texto blanco con tildes y `ñ` perfectas, arrastrable a cualquier posición, ajuste rápido de fuente (`A-` / `A+`), ajuste fino de sincronización (`-1s` / `+1s`) y modo **bilingüe** (`ES+Orig`).
- **Guardado automático en `.srt`**: genera `<tu_video>.es.babelito.srt` al lado del archivo para que puedas reutilizar los subtítulos cuando quieras.
- **100% gratuito y sin API keys**: transcripción local en tu CPU o GPU NVIDIA (CUDA automático) + traducción gratuita al español.

---

## 🚀 Instalación rápida en Windows (sin Python)

1. Descargá **`Babelito-Setup.exe`** desde la sección de [**Releases**](https://github.com/fromanproduccion/babelito/releases/latest).
2. Hacé doble clic en **`Babelito-Setup.exe`**:
   - Instala el motor `Babelito.exe` (todo incluido, **no necesitás instalar Python ni `ffmpeg`**).
   - Copia automáticamente la extensión `babelito.lua` dentro de VLC Player.
3. Abrí cualquier video en **VLC Player** → **`Ver` → `Babelito`** → **`▶ Iniciar subtítulos`** (la extensión arranca el motor automáticamente).

---

### Instalación desde código fuente (opcional, para desarrolladores)

### Requisitos previos
- [VLC Media Player](https://www.videolan.org/vlc/) (versión 3.x)
- [Python 3.9 o superior](https://www.python.org/downloads/) *(marcar "Add Python to PATH" al instalar)*

### Pasos
1. Cloná o descargá este repositorio:
   ```powershell
   git clone https://github.com/fromanproduccion/babelito.git
   cd babelito
   ```
2. Hacé doble clic en **`install_windows.bat`** (crea el entorno virtual, instala las dependencias y copia `babelito.lua` a tu carpeta de extensiones de VLC).

### Instalación manual (Windows / macOS / Linux)
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -e .
python -m babelito --install-vlc
```

---

## ▶️ Cómo usar Babelito

1. Ejecutá **`start_babelito.bat`** (o `python -m babelito` en terminal). Aparecerá el overlay flotante de Babelito.
2. Abrí cualquier video sin subtítulos en **VLC Player**.
3. En el menú superior de VLC andá a: **`Ver` → `Babelito`**.
4. Elegí el idioma del video (o dejalo en **Automático**) y hacé clic en **`▶ Iniciar subtítulos`**.
5. ¡Listo! La primera vez que uses un modelo Whisper (por defecto `small`), se descargará automáticamente y a partir de ahí funcionará localmente.

### Consejos de sincronización
- Al pausar o reanudar en VLC, Babelito se sincroniza automáticamente.
- Si adelantás o retrocedés manualmente en la barra de tiempo de VLC, hacé clic en **`⟳ Sincronizar ahora`** en la ventana de Babelito (o ajustá ±1s desde el overlay).
- **Opcional (sincronización automática al adelantar/retroceder)**: si activás la interfaz Web de VLC (`Herramientas → Preferencias → Todo → Interfaz → Interfaces principales → Web` y configurás una contraseña en `Lua → Lua HTTP`), podés iniciar Babelito así:
  ```powershell
  start_babelito.bat --vlc-http http://127.0.0.1:8080 --vlc-password TU_CONTRASEÑA
  ```

---

## ⚙️ Opciones de línea de comandos

```text
python -m babelito [opciones]

  --install-vlc          Instala babelito.lua en la carpeta de extensiones de VLC
  --model {tiny,base,small,medium,large-v3-turbo}
                         Modelo Whisper (por defecto: small)
  --language {auto,en,de,zh,ja,fr}
                         Idioma origen por defecto
  --bilingual            Muestra el subtítulo en español y el texto original debajo
  --font-size N          Tamaño inicial de letra del overlay (por defecto: 24)
  --no-overlay           Ejecuta solo el servidor local sin ventana flotante
  --vlc-http URL         URL de la interfaz Web de VLC para auto-sync continuo
  --vlc-password PASS    Contraseña de la interfaz Web de VLC
  --port PORT            Puerto del servidor local (por defecto: 8765)
```

---

## 🏗️ Arquitectura

```text
┌────────────────────────────┐      HTTP local (127.0.0.1:8765)      ┌──────────────────────────────┐
│  VLC Player                │ ────────────────────────────────────► │  Babelito Engine (Python)    │
│  vlc_extension/babelito.lua│   /api/start, /api/sync, /api/stop    │  • PyAV (audio lookahead)    │
└────────────────────────────┘                                       │  • faster-whisper (ASR)      │
                                                                     │  • SpanishTranslator (→ es)  │
                                                                     │  • SRT Writer (.babelito.srt)│
                                                                     └──────────────┬───────────────┘
                                                                                    │
                                                                                    ▼
                                                                     ┌──────────────────────────────┐
                                                                     │  Overlay estilo YouTube      │
                                                                     │  (tkinter transparente)      │
                                                                     └──────────────────────────────┘
```

---

## 🧪 Pruebas

```bash
pip install -e ".[dev]"
pytest
```

## 📄 Licencia

MIT © [fromanproduccion](https://github.com/fromanproduccion)
