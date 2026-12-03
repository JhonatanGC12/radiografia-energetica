# Cómo se calculan e interpretan las salidas

Guía de lectura para el pipeline, el dashboard y las fichas del cliente. El código reproducible está en `src/radiografia/`; los CSV que genera se guardan en `outputs/`. Cada actualización de datos requiere volver a ejecutar el análisis: las cifras son relativas a los archivos, al corte inferido y a los supuestos de [supuestos.md](./supuestos.md).

## 1. Alcance y flujo de datos

El pipeline integra `consumos.csv`, `facturas.csv`, `dias_mora.csv`, `fecha_pago.csv` y `cuentas.csv`.

1. **Validación y limpieza:** exige el esquema esperado; convierte fechas y valores numéricos; elimina lecturas duplicadas por hogar y fecha; recorta a cero los valores negativos de consumo, inyección y corriente. El parser de `concepts` usa `ast.literal_eval`, no ejecuta expresiones.
2. **Deduplicación de factura:** conceptos idénticos repetidos dentro de la lista se cuentan una vez antes de sumar kWh o COP. Esto evita multiplicar por tres los totales del archivo original.
3. **Cruce de mora:** `fecha_pago.csv` enlaza `id_bill` con `id_service`; luego se cruza con la factura por hogar y fecha de vencimiento.
4. **Corte:** se infiere de vencimiento + días de mora de `dias_mora.csv`. Se conservan lecturas y facturas fechadas hasta el final de ese día y se excluye información posterior.
5. **Agregación y modelos:** se calculan indicadores AMI, facturación, perfiles, ICE, recomendaciones y el escenario El Niño por hogar; finalmente se exportan los CSV y las fichas HTML.

Todos los porcentajes de tiempo usan solo lecturas disponibles después de la limpieza y el corte. Las variables mensualizadas se normalizan a 30 días cuando se indica. No confundir una estimación con una medición directa de un electrodoméstico, una falla física confirmada, un ahorro realizado o un beneficio ya obtenido por EPM.

## 2. ICE y comportamiento energético

`tabla_ice.csv` contiene una fila por hogar. El **ICE** va de 0 a 100 y se calcula como suma ponderada de cuatro subíndices; una puntuación mayor indica mejor comportamiento relativo:

| Subíndice | Peso inicial | Componentes que lo alimentan | Lectura |
|---|---:|---|---|
| `S_eficiencia` | 30 % | Porcentaje de carga base, consumo frente a meta CREG y tendencia | Alto: menor carga permanente y presión de consumo, comparado con la muestra |
| `S_punta` | 20 % | Proporción consumida en punta y factor de carga | Alto: menor concentración en punta y curva más uniforme |
| `S_calidad` | 20 % | Factor de potencia inductivo, reactiva cobrada, impedancia estimada y tensión fuera de rango | Alto: menos señales de calidad eléctrica deficiente |
| `S_pago` | 30 % | Probabilidad de mora, mora abierta y facturas abiertas | Alto: menor riesgo de mora en el modelo |

Cada variable se winsoriza entre percentiles 5 y 95 de la muestra y se escala a 0–100 con su sentido adecuado. El subíndice es el promedio de sus componentes escalados; el ICE combina los subíndices usando los pesos anteriores, normalizados para sumar 1. Las bandas son: **Crítico** (<40), **Vulnerable** (40–<60), **En transición** (60–<80) y **Ejemplar** (80–100).

**Interpretación:** el ICE es un indicador compuesto y comparativo, no una calificación regulatoria ni un estándar absoluto de EPM. Con una muestra pequeña, valores y segmentos dependen de la distribución de los hogares analizados. `validacion_pesos_ice.csv` compara el ranking estratégico con pesos por entropía y PCA; correlaciones de Spearman cercanas a 1 indican rankings parecidos. `estabilidad_banda_pct` muestra en qué porcentaje de 2.000 perturbaciones de ±5 puntos de peso se conserva la banda del hogar; no es una probabilidad de que la banda sea verdadera.

`segmento_energetico` es un arquetipo descriptivo. Se aplica K-Means a la forma normalizada de la curva de 24 horas y a indicadores de base, punta, consumo diurno y factor de carga. Para 4 o más hogares se selecciona entre 3 y 5 grupos por silueta; con menos de 4 se entrega un solo grupo. Los nombres se asignan por el rasgo dominante del clúster. La silueta está en `siluetas_clustering.csv`: valores bajos indican grupos solapados o un continuo de hábitos, no necesariamente un error.

### Columnas clave de `tabla_ice.csv`

| Campo | Qué representa / cómo leerlo |
|---|---|
| `ICE`, `banda_ICE`, `S_eficiencia`, `S_punta`, `S_calidad`, `S_pago` | Puntaje global, segmento de puntaje y cuatro subíndices. Más alto es mejor dentro de esta muestra. |
| `segmento_energetico` | Arquetipo de la curva y sus indicadores; no es una clasificación comercial definitiva. |
| `consumo_kwh_mes`, `carga_permanente_pct` | Consumo diario promedio ×30 y parte estimada que permanece de base; la carga permanente es `base_kwh_h ×24 / kwh_dia`, expresada en porcentaje. |
| `prob_mora` | Probabilidad estimada para la factura más reciente (0–1); no equivale a mora cierta ni debe usarse sola para negar un producto. |
| `consumo_vs_meta_creg`, `estado_creg_101120` | Razón de consumo a meta y estado simulado conforme a las bandas descritas en §7. |
| `diagnostico_calidad_electrica`, `alerta_tecnica_preventiva` | Evidencia legible y bandera de priorización preventiva; una bandera requiere evaluación, no prueba una avería. |
| `fases_activas`, `tipo_acometida` | Fases con tensión observada positiva y cantidad de fases activa inferida. |
| `perfil_autogeneracion` | `Consumidor_Diurno`, `Prosumidor_Punta_Nocturna` o `Consumo_Estandar`; reglas en §4. |
| `producto_1..3`, `senal_1..3`, `paquete_recomendado_sin_redundancia` | Hasta tres ofertas priorizadas y la señal AMI/factura asociada a cada una. |
| `kwh_ahorro_mes`, `cop_ahorro_cliente_mes` | Ahorro mensual modelado para el paquete después de netear solapamientos; COP es una valoración estimada, no una garantía de factura. |
| `cop_valor_epm_mes` | Proxy mensual de valor esperado para EPM de las ofertas seleccionadas. No es ingreso contratado ni ahorro financiero realizado. |
| `kw_evitados_punta`, `riesgo_alza_tarifaria` | Potencia estimada desplazada/evitada y nivel de riesgo tarifario descrito en §7. |

## 3. Perfil horario, carga base y usos estimados

`curvas_24h.csv` tiene un hogar por fila y una columna por hora (0–23). Los valores son el promedio de kWh medidos en esa hora; sirven para comparar forma y punta entre hogares, no para reconstruir cada día.

En `maestra.csv`:

- `kwh_dia` es el promedio de los totales diarios medidos; `kwh_mes` es `kwh_dia × 30`.
- `base_kwh_h` se estima como el P10 de consumo en horas 01:00–04:59 por mes y luego la mediana entre meses. `base_pct` compara 24 horas de esa carga con el consumo diario promedio.
- `punta_pct` y `solar_pct` son fracciones de energía consumida de 18:00–21:59 y 08:00–16:59, respectivamente.
- `factor_carga` es consumo promedio horario dividido por el máximo horario; cerca de 1 indica una curva más uniforme.
- `hora_pico` indica la hora cuyo promedio de consumo fue más alto; `tendencia_pct` compara el promedio reciente de 90 días con el período anterior disponible, hasta 365 días.
- Los campos `uso_*_kwh_mes` son desagregaciones NILM **heurísticas**: carga permanente, resistiva, motores, iluminación/TV y otros. Sus reglas usan carga base, percentiles del hogar, hora y reactiva. Por construcción, las categorías suman el consumo modelado, pero no identifican aparatos con certeza ni sustituyen un submedidor.
- `coherencia_vi_energia` indica correlación entre potencia instantánea estimada con V×I y energía activa horaria; baja coherencia invita a revisar la señal o el supuesto físico.

## 4. Diagnóstico eléctrico y autogeneración

### `diagnostico_electrico.csv`

Se construye desde lecturas AMI y facturas por `id_service`.

| Campo | Cálculo | Interpretación |
|---|---|---|
| `horas_analizadas` | Número de lecturas horarias válidas tras el corte | Denominador para tasas generales. |
| `horas_reactive_ex`, `reactive_ex_horas_pct` | Conteo y porcentaje con `reactive_ex > 0` | Reactiva en exceso observada en AMI; un porcentaje alto es señal para indagar. |
| `horas_reactive_in_ex`, `reactive_in_ex_horas_pct` | Conteo y porcentaje con `reactive_in_ex > 0` | Parte inductiva excedida, compatible con cargas inductivas; no atribuye un aparato específico. |
| `reactiva_total_kvarh`, `reactiva_total_vs_activa` | Suma de `reactive_in + reactive_cap` y razón sobre `cons` | Intensidad reactiva frente a activa. |
| `factor_potencia_promedio` | Promedio horario de `cons / sqrt(cons² + (reactive_in + reactive_cap)²)` en horas con consumo | Aproximación horaria de factor de potencia; cercano a 1 significa menor componente reactiva relativa. |
| `factor_potencia_total` | Energía activa total dividida por la hipotenusa de activa y reactiva total | Indicador agregado del período; puede diferir del promedio horario. |
| `horas_motor`, `factor_potencia_motores` | Una hora se marca “motor” si `reactive_in / cons ≥0,40`; el factor se estima en esas horas | Heurística para priorizar revisión de motores/compresores; no es un detector NILM etiquetado. |
| `fases_activas`, `fases_activas_num`, `tipo_acometida` | Una fase se considera presente si su tensión fue >0 en al menos una lectura; se cuentan las fases A/B/C | Tipo inferido del registro. “Sin dato” indica que no se detectó una fase con este criterio. |
| `horas_tension_fuera_pct` | Porcentaje de lecturas con tensión fuera de ±10 % del nominal inferido más cercano entre estándares | Señal de tensión fuera de rango. Verificar instalación y calidad del dato antes de intervenir. |
| `corriente_asimetria_promedio_pct` | Promedio de desviación máxima absoluta de las corrientes activas respecto a su media, dividida por dicha media | Se calcula solo en horas con al menos dos fases comparables y corriente media >0,1 A. |
| `horas_corriente_desbalance_pct` | Porcentaje de horas comparables con asimetría >20 % | Si llega a 5 %, contribuye a la bandera técnica. |
| `cop_reactiva_exceso_historico` | Suma del `total` de conceptos que incluyen “Energía reactiva en exceso” solo en facturas `Pagada` | COP históricos pagados, no saldo pendiente ni ahorro recuperable automáticamente. |
| `alerta_tecnica_preventiva` | Verdadero si hay COP pagados por exceso reactivo o tasas ≥5 % en exceso reactivo, tensión fuera de ±10 % o desbalance de corriente >20 % | Regla de triage para revisión. No constituye diagnóstico de seguridad eléctrica. |
| `diagnostico_calidad_electrica` | Texto que enumera las señales que activaron los umbrales | Evidencia para explicar una recomendación; vacío de señales equivale a “sin alerta recurrente según estos umbrales”. |

**Precaución:** `reactive_ex` y `reactive_in_ex` son magnitudes registradas por el medidor, mientras que el cobro viene de facturas pagadas. Un exceso medido no implica que haya sido cobrado; un cobro histórico no identifica por sí mismo la causa física. Solicitar inspección calificada antes de recomendar reparación.

### `perfil_autogeneracion.csv`

Los kWh de consumo, punta e inyección se normalizan a 30 días. La ventana solar corresponde a las horas 08–16 y la punta a las horas 18–21.

- **`Prosumidor_Punta_Nocturna`:** inyección diurna mensual >0 y consumo promedio horario en punta mayor que en la franja diurna. No se ofrece `SOLAR` básico desde cero.
- **`Consumidor_Diurno`:** no registra inyección diurna y al menos 38 % del consumo ocurre entre 08:00 y 16:59.
- **`Consumo_Estandar`:** los demás casos; incluye un hogar con inyección si no satisface la regla de pico nocturno.
- `pico_punta_vs_diurno` es el cociente entre consumo promedio por hora de punta y de día. A partir de 1,50 se considera una posible excepción para evaluar batería en consumidores sin generación.
- `inyeccion_solar_kwh_mes` es la inyección AMI diurna normalizada; `inyeccion_total_kwh_mes` incluye todas las horas.
- `kwh_exc1_ultima_factura`, `kwh_exc2_ultima_factura`, sus `tarifa_unitaria_*` y campos de comercialización provienen de la factura más reciente no cancelada. Las tarifas pueden ser negativas por tratarse de créditos al cliente: conservar el signo original al interpretar liquidaciones.
- Las cantidades y COP de excedentes describen la liquidación facturada; no equivalen a generación potencial ni a ingreso mensual garantizado.

## 5. Mora y salud de pago

El resultado del modelo se encuentra en `maestra.csv` y `tabla_ice.csv`; su validación está en `validacion_mora.csv` y los pesos de variables en `coeficientes_mora.csv`.

1. **Etiqueta:** mora es pago posterior al vencimiento o factura vencida que seguía sin pago a la fecha de corte. Las facturas canceladas se excluyen.
2. **Variables:** monto y variación histórica, consumo frente al historial, reactiva como parte de factura, intereses, pagos tardíos previos, atraso conocido, pagos PSE previos y consumo sobre subsistencia. Se calculan usando solo información disponible a la fecha de emisión de cada factura, para reducir fuga temporal.
3. **Evaluación:** GroupKFold separa hogares para probar generalización a hogares no vistos; además se prueba temporalmente con los últimos cuatro meses. La logística interpretable y gradient boosting se comparan. Las métricas se reportan frente a una referencia de tasa base.
4. **Puntaje:** si hay suficientes ejemplos de ambas clases, se ajusta la logística al historial conocido y se puntúa la factura más reciente. Si no alcanza el mínimo, se usa una tasa histórica suavizada; en ese caso el puntaje no debe presentarse como una probabilidad aprendida robusta.

`p_mora` está entre 0 y 1. **ROC-AUC** mide discriminación (0,5 equivale a azar); **PR-AUC** se interpreta frente a la prevalencia de mora, especialmente si las clases están desbalanceadas; **Brier** mide error probabilístico (menor es mejor). Un buen resultado en 22 hogares sigue teniendo alta incertidumbre y no autoriza decisiones automáticas de crédito. `odds_ratio_por_1_desv` en coeficientes es el cambio multiplicativo de odds asociado con una desviación estándar de la variable en el modelo estandarizado; mayor que 1 aumenta odds, menor que 1 las reduce. No es un cambio directo en probabilidad.

## 6. Portafolio recomendado y valor empresarial

`portafolio.csv` tiene una fila por oferta seleccionada. `prioridad` ordena la oferta dentro del hogar. Cada `senal_origen` debe citar una señal medible o la razón de elegibilidad.

| Campo | Significado |
|---|---|
| `codigo`, `producto`, `prioridad`, `elegible` | Identidad, nombre comercial, orden y elegibilidad del candidato seleccionado. |
| `senal_origen` | Lectura AMI, factura, mora o criterio de perfil usado para motivar la oferta. |
| `kwh_ahorro_mes`, `cop_ahorro_cliente_mes`, `kw_evitados_punta` | Impacto mensual estimado en energía, valor para el cliente y kW desplazados/evitados. Puede ser cero para productos de servicio/control o desplazamiento de carga sin ahorro energético. |
| `cop_valor_epm_mes` | Proxy de valor esperado para EPM, construido con supuestos de corrección de reactiva o pérdida/riesgo evitado. Es una señal de priorización, no un flujo financiero contabilizado ni compromiso contractual. |

Reglas centrales:

- La bandera técnica da prelación a `EPM_A_TU_PUERTA` o a diagnóstico de `EFICIENCIA` antes de inversiones.
- Entre `SOLAR`, `SOLAR_BATERIAS` y `SOLAR_COMUNITARIA` se elige como máximo una. Un hogar con inyección no recibe panel solar básico desde cero. Para un prosumidor se comparan batería y VPP por efecto estimado en punta; para un consumidor diurno se habilita Solar, salvo que su relación punta/día ≥1,50 haga elegible Solar + Baterías.
- `p_mora ≥0,50` bloquea las ofertas de CAPEX `SOLAR` y `SOLAR_BATERIAS`; eficiencia y Prepago voluntario pueden ser alternativas. Prepago no se debe presentar como obligatorio.
- Se recomienda hasta tres productos. Antes de resumirlos, el motor descuenta solapamientos horarios entre eficiencia, solar y batería y limita esos ahorros energéticos conjuntos a 35 % del consumo mensual. El valor COP de ahorro de energía se escala en la misma proporción. El ahorro sigue siendo modelado, no garantía de instalación, adopción o resultado.
- La valoración del kWh usa tarifa/subsidio y subsistencia inferidos, y puede incluir el componente CREG aplicable. La evaluación comercial debe sumar costos de adquisición, instalación, operación, elegibilidad, consentimiento y retención antes de adoptar decisiones de negocio.

## 7. Escenario regulatorio y aporte ante El Niño

`plan_nino.csv` calcula acciones inmediatas por hogar y separa el potencial estructural solar. La meta diaria individual se estima como mediana de consumos diarios facturados en ciclos de 25–35 días de los 12 meses anteriores al inicio del programa; se usa el piso de subsistencia correspondiente y se marca historia insuficiente cuando hay menos de 180 días válidos.

- El consumo desde el inicio del programa se compara con la meta: **Recargo** si >110 %, **Ahorro reconocido** si <90 %, en otro caso **Neutral**.
- El estrés de El Niño aplica +5 % al consumo del escenario, según el parámetro editable. El recargo COP modela kWh sobre 110 % de la meta por tarifa y factor regulatorio inferido.
- `riesgo_alza_tarifaria`: Alto cuando coinciden recargo bajo estrés y `p_mora ≥0,50`; Medio cuando solo una condición aplica; Bajo si ninguna aplica. Es una bandera de protección/acompañamiento, no una predicción de impago ni un dictamen de elegibilidad.
- El plan inmediato excluye `SOLAR` y `SOLAR_BATERIAS` porque requieren obra; su potencial se reporta aparte en `kwh_estructural_mes` / `MWh_potencial_solar_6m`. La opción comunitaria VPP se considera flexible/inmediata en este modelo.
- `kw_evitados_punta` suma la respuesta de los productos inmediatos y el desplazamiento de hábitos de carga resistiva; se limita al 20 % de la demanda media de punta del hogar. El desplazamiento no significa necesariamente reducir kWh, pero sí puede reducir demanda en la franja.

`aporte_muestra.csv` resume los hogares analizados:

| Indicador | Cálculo |
|---|---|
| `kW_evitados_punta` | Suma de kW estimados evitados/desplazados de los hogares de la muestra. |
| `MWh_ahorrados_6m` | Suma de kWh de acciones inmediatas por mes × meses del escenario ÷1.000. |
| `MWh_potencial_solar_6m` | Potencial mensual estructural separado × duración del escenario ÷1.000; no se agrega al impacto inmediato. |
| `ahorro_pct_consumo` | Energía inmediata estimada dividida por consumo medido de la muestra. |
| `clientes_riesgo_alto`, `clientes_riesgo_medio` | Conteos de hogares por banderas de tarifa y pago. |
| `en_recargo_hoy`, `en_recargo_con_plan`, `en_recargo_si_nino_sin_plan` | Conteos comparables de estados actuales, con paquete inmediato y bajo estrés sin el plan. |

`aporte_escalado.csv` multiplica promedios observados por escenarios de adopción (10 %, 20 %, 35 %) sobre el parámetro `HOGARES_EPM_ESCALA` (2,5 millones). `MW_evitados_punta = hogares adoptantes × kW medio / 1.000`; `GWh_ahorrados_6m = hogares adoptantes × kWh mensual medio × meses / 1.000.000`. Los clientes en riesgo se extrapolan por prevalencia en la muestra, no por adopción.

**Interpretación:** es una extrapolación lineal de una muestra pequeña, condicionada a representatividad, adopción y efectividad. No es una medición de reducción real del sistema ni un pronóstico hidrológico. No sumar el potencial solar de mediano plazo con las acciones inmediatas ni presentar la potencia desplazada como energía ahorrada.

## 8. Auditorías y archivos complementarios

| Archivo | Qué contiene y cómo leerlo |
|---|---|
| `maestra.csv` | Variables integradas por hogar (perfiles, NILM, pagos, tarifa, ICE, diagnóstico, excedentes, paquete). Es la base de las fichas y análisis. |
| `diagnostico_electrico.csv` | Indicadores eléctricos calculados directamente de AMI y conceptos pagados de facturas; definiciones en §4. |
| `perfil_autogeneracion.csv` | Clasificación horaria solar/nocturna y liquidación de excedentes; definiciones en §4. |
| `portafolio.csv` | Detalle largo de ofertas seleccionadas y señal por producto; definiciones en §6. |
| `plan_nino.csv` | Resultado, ahorro y riesgo por hogar bajo escenario CREG/El Niño; definiciones en §7. |
| `aporte_muestra.csv`, `aporte_escalado.csv` | Agregados de impacto de la muestra y escenarios extrapolados; definiciones en §7. |
| `auditoria.csv` | Cobertura y fechas AMI, número de facturas, conceptos duplicados, descuadre máximo entre conceptos y pago, fases y conciliación AMI/factura. `ratio_ami_factura` cercano a 1 indica similitud de medianas; `ciclos_desviados_pct` es la proporción de ciclos con diferencia absoluta >20 %. Solo se concilian ciclos con cobertura AMI ≥95 % y facturación positiva. Diferencias son señales para revisar medición/facturación, no prueba de pérdida. |
| `curvas_24h.csv` | Perfil horario medio por hogar, para comparar horarios y visualizar punta. |
| `validacion_mora.csv` | AUC ROC, AUC PR y Brier por modelo y validación; leer junto a los límites de §5. |
| `coeficientes_mora.csv` | Coeficientes logísticos estandarizados y odds ratios por desviación estándar; no interpretar como causalidad. |
| `validacion_pesos_ice.csv` | Pesos por entropía/PCA y correlación de ranking con pesos estratégicos. |
| `siluetas_clustering.csv` | Coeficiente de silueta por número de clústeres candidato; más alto es mejor entre candidatos, pero cercano a cero indica grupos poco separados. |
| `metadatos.json` | Segundos de ejecución, conteo de hogares/lecturas, corte, inicio del escenario, semilla, pesos, estratos y estabilidad del ranking ICE. |
| `fichas/ficha_HXX.html`, `fichas/index.html` | Diagnóstico individual imprimible y resumen visual offline. El dashboard muestra los mismos resultados y permite descargar el ZIP de fichas. |

Los CSV usan `id_service` como índice o primera columna, salvo tablas de detalle/agregados. La tabla del ICE está ordenada por puntaje descendente. Los COP pueden tener redondeo de presentación y las columnas mensuales suelen estar redondeadas a tres decimales en el entregable; use las cifras agregadas exportadas para citar el impacto y mantenga los supuestos visibles.

## 9. Lectura recomendada por usuario

- **Hogar/asesor comercial:** comenzar por el diagnóstico y la señal exacta; explicar incertidumbre; presentar ofertas como alternativas y mostrar ahorro estimado, no garantizado.
- **Equipo de operación/calidad:** usar alertas como cola de inspección y confirmar en terreno; comparar con registros del medidor y condiciones de instalación.
- **Planeación de demanda:** separar kW de punta, kWh ahorrado y potencial estructural; revisar adopción y efectividad antes de extrapolar.
- **Analítica/model risk:** revisar corte, cobertura, validación temporal y por hogar, prevalencia de mora, percentiles, pesos y sensibilidad; con N=22, evitar conclusiones causales o generalizaciones sin muestra representativa.

Para ajustar umbrales o factores consulte [supuestos.md](./supuestos.md); para reproducir los CSV ejecute los pasos de [README.md](../README.md#cómo-ejecutarlo-por-línea-de-comandos-opcional) o las celdas del notebook técnico.
