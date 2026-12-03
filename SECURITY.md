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

## Revisión de seguridad (v1.4.0)

| Riesgo | Control implementado | Verificado por |
|---|---|---|
| Fuga de datos de EPM a internet | App solo en `127.0.0.1`, sin telemetría (`.streamlit/config.toml`); sin CDN ni fuentes remotas | Configuración + prueba `test_hero_es_original_y_offline` |
| Datos en GitHub | `.gitignore`, gancho de pre-commit y paso de CI que bloquean CSV/ZIP/XLSX | `test_ningun_dato_versionado` |
| Archivo malicioso subido a la app | Lista blanca de nombres (nunca se usa la ruta del navegador), máximo 50 MB, validación de encabezado | `test_guardar_archivos_*` (incluye `../../evil.csv`) |
| Ejecución de código desde las facturas | `ast.literal_eval` (solo literales), límite de tamaño y estructura | `test_parser_no_ejecuta_codigo` |
| Inyección HTML/CSS (XSS) | Todo texto se escapa; colores validados `#RRGGBB`; CSP estricta en fichas; ficha embebida en iframe aislado | `test_colores_invalidos_no_se_inyectan` |
| Rutas manipuladas en fichas | Identificadores de hogar validados con `[A-Za-z0-9_-]` | `_id_seguro`, `ficha_html` |
| Peticiones de otros sitios (CSRF) | `enableXsrfProtection = true` | Configuración |
| Secretos en el repositorio | No se necesitan credenciales; gitleaks en todo el historial | CI |
| Dependencias vulnerables | Versiones acotadas + `pip-audit` en CI | CI |

### Riesgos residuales (para producción en EPM)

1. **Sin autenticación:** es una app de escritorio de un solo usuario. Para desplegarla en un servidor se requiere SSO corporativo (Azure AD), HTTPS y roles.
2. **Datos en reposo sin cifrar** en `data/raw/`: usar el cifrado del disco (BitLocker) y borrar los CSV al terminar el Hackatón.
3. **Dependencias con rangos de versión:** en producción, congelar versiones exactas con hashes (`pip-compile --generate-hashes`).
4. Los mensajes de error se muestran completos al usuario (útil para depurar en local; en un servidor deben ir solo al log).
