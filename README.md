# Real Audio Restore

Aplicación de escritorio **local** para **macOS (Apple Silicon)** y **Windows (PC con GPU NVIDIA)** pensada para restaurar grabaciones de aire o en vivo reconstruyendo lo que el micrófono perdió, con opción de **ACE-Step 1.5 manteniendo la interpretación real**.

---

## Arquitectura por fases

| Fase | Estado | Contenido |
| :--- | :---: | :--- |
| **Fase 1 · Núcleo** | Listo | UI **PySide6**, `DeviceProfile` (`CUDA` / `MPS` / `CPU`), caché por etapas (`manifest.json`), diagnóstico automático (clipping, ancho de banda, reverb), worker aislado de separación (**BS-RoFormer + Dereverb**, con modo *DSP preview* sin pesos GPU), reproductor **A/B**, forma de onda con selección de tramo y mixer de stems. |
| **Fase 2 · Restauración Fiel** | Próximo | Worker **SonicMaster** (por ventanas de 30 s con *crossfade* y prompt editable), **Apollo** (reparación *lossy*) y **UniverSR / AudioSR** (extensión a 48 kHz). |
| **Fase 3 · ACE-Step 1.5** | Próximo | **Repaint quirúrgico** sobre el tramo seleccionado en la onda y **capa paralela sincronizada (Cover)** con deslizador `Real ↔ ACE-Step`. |
| **Fase 4 · Instaladores** | Próximo | Builds automáticos para macOS `.dmg` (Apple Silicon) y Windows `Setup.exe` (CUDA). |

---

## ☁️ Probar online (Google Colab con GPU NVIDIA)

Si querés probar la app desde el navegador usando una GPU en la nube (sin depender de tu Mac o PC), abrí el notebook oficial con **Gradio**:

[![Abrir en Google Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/fromanproduccion/real-audio-restore/blob/main/notebooks/Real_Audio_Restore_Colab.ipynb)

* Incluye instalación opcional de **BS-RoFormer GPU** (`audio-separator[gpu]`), diagnóstico automático, mezcla de stems y enlace público temporal (`--share`).
* También podés correr la versión web localmente: `pip install -e ".[web]"` y luego `real-audio-restore-web`.

---

## 📦 Instaladores de fácil uso (macOS y Windows)

Los instaladores se compilan automáticamente con **GitHub Actions** (`.github/workflows/build-installers.yml`) y se publican en la sección **Releases** del repositorio (sin necesidad de instalar Python):

* **macOS Apple Silicon (M1/M2/M3/M4):**
  * `RealAudioRestore-macOS-arm64.pkg` (instalador nativo con doble clic)
  * `RealAudioRestore-macOS-arm64.dmg` (arrastrar a `Applications`)
* **macOS Intel:**
  * `RealAudioRestore-macOS-x86_64.pkg`
  * `RealAudioRestore-macOS-x86_64.dmg`
* **Windows 10/11:**
  * `RealAudioRestore-Setup.exe` (asistente en español, no requiere permisos de administrador)
  * `RealAudioRestore-Windows-Portable.zip` (descomprimir y abrir)

> **Nota para macOS:** si usás el `.dmg` y Gatekeeper muestra aviso de desarrollador no verificado la primera vez, hacé clic derecho en `Real Audio Restore.app` → **Abrir**, o ejecutá en Terminal:
> ```bash
> xattr -cr "/Applications/Real Audio Restore.app"
> ```

---

## Instalación local (desarrollo)

```bash
python3 -m venv .venv
source .venv/bin/activate   # En Windows: .venv\Scripts\activate
pip install -e ".[dev]"
real-audio-restore
```

### Extras opcionales

* **Lectura de MP3 / M4A / MP4:** `pip install -e ".[media]"` (o tener `ffmpeg` en el `PATH`).
* **Separación real con BS-RoFormer:** `pip install -e ".[separation]"`
* **Letras automáticas (para ACE-Step 1.5 en Fase 3):** `pip install -e ".[lyrics]"`

> En ausencia de `audio-separator`, el worker de Fase 1 usa automáticamente un modo `dsp-preview` (M/S + bandas FFT) para validar toda la interfaz, el guardado de stems en caché y el comparador A/B sin descargar gigabytes de modelos.

---

## Estructura

```text
real_audio_restore/
├── main.py                  # Entrada PySide6
├── core/
│   ├── device.py            # DeviceProfile (CUDA / MPS / CPU)
│   ├── audio_io.py          # WAV PCM + fallback ffmpeg/soundfile + picos
│   ├── audio_analysis.py    # Diagnóstico + prompt sugerido para SonicMaster
│   ├── model_manager.py     # Catálogo de modelos (Fases 1–3)
│   ├── project.py           # Caché persistente y manifest.json
│   └── pipeline.py          # Orquestador de workers en subprocesos
├── workers/
│   ├── protocol.py          # Eventos JSON-lines worker -> UI
│   └── separate_worker.py   # BS-RoFormer + Dereverb (con preview DSP)
└── ui/
    ├── theme.py             # Tema oscuro de estudio
    ├── waveform_view.py     # Forma de onda + selección de tramo (Repaint)
    ├── ab_player.py         # Reproductor A / B sincronizado
    ├── stem_mixer.py        # Mixer de stems + slider ACE-Step 1.5
    └── main_window.py       # Ventana principal y pestaña de modelos
```

---

## Pruebas

```bash
pytest
```
