# OptiCheck

![Windows 10/11](https://img.shields.io/badge/Windows-10%20%2F%2011-0078D6?logo=windows&logoColor=white)
![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)
![PySide6](https://img.shields.io/badge/UI-PySide6-41CD52?logo=qt&logoColor=white)
![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)

Aplicación de escritorio moderna, modular y reversible para **Windows 10/11** que primero **detecta automáticamente el hardware real, las pantallas, la configuración de GPU/AMD y el estado del sistema**, genera un **diagnóstico con recomendaciones personalizadas por prioridad**, y luego permite ejecutar **mantención segura y restauración de nitidez de fuentes sin formatear el equipo**.

---

## Flujo principal: `Escanear -> Diagnosticar -> Recomendar -> Aplicar (con respaldo)`

### Fase 1 — Detección automática de hardware, pantallas y sistema
- **CPU y Energía**: modelo exacto, núcleos físicos/hilos y plan de energía activo (`powercfg`).
- **GPU, Monitores y Señal de Video**: fabricante, versión de driver, VRAM real de 64 bits (`HardwareInformation.qwMemorySize`), resolución activa vs. nativa, frecuencia actual/máxima (Hz), profundidad de color por canal (`8/10/12 bpc`), formato de píxeles (`RGB` vs. `YCbCr 4:4:4 / 4:2:2 / 4:2:0`), estado HDR y porcentaje de escalado DPI por cada monitor mediante Win32 `QueryDisplayConfig` y `GetDpiForMonitor`.
- **Chequeo GPU AMD / Adrenalin**: detección de GPU AMD Radeon, servicios y lectura segura de claves del controlador, más una guía clara paso a paso para los ajustes que residen exclusivamente en la interfaz cerrada de **AMD Software: Adrenalin Edition** (*Formato de píxeles RGB 4:4:4 Completo*, *Radeon Super Resolution*, *Nitidez de imagen / RIS* y *Escalado de GPU*).
- **Memoria RAM**: capacidad total, número de módulos, tipo (`DDR4`/`DDR5`) y alertas cuando opera a velocidad base JEDEC por debajo del perfil XMP/EXPO.
- **Almacenamiento**: tipo de unidad (`NVMe`/`SSD`/`HDD`), salud básica (`MSFT_PhysicalDisk`) y espacio libre por partición.
- **Sistema, Fuentes y Servicios**: edición y compilación real de Windows 10/11, parámetros de ClearType en vivo y en Registro (`FontSmoothing`, `FontSmoothingType`, `FontSmoothingGamma`, `FontSmoothingOrientation`, `Avalon.Graphics`), `VisualFXSetting`, overrides de compatibilidad DPI en aplicaciones comunes (incluyendo `Discord.exe`), estado de `FontCache` y servicios esenciales alterados por optimizadores previos.

### Fase 2 — Motor de Recomendaciones Inteligentes
- Clasifica los hallazgos en **`Alta`**, **`Media`** e **`Informativa`**, indicando nivel de riesgo y la justificación específica según tu hardware y monitores.
- En equipos capaces (CPU multinúcleo, 16+ GB RAM, GPU dedicada, SSD/NVMe), prioriza la fidelidad visual y estabilidad sobre recortes agresivos.
- Distingue claramente entre acciones **`Seleccionable`** (automáticas y reversibles) y **`Guía manual / Solo lectura`**.

### Fase 3 — Ejecución Segura y Reversible
- **Respaldo obligatorio automático**: antes de aplicar cualquier cambio, exporta un archivo `.reg` consolidado (UTF-16) con marca de tiempo y manifiesto `.json` en `backups/`, e intenta crear un **Punto de Restauración de Windows**.
- **Control granular**: selección por checkbox, diálogo de **Vista previa de cambios** y botón **"Revertir cambios"** para restaurar registro, plan de energía y servicios en un clic.
- **Permisos UAC limpios** bajo demanda y **log detallado** en pantalla y en `logs/`.

---

## Pestañas de la interfaz

1. **Diagnóstico y Recomendaciones**: tarjetas resumen de hardware/GPU/pantallas, plan de acción priorizado, vista previa y aplicación granular con respaldo previo.
2. **Nitidez de Fuentes y Pantalla**: estado completo de ClearType y `Avalon.Graphics`, tabla de monitores (resolución nativa, Hz, RGB/YCbCr, bpc, HDR, DPI%), overrides DPI (Discord y apps de escritorio), chequeo/guía de AMD Adrenalin, reconstrucción de caché de fuentes y accesos directos a `cttune.exe` y Configuración de pantalla.
3. **Mantención y Salud**: cálculo previo y limpieza segura de temporales/miniaturas (`%TEMP%`, `C:\Windows\Temp`, `thumbcache_*.db`), ejecución asíncrona de `DISM /Online /Cleanup-Image /RestoreHealth` y `sfc /scannow` con consola en vivo, selector de Plan de Energía y reinicio seguro de `explorer.exe`.
4. **Historial y Respaldos**: lista de respaldos `.reg`, botón **Revertir cambios**, creación de respaldo manual y visor de log completo.

---

## Estructura del proyecto

```text
OptiCheck/
├── main.py                              # Punto de entrada PySide6 (Per-Monitor HighDPI)
├── requirements.txt                     # Dependencias (PySide6, psutil, pywin32, WMI, pyinstaller)
├── build_exe.spec                       # Configuración PyInstaller (.exe sin consola)
├── build.ps1                            # Script automatizado para compilar a .exe
├── LICENSE                              # Licencia MIT
├── CONTRIBUTING.md                      # Guía de contribución
├── .github/
│   ├── workflows/ci.yml                 # Verificación automática en Windows (compileall + unittest)
│   ├── ISSUE_TEMPLATE/                  # Plantillas de reporte de bugs y mejoras
│   └── PULL_REQUEST_TEMPLATE.md
├── opticheck/
│   ├── models.py                        # Modelos tipados (SystemScanReport, Recommendation, BackupRecord)
│   ├── core/
│   │   ├── system_info.py               # CPU, RAM/XMP, almacenamiento, Windows, temporales y powercfg
│   │   ├── display_gpu.py               # GPU, DisplayConfig (nativa, Hz, bpc, RGB/YCbCr, HDR, DPI) y AMD
│   │   ├── fonts_and_services.py        # ClearType, VisualFX, Avalon.Graphics, overrides DPI, FontCache y servicios
│   │   ├── scanner.py                   # Orquestador Fase 1
│   │   └── recommender.py               # Motor de recomendaciones Fase 2
│   ├── actions/
│   │   ├── backup.py                    # Respaldo .reg consolidado, Punto de Restauración y reversión
│   │   ├── executors.py                 # Ejecutores seguros (ClearType, FontCache, DPI, temporales, DISM/SFC, etc.)
│   │   └── engine.py                    # Orquestador Fase 3
│   ├── utils/
│   │   ├── admin.py                     # Detección y elevación UAC limpia
│   │   ├── logger.py                    # Logging estructurado a archivo y señal hacia la UI
│   │   ├── paths.py                     # Resolución de rutas para script y PyInstaller
│   │   └── subprocess_runner.py         # Subprocesos ocultos, decodificación UTF-16LE y streaming
│   └── ui/
│       ├── styles.py                    # Tema oscuro estilo Windows 11 (QSS)
│       ├── workers.py                   # QThread workers asíncronos
│       ├── widgets.py                   # Tarjetas, ModernCheckBox y diálogo de vista previa
│       ├── main_window.py               # Ventana principal y cabecera UAC
│       └── tabs/
│           ├── diagnostics_tab.py
│           ├── fonts_display_tab.py
│           ├── maintenance_tab.py
│           └── history_tab.py
└── tests/
    └── test_opticheck_core.py           # Pruebas unitarias
```

---

## Instalación y ejecución desde código fuente (Windows 10/11)

Requisitos: **Windows 10/11** y **Python 3.12+**.

```powershell
# 1. Clonar el repositorio
git clone https://github.com/OCTVRM/OptiCheck.git
cd OptiCheck

# 2. Crear y activar entorno virtual
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 3. Instalar dependencias
pip install -r requirements.txt

# 4. Ejecutar OptiCheck
python main.py
```

> **Permisos de Administrador (UAC)**: OptiCheck puede iniciarse en modo estándar para diagnosticar el equipo y aplicar ajustes de usuario (`HKCU`). Para tareas a nivel sistema (`DISM`, `sfc /scannow`, reconstruir `FontCache`, restaurar servicios o crear Puntos de Restauración), utiliza el botón **"Reiniciar como Administrador"** en la barra superior.

---

## Compilar ejecutable `.exe` (PyInstaller)

### Opción rápida (script incluido)
```powershell
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

### Opción manual
```powershell
.\.venv\Scripts\Activate.ps1
pyinstaller --clean --noconfirm build_exe.spec
```

El ejecutable se genera en `dist\OptiCheck.exe`. Al ejecutarse, crea automáticamente las carpetas `backups\` y `logs\` en su mismo directorio.

---

## Pruebas unitarias

```powershell
python -m compileall -q main.py opticheck tests
python -m unittest discover -s tests -v
```

---

## Seguridad y reversibilidad

- Ninguna acción formatea el equipo ni elimina archivos personales.
- Todos los cambios de registro y configuración generan previamente un archivo `.reg` y manifiesto `.json` en `backups/`.
- Puedes revertir cualquier cambio desde la pestaña **4. Historial y Respaldos** con el botón **Revertir cambios**.

## Licencia

Distribuido bajo licencia **MIT**. Consulta [LICENSE](LICENSE) para más detalles.
