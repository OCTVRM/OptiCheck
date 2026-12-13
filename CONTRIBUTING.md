# Guía de Contribución — OptiCheck

¡Gracias por tu interés en mejorar **OptiCheck**! Este proyecto prioriza la **seguridad, claridad y reversibilidad** en sistemas Windows 10/11.

## Principios del proyecto

1. **Nunca aplicar cambios destructivos o irreversibles**: toda modificación del Registro o de servicios debe respaldarse previamente en `backups/` (`.reg` + manifiesto `.json`).
2. **Diagnóstico primero, acción después**: no proponer optimizaciones genéricas a ciegas; cada recomendación debe justificarse con datos reales detectados del hardware o del sistema.
3. **Respetar ajustes cerrados de terceros**: si una opción pertenece al panel cerrado de GPU (como AMD Software: Adrenalin Edition), orientar al usuario paso a paso en lugar de forzar claves internas no documentadas.
4. **Interfaz siempre fluida**: toda operación de diagnóstico, respaldo, limpieza o comando de sistema (`DISM`, `sfc`) debe ejecutarse de forma asíncrona (`QThread`).

## Flujo de desarrollo

1. Crea un entorno virtual con Python 3.12+:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
2. Crea una rama descriptiva:
   ```powershell
   git checkout -b feat/mi-mejora
   ```
3. Ejecuta pruebas y verificación de sintaxis antes de abrir un Pull Request:
   ```powershell
   python -m compileall -q main.py opticheck tests
   python -m unittest discover -s tests -v
   ```
4. No subas archivos generados localmente (`dist/`, `build/`, `.venv/`, `backups/*.reg`, `logs/*.log`).

