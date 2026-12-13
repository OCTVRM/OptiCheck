## Resumen del cambio
Explica brevemente qué se agregó o corrigió y por qué.

## Verificación realizada
- [ ] `python -m compileall -q main.py opticheck tests` sin errores
- [ ] `python -m unittest discover -s tests -v` aprobado
- [ ] Los cambios que modifican Registro/servicios crean respaldo previo en `backups/` y son reversibles
- [ ] No se incluyeron archivos personales (`backups/*.reg`, `logs/*.log`, `dist/`, `.venv/`)

