# Seguridad y manejo de datos

## Principios

1. **Los datos reservados de EPM nunca salen del equipo local.**
   `data/` y `outputs/` están en `.gitignore`; un gancho de *pre-commit* y un
   paso de la CI bloquean cualquier `.csv`, `.zip`, `.parquet` o `.xlsx`.
2. **La CI no ve datos reales.** Las pruebas y el benchmark usan un generador
   sintético con el mismo esquema (`src/radiografia/sintetico.py`).
3. **El dashboard corre en `localhost`.** No hay servicios externos, APIs de
   terceros, telemetría ni CDN: Streamlit se lanza con
   `--browser.gatherUsageStats false` y `--server.address 127.0.0.1`.
4. **Entradas no confiables se tratan como tales.**
   - Los campos `concepts` y `platform_payments` se parsean con
     `ast.literal_eval` (solo literales, nunca ejecuta código), con límite de
     tamaño y validación de estructura y claves.
   - Se validan esquema, tipos, estados y relaciones entre archivos antes de
     modelar; un archivo mal formado falla con un error claro.
   - Las fichas HTML escapan todo texto (`html.escape`) y no cargan recursos
     externos (gráficos incrustados en base64).
5. **Cadena de suministro.** Dependencias mínimas con versiones acotadas;
   `pip-audit` en la CI; acciones de GitHub con permisos de solo lectura y
   `persist-credentials: false`; escaneo de secretos con `gitleaks`.
6. **Sin secretos en el código.** El proyecto no necesita credenciales.

## Privacidad

Los identificadores (H01…H22, C01…, F0001…) ya vienen anonimizados. Las
salidas solo contienen agregados por hogar anonimizado. Antes de publicar
cualquier salida, confirmar con la organización (términos, sección 13).

## Reportar una vulnerabilidad

Escribir al equipo por los canales oficiales del Hackatón.
