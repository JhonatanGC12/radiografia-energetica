# Arquitectura y decisiones de diseño

## Propósito

Radiografía Energética transforma lecturas horarias AMI y datos de facturación en indicadores, diagnósticos preventivos, recomendaciones por hogar y escenarios agregados ante El Niño. La solución se diseñó como una herramienta analítica local y reproducible: procesa los archivos en el equipo del usuario y permite revisar tanto los resultados como los supuestos que los producen.

La arquitectura busca equilibrar cuatro necesidades:

- **Trazabilidad:** cada indicador y recomendación se deriva de datos o reglas identificables.
- **Seguridad de los datos:** los archivos de entrada y los resultados permanecen en el equipo; no se necesita un servicio remoto.
- **Separación de responsabilidades:** el cálculo se puede ejecutar por línea de comandos o desde la aplicación sin duplicar la lógica.
- **Adaptabilidad:** los parámetros regulatorios y varios supuestos se pueden recalibrar sin reescribir los cálculos.

## Vista general

```mermaid
flowchart LR
    U[Usuario] -->|Carga cinco CSV| A[Aplicación Streamlit]
    A -->|Archivos validados| D[(data/raw)]
    D --> P[Pipeline reproducible]
    C[config.py y supuestos] -.-> P
    P --> E[ETL y auditoría]
    E --> S[Señales por hogar]
    E --> M[Modelo de mora y gemelo CREG]
    S --> I[ICE y segmentos]
    M --> I
    I --> R[Portafolio y plan El Niño]
    R --> O[(outputs CSV y metadatos)]
    O --> H[Fichas HTML]
    O --> T[Dashboard Streamlit]
    H --> T
```

La aplicación presenta resultados generados por el pipeline; no implementa una segunda versión de los modelos. El pipeline también puede ejecutarse directamente desde la CLI.

## Flujo de datos

1. **Entrada:** se esperan cinco archivos CSV con el esquema del reto:
   - `consumos.csv`: lecturas AMI, energía, inyección, reactiva, tensión y corriente.
   - `facturas.csv`: facturas, conceptos, valores y fechas.
   - `dias_mora.csv` y `fecha_pago.csv`: días en mora e identificación del hogar asociado a cada factura.
   - `cuentas.csv`: relación entre cuentas y hogares.
2. **Validación y preparación:** `etl.py` comprueba columnas y archivos, normaliza fechas y valores numéricos, elimina duplicados de lecturas, valida los estados de factura y deduplica conceptos repetidos. También une la mora, infiere la fecha de corte y concilia consumo AMI con energía facturada.
3. **Señales analíticas:** el pipeline calcula perfiles horarios y de autogeneración, señales eléctricas, diagnóstico preventivo, tarifa y subsidio inferidos, comportamiento de pago y simulación regulatoria.
4. **Indicadores y decisiones:** combina las señales en el ICE, clasifica perfiles y genera un portafolio de recomendaciones y un plan de acciones inmediatas y estructurales.
5. **Salidas:** `pipeline.py` exporta tablas CSV y `metadatos.json` en `outputs/`, y genera fichas HTML por hogar. `tablero.py` valida y lee esas salidas para que Streamlit las presente y permita descargar las fichas.

Tras instalar el proyecto con `pip install -e .`, se puede ejecutar el cálculo desde la raíz:

```powershell
radiografia --data-dir data/raw --out outputs
```

La aplicación de escritorio se inicia con `Iniciar_Windows.bat`; también puede ejecutarse con `streamlit run app/dashboard.py`. En ambos casos se usa el mismo pipeline.

## Componentes y responsabilidades

| Componente | Responsabilidad |
|---|---|
| `app/dashboard.py` | Interfaz Streamlit: carga de archivos, activación del análisis, visualizaciones y descargas. |
| `src/radiografia/tablero.py` | Funciones de aplicación separadas de Streamlit: validación de cargas, lectura/versionado de salidas y consultas a resultados. |
| `src/radiografia/pipeline.py` | Orquestación de extremo a extremo, exportación de resultados y metadatos. |
| `src/radiografia/etl.py` | Contrato de entrada, limpieza, integración de tablas, fecha de corte y auditoría de datos. |
| `src/radiografia/perfiles.py` y `nilm.py` | Indicadores de uso horario, segmentación y estimaciones físicas de usos/señales a partir de las variables AMI disponibles. |
| `src/radiografia/diagnosticos.py` | Señales de calidad eléctrica y perfil de autogeneración. Las alertas orientan una revisión; no prueban una falla. |
| `src/radiografia/mora.py` | Panel factura-mes, construcción de variables históricas sin fuga temporal, evaluación y estimación de mora. |
| `src/radiografia/tarifa.py` y `creg.py` | Inferencia de condiciones tarifarias y simulación de metas y bandas regulatorias. |
| `src/radiografia/ice.py` | Subíndices, cálculo del ICE y análisis de estabilidad de sus pesos. |
| `src/radiografia/portafolio.py` y `nino.py` | Elegibilidad, orden y cuantificación de recomendaciones; plan ante El Niño y escenarios de escalamiento. |
| `src/radiografia/fichas.py` | Generación de fichas HTML autónomas por hogar e índice de fichas. |
| `src/radiografia/config.py` | Parámetros, umbrales, escenarios y semilla reproducible. |
| `src/radiografia/marca.py`, `tema.py` y `marca.toml` | Nombre, colores, logo y componentes visuales. |

## Decisiones tomadas durante el desarrollo

### Procesamiento local y archivos como interfaz

La solución utiliza archivos CSV como contrato entre la entrada, el pipeline y las salidas. Se eligió para trabajar con los archivos del reto sin desplegar una base de datos o un backend. Los resultados son legibles y se pueden inspeccionar con herramientas comunes; `metadatos.json` registra la versión del esquema de salida, la fecha de corte, la semilla y datos de la ejecución.

Los directorios `data/` y `outputs/` están excluidos del control de versiones. La aplicación valida los nombres, tamaño y encabezados de los archivos cargados, y el ETL vuelve a validar el esquema y el contenido. Esto evita depender exclusivamente de la interfaz para proteger el procesamiento.

### Separar cálculo e interfaz

La lógica analítica vive en módulos Python independientes de Streamlit. Así se puede ejecutar el mismo proceso desde una interfaz gráfica o desde la CLI, y las funciones de negocio se pueden probar sin levantar un servidor web. El dashboard lee archivos de salida con versión de esquema y solicita regenerarlos si están incompletos o desactualizados.

### Corregir la calidad de origen antes de modelar

El análisis de los archivos reveló conceptos de factura repetidos y relaciones entre tablas que requerían claves y fechas distintas. El ETL resuelve esas particularidades antes de calcular indicadores y conserva información de auditoría, como el factor de duplicación y el descuadre frente al valor pagado. También limita los registros al corte inferido para no incorporar información posterior.

Esta decisión evita que errores de entrada se propaguen silenciosamente a los puntajes, los ahorros y los escenarios agregados. Si cambia el origen, el contrato de datos y las reglas de integración deben revisarse antes de interpretar las salidas.

### Usar señales físicas y comunicar su incertidumbre

El proyecto estima patrones con las variables disponibles del medidor —consumo, reactiva, tensión y corriente— y los convierte en señales interpretables. No dispone de mediciones por aparato; por ello, los usos finales y las alertas son aproximaciones para orientar análisis y visitas, no mediciones directas ni diagnósticos concluyentes.

### Modelo de mora adecuado al tamaño de la muestra

El modelo trabaja con observaciones factura-mes en vez de entrenar un modelo individual para cada hogar, lo cual sería inestable con historiales pequeños. La evaluación incluye separación por hogar y por tiempo, y las variables históricas se calculan usando solo información disponible al emitir cada factura. Se conserva la regresión logística para puntuar por su interpretabilidad y existe una alternativa basada en tasa histórica suavizada cuando los datos no permiten entrenar el clasificador.

La probabilidad obtenida es una señal de acompañamiento y segmentación; no debe interpretarse como una decisión automática sobre una persona.

### ICE ponderado y sometido a sensibilidad

El ICE combina cuatro dimensiones —eficiencia, punta, calidad eléctrica y pago— con pesos estratégicos configurables. Los valores extremos se limitan mediante percentiles antes de normalizar; así, un hogar atípico no domina la escala del conjunto. Los pesos se contrastan con entropía y PCA y se perturban en simulaciones para medir si cambia el orden o la banda de los hogares.

Se mantuvieron los pesos estratégicos como opción principal porque expresan prioridades de producto que no se derivan únicamente de la distribución estadística de una muestra pequeña. Los métodos objetivos sirven de contraste y la validación de sensibilidad permite hacer visible el efecto de esa decisión.

### Reglas explícitas para recomendaciones

El portafolio se construye con reglas de elegibilidad vinculadas a señales observadas, y cada producto incluye una justificación y efectos estimados. Se limitan productos redundantes, la cantidad de recomendaciones y los ahorros acumulados; también se separan medidas inmediatas de instalaciones estructurales que no se desplegarían durante una temporada crítica.

Esta estrategia favorece la explicación y la revisión por expertos frente a una recomendación opaca. Sus umbrales y factores de efectividad son supuestos de diseño, documentados en `docs/supuestos.md`, que deben recalibrarse con datos operativos antes de usarlos como compromisos comerciales.

### Parámetros regulatorios centralizados

Los umbrales de horario, subsidios, metas, bandas regulatorias, pesos, escenarios y semilla se concentran en `config.py` o al inicio del módulo que los utiliza. Esto permite revisar y ajustar los supuestos sin dispersarlos por el código. Los valores regulatorios deben contrastarse con la norma aplicable y actualizarse cuando cambie el contexto; la configuración actual no implica que todos los parámetros apliquen sin cambios a otra zona o filial.

### Escalamiento por hogar y lotes

Las señales principales se calculan agrupando lecturas por hogar y el pipeline puede procesarlas en lotes configurables (`--lote`). Esto reduce el uso de memoria al trabajar con conjuntos mayores y conserva una unidad de cálculo independiente. El escalamiento agregado, sin embargo, es una extrapolación lineal de promedios de la muestra con supuestos de adopción: no es una predicción garantizada de impacto real.

## Pruebas y controles

Las pruebas del repositorio cubren lectura y validación de datos, el pipeline y el dashboard, señales físicas, recomendaciones y comportamiento con variaciones en los datos. Entre los controles principales están:

- validación de columnas, estados y estructura de conceptos antes de procesar;
- prevención de fuga temporal en la construcción del panel de mora y evaluación por hogar/tiempo;
- verificación de cálculos y reglas de elegibilidad mediante pruebas unitarias;
- comprobación de la versión y estructura de los CSV de salida antes de mostrarlos;
- uso de semilla configurable para los pasos estocásticos.

Comandos de validación del proyecto:

```powershell
python -m pytest
ruff check .
```

## Límites y evolución

- El pipeline depende del esquema de cinco archivos definido por el reto. Una fuente nueva requiere adaptar y probar el ETL.
- Las estimaciones se basan en la cobertura y calidad de los datos disponibles; las señales AMI no reemplazan una inspección técnica ni una medición por electrodoméstico.
- Los resultados de la muestra y su extrapolación deben presentarse junto con la fecha de corte, la cobertura y los supuestos de adopción.
- Tarifas, reglas regulatorias, umbrales y factores de efectividad requieren revisión periódica por las áreas responsables.
- La arquitectura actual es una aplicación local de un solo proceso. El cálculo por lotes ofrece una ruta de crecimiento, pero una operación multiusuario, un servicio centralizado o una integración productiva necesitarían definir controles de acceso, almacenamiento, auditoría y despliegue adicionales.

## Recorrido recomendado para nuevos cambios

1. Confirmar el contrato y el corte de los datos de entrada.
2. Ajustar el ETL y su auditoría si cambian las fuentes.
3. Implementar la señal o regla en el módulo de dominio correspondiente, centralizando los parámetros.
4. Añadir pruebas que cubran el caso normal y los límites relevantes.
5. Regenerar las salidas, verificar sus metadatos y revisar las fichas y el dashboard.
6. Documentar todo nuevo supuesto o limitación en esta guía o en `docs/supuestos.md`.
