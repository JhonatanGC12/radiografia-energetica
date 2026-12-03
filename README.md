# ⚡ Radiografía Energética del Hogar

**Hackatón Innóvate Grupo EPM 2026 · Inteligencia energética del hogar**

> *El medidor inteligente ya sabe qué hay dentro de cada casa. Lo leemos con
> física, lo convertimos en un Índice de Comportamiento Energético (ICE),
> recomendamos lo que de verdad le sirve a cada hogar y medimos cuánto le
> aporta a EPM frente a El Niño, con la norma vigente: la Resolución CREG 101 120 de 2026.*

---

## Qué hace distinto a esta solución

| | Enfoque típico | Radiografía Energética |
|---|---|---|
| Usos finales (NILM) | Reglas sobre la curva horaria | **Física eléctrica**: V e I son lecturas *instantáneas*, así que se detectan cargas de 240 V (las dos fases suben a la vez) y se estima la **impedancia de la red interna** de cada fase |
| Calidad de datos | Se asume limpia | Auditoría que detecta **conceptos triplicados** en todas las facturas, ausencia de fase C y viviendas con consumo casi nulo |
| Mora | Modelo sobre 22 hogares (memoriza) | **Panel factura-mes** sin fuga temporal, validado por hogar no visto y por corte temporal |
| El Niño | Escenarios genéricos | **Gemelo regulatorio CREG 101 120**: meta individual, banda 90-110 % y recargo del 30 % por hogar, con su consumo real de sept. 2026 |
| Escala | "Se puede escalar" | **Medido**: ~22 ms por hogar-año, lineal; procesamiento por lotes independientes |

## Hallazgos principales (datos reales del reto)

1. **Cada factura trae sus conceptos repetidos 3 veces.** Sin deduplicar, kWh y pesos salen triplicados. Corregido y verificado contra `payment_value`.
2. **La reactiva es el costo oculto:** en promedio es el **10,2 %** de la factura y llega al **52,6 %** (H15, prosumidor solar: su inversor inyecta reactiva capacitiva). Es además **el segundo predictor más fuerte de la mora** (odds ratio 1,67 por desviación estándar).
3. **Rayos X:** 8 hogares muestran firma de cargas de 240 V. En **H02 y H04, la fase B tiene ~3 veces la impedancia de la fase A** (≈0,41 Ω contra 0,12–0,16 Ω), una posible conexión floja que justifica una visita de *EPM a tu puerta*.
4. **CREG 101 120:** con el consumo real de septiembre de 2026, **3 hogares ya estarían en recargo**; con +5 % de consumo por El Niño serían 5. Con el plan propuesto quedaría **1**.
5. **Anomalía:** H11 bajó a 0,24 kWh/día (5 % de su meta). Sin esta alerta "ganaría" ahorro reconocido sin haber ahorrado nada.
6. **Las mediciones cuadran:** al sumar el AMI en cada ciclo (rezago de lectura de 8 días), la mediana de la relación medidor/factura es 1,00, con correlación de 0,90 en 296 ciclos. H08, H11 y H12 tienen ≥25 % de ciclos con más de 20 % de diferencia: se marcan para **revisar lectura o facturación (posible pérdida no técnica)**.

## Resultados

- **ICE 0–100** con 4 subíndices (eficiencia, punta, calidad eléctrica, pago). Los pesos se validaron con entropía (ρ = 0,90) y PCA (ρ = 0,96); con ±5 % en cada peso (2.000 simulaciones), Spearman mínimo = 0,94.
- **Portafolio** de hasta 3 productos por hogar. Cada uno sale de una señal medida y se cuantifica en kWh/mes, COP/mes y W evitados en punta.
- **El Niño (22 hogares):** 12,8 % de ahorro con acciones inmediatas y 1,66 kW evitados en punta. **Escalado a 2,5 M hogares** con 20 % de adopción: **37,7 MW** en punta y **57,3 GWh** en 6 meses.
- **Modelo de mora:** AUC 0,66 con hogares no vistos y 0,76 en el corte temporal, frente a 0,50 de la referencia. Se usa la logística porque es interpretable y fue la mejor.

## ¿Funciona con otra información?

Sí, con cualquier base que respete **el mismo esquema** de los 5 CSV (mismas columnas del diccionario de datos), sin importar cuántos hogares tenga, cómo se llamen ni de qué período sea. Nada está amarrado a los 22 hogares del reto: lo que dependía de ellos se **infiere de los datos**:

| Antes fijo | Ahora |
|---|---|
| Estrato 3 para todos | Estrato inferido por hogar (subsidio 60/50/15 %, sin subsidio, contribución) |
| Subsistencia 130 kWh | 130 o 173 kWh inferido del tope del subsidio |
| Recargo CREG del 30 % | 30 % (estratos 1-3) o 50 % (estratos 4-6) según el estrato |
| Corte de cartera 14-sep-2026 | Vencimiento + días de mora (en el reto da 14-sep-2026, igual al diccionario) |
| Programa CREG desde sept. 2026 | Si los datos no lo cubren, se simula con los últimos 30 días y la app lo avisa |

Probado automáticamente (`tests/test_generalizacion.py`) con otro período, 3 hogares, 120 hogares, 120 días de historia y estratos del 1 al 5. Con muy pocos datos el modelo de mora pasa a la tasa histórica de cada hogar, en lugar de fallar.

## Arquitectura

Consulta la [documentación ampliada de arquitectura](./docs/arquitectura.md) para conocer el flujo, las razones de diseño y las decisiones tomadas durante el desarrollo.

```mermaid
flowchart LR
    A[5 CSV del reto<br/>solo local] --> B[ETL + contrato de datos<br/>validación y auditoría]
    B --> C{{Lotes de hogares<br/>independientes}}
    C --> D[Perfiles y segmentación]
    C --> E[NILM físico<br/>240 V · impedancia · reactiva]
    B --> F[Panel factura-mes<br/>modelo de mora]
    B --> G[Gemelo CREG 101 120]
    D & E & F & G --> H[ICE 0-100<br/>pesos validados]
    H --> I[Portafolio top-3<br/>kWh · COP · kW]
    I --> J[Plan El Niño<br/>MW · GWh · riesgo]
    J --> K[(outputs/ agregados)]
    K --> L[Fichas HTML offline]
    K --> M[Dashboard Streamlit<br/>127.0.0.1]
    P[[config.py<br/>capa regulatoria]] -.-> G & I & J
```

- **Capa regulatoria separada** (`config.py`): tarifas, subsidios, CREG, horas punta y escenarios. Para usarlo en otra filial del Grupo EPM (Guatemala, El Salvador, Panamá, Chile) basta cambiar parámetros, no código.
- **Lotes independientes:** cada hogar se procesa aparte, de modo que el mismo código corre en *multiprocessing*, Spark o Dask.
- **Todo vectorizado:** no hay bucles por hogar ni por fila en Python.

## Escalabilidad medida

```text
$ python scripts/benchmark_escala.py --hogares 100 400 1000 --dias 365
 hogares     lecturas  carga (s)  señales (s)  ms/hogar
     100      876,000       1.15         2.48     24.82
     400    3,504,000       4.58         8.48     21.20
    1000    8,760,000      13.80        22.72     22.72
Costo marginal: 22.66 ms por hogar-año (1 núcleo).
Extrapolación a 2,500,000 hogares: ~15.7 h en 1 núcleo; ~0.49 h con 32 núcleos.
```

La actualización mensual procesa solo el mes nuevo, es decir ~1/12 de ese costo.

## Cómo usarlo: aplicación sin comandos

1. **Doble clic en `Iniciar_Windows.bat`** (en macOS o Linux: `./iniciar.sh`). La primera vez crea el entorno e instala todo (unos minutos); después abre en segundos.
2. Se abre el navegador en `http://localhost:8501`. En el panel izquierdo: **cargar los 5 CSV** → **Guardar archivos** → **▶ Ejecutar análisis**.
3. Explorar las 4 pestañas y descargar las fichas en ZIP desde el mismo panel.

Requisito único: Python 3.11 o superior instalado (con "Add python.exe to PATH").

### Personalizar la marca (colores y logo)

- **Logo:** copiar el logo oficial como `app/assets/logo.png`. Aparece en la app y en las 22 fichas.
- **Colores:** editar `marca.toml` → `[colores]` (lima `#80A022`, verde oscuro `#007934` y naranja `#BC5900`, tomados de la paleta pública del sitio web) y `.streamlit/config.toml` → `primaryColor`.
- **Ilustración animada:** `src/radiografia/tema.py` dibuja en SVG un paisaje **original** (aerogeneradores que giran, energía que fluye por los cables, paneles solares, una casa con medidor). No usa fotos ni logos de terceros, no carga nada de internet y respeta la opción del sistema "reducir movimiento".

## Cómo ejecutarlo por línea de comandos (opcional)

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 1) Copiar los 5 CSV del reto en data/raw/ (esta carpeta NUNCA se versiona)
# 2) Pipeline reproducible: ETL, señales, modelos, ICE, portafolio, El Niño y fichas
python -m radiografia.pipeline --data-dir data/raw --out outputs     # requiere PYTHONPATH=src
#   o bien:  pip install -e .  &&  radiografia --data-dir data/raw --out outputs

# 3) Dashboard local
streamlit run app/dashboard.py --server.address 127.0.0.1 --browser.gatherUsageStats false

# 4) Reporte offline (sin servidor): abrir outputs/fichas/index.html
```

Pruebas y calidad: `pip install -r requirements-dev.txt && pytest && ruff check .`

## Entregables del reto

| Entregable | Dónde |
|---|---|
| Tabla ICE con diagnóstico eléctrico, perfil solar y paquete compatible por hogar | `outputs/tabla_ice.csv` · pestaña *Resumen ICE* |
| Ficha por cliente con señales AMI/factura, excedentes y ahorros netos | `outputs/fichas/ficha_HXX.html` · pestaña *Radiografía por hogar* |
| Diagnóstico técnico y liquidación de excedentes por hogar | `outputs/diagnostico_electrico.csv`, `outputs/perfil_autogeneracion.csv` |
| Aporte ante El Niño (MW, GWh, clientes en riesgo) | `outputs/aporte_muestra.csv`, `aporte_escalado.csv` · pestaña *Simulador* |
| Script reproducible (ETL, features, modelo, scoring) | `src/radiografia/` · `python -m radiografia.pipeline` · `notebooks/` |
| Dashboard o reporte | `app/dashboard.py` + `outputs/fichas/index.html` |
| Opcional NILM | `src/radiografia/nilm.py` |

## Estructura

```text
src/radiografia/
  config.py      parámetros y capa regulatoria (todo supuesto, con su fuente)
  etl.py         carga validada, deduplicación, corte temporal y auditoría
  perfiles.py    indicadores de hábito y segmentación (K-Means + silueta)
  nilm.py        rayos X: firma 240 V, impedancia, reactiva, usos finales
  diagnosticos.py diagnóstico de calidad eléctrica y perfil de autogeneración
  mora.py        panel sin fuga, validación por hogar y temporal
  creg.py        gemelo de la Resolución CREG 101 120 de 2026
  ice.py         ICE, entropía, PCA y sensibilidad Monte Carlo
  portafolio.py  motor de recomendación con señal de origen
  nino.py        plan por hogar y aporte agregado/escalado
  fichas.py      fichas HTML autocontenidas
  tablero.py     lógica de la app: carga segura de CSV, ejecución y descargas
  marca.py       colores y logo desde marca.toml (validados)
  sintetico.py   datos sintéticos con el mismo esquema (pruebas y benchmark)
app/dashboard.py (aplicación)   marca.toml   Iniciar_Windows.bat   iniciar.sh
scripts/benchmark_escala.py     tests/ (52 pruebas)     docs/
```

## Seguridad

Los datos nunca salen del equipo: `.gitignore`, un *pre-commit* y la CI bloquean cualquier CSV. Las pruebas usan solo datos sintéticos. El parser de facturas no ejecuta código y las fichas escapan todo el texto con una política CSP estricta. La app corre en 127.0.0.1 (fijado en `.streamlit/config.toml`). Los CSV subidos se validan por nombre (lista blanca), tamaño y encabezado, y nunca salen del equipo. Detalle en [SECURITY.md](SECURITY.md).

## Flujo de trabajo (Gitflow)

`main` (versiones) ← `release/*` ← `develop` ← `feature/*`. Cada módulo entró por su propia rama `feature/*` con merge `--no-ff`, y la CI corre en todas las ramas.

## Limitaciones (honestidad técnica)

- Con 22 hogares, la segmentación muestra un continuo de hábitos (silueta ≈ 0,18), no grupos muy separados. Se reporta como arquetipos.
- El NILM entrega **señales, no certezas**. No hay etiquetas por aparato, así que se valida la coherencia (los usos suman el 100 % del consumo medido) y el estimador de impedancia se comprueba contra valores conocidos en datos sintéticos.
- La extrapolación a EPM es lineal y depende de supuestos editables (`docs/supuestos.md`).

## Documentación

- [Manual de uso](docs/manual_usuario.md): instalación, carga de datos, consulta del dashboard y solución de problemas.
- [Arquitectura y decisiones de diseño](docs/arquitectura.md).
- [Cómo se obtienen e interpretan las salidas](docs/interpretacion_resultados.md): ETL, ICE, perfiles, diagnóstico eléctrico, autogeneración, mora, portafolio y escenarios de El Niño.

## Equipo

| Integrante | GitHub |
|---|---|
| Jhonatan Galindo | [@JhonatanGC12](https://github.com/JhonatanGC12) |
| Emanuel Gomez | [@TheEmmanay](https://github.com/TheEmmanay) |

El proyecto se desarrolló en conjunto, trabajando juntos desde un mismo equipo
y una sola configuración de Git; por eso el historial de commits aparece a nombre
de un solo integrante. Ambos participamos en el diseño, el desarrollo, las
pruebas y la documentación.

## Uso de inteligencia artificial y componentes de terceros

En cumplimiento de la sección 13 de los términos: **el equipo usó un asistente de IA (Claude, de Anthropic)** para la ideación, la programación, las pruebas y la documentación. Los commits en que participó lo indican con `Co-Authored-By`. El equipo revisó, ejecutó y puede defender cada componente.

Librerías: pandas, NumPy, SciPy, scikit-learn (BSD-3), Matplotlib (licencia PSF/Matplotlib), Streamlit (Apache 2.0) y Altair (BSD-3). La paleta de los gráficos sigue una paleta de referencia validada para daltonismo.

Fuentes regulatorias: Resolución CREG 101 120 de 2026 y su modificación 101 126 (Gestor Normativo CREG); NTC 1340 (tolerancia de tensión).

## Propiedad intelectual

Según la sección 15 de los términos, los derechos patrimoniales se ceden a EPM y los derechos morales son del equipo.
