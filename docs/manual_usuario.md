# Manual de uso

Este manual explica cómo iniciar Radiografía Energética del Hogar, cargar los archivos, ejecutar el análisis y consultar sus resultados. Para conocer las fórmulas, límites y supuestos de cada indicador, consulte [Interpretación de resultados](./interpretacion_resultados.md).

## 1. Requisitos

- Windows, macOS o Linux.
- Python 3.11 o superior.
- Los cinco archivos CSV del análisis, con el esquema indicado en la sección 3.
- Conexión a Internet durante la primera instalación para descargar las librerías. Después, el análisis se ejecuta localmente.

Los archivos de datos no se envían a un servicio remoto. La aplicación se abre en el equipo local en `http://localhost:8501`. Consulte también [SECURITY.md](../SECURITY.md) para conocer los controles y límites de seguridad.

## 2. Iniciar la aplicación

### Windows

1. Abra la carpeta del proyecto.
2. Haga doble clic en `Iniciar_Windows.bat`.
3. En el primer inicio se crea un entorno de Python y se instalan las dependencias; puede tardar unos minutos.
4. Se abrirá el navegador en `http://localhost:8501`.
5. Mantenga abierta la ventana de consola mientras use la aplicación. Para detenerla, cierre esa ventana.

### macOS o Linux

Desde una terminal situada en la carpeta del proyecto, ejecute:

```bash
./iniciar.sh
```

El primer inicio también crea el entorno e instala las dependencias.

## 3. Preparar y cargar los archivos

La aplicación requiere los cinco archivos siguientes. Los encabezados deben corresponder al esquema de datos del proyecto; no cambie sus nombres ni elimine columnas requeridas.

| Archivo | Columnas requeridas |
|---|---|
| `consumos.csv` | `id_service`, `date`, `cons`, `injec`, `reactive_in`, `reactive_in_ex`, `reactive_cap`, `reactive_ex`, `ia`, `ib`, `ic`, `va`, `vb`, `vc` |
| `facturas.csv` | `id_service`, `id_account`, `date`, `date_expiration`, `date_payment`, `state`, `payment_value`, `concepts`, `platform_payments` |
| `dias_mora.csv` | `id_bill`, `due_date`, `days` |
| `fecha_pago.csv` | `id_bill`, `id_service` |
| `cuentas.csv` | `id_account`, `account_category`, `id_service` |

En el panel lateral:

1. Pulse **Cargar o reemplazar los CSV** y seleccione los cinco archivos.
2. Pulse **Guardar archivos**. La aplicación valida los nombres, el tamaño (máximo 50 MB por archivo) y algunos encabezados. El análisis revisa después el esquema completo.
3. Confirme que los cinco archivos aparecen como disponibles en la lista **Datos del reto**.

Los archivos se guardan por defecto en `data/raw/`. Si carga de nuevo un archivo con el mismo nombre, reemplaza la versión guardada de ese archivo. Si actualiza los datos, cargue el conjunto completo correspondiente y vuelva a ejecutar el análisis.

## 4. Ejecutar el análisis

Cuando los cinco archivos estén disponibles, pulse **▶ Ejecutar análisis**. La aplicación muestra el progreso y, si termina correctamente, informa el tiempo de ejecución y el número de hogares procesados.

El análisis valida y prepara los datos, calcula indicadores y recomendaciones, simula escenarios y genera resultados en `outputs/`. La duración depende del volumen y cobertura de los CSV.

Si los datos no cubren la fecha de inicio del programa CREG, la aplicación mostrará un aviso e indicará que el cálculo regulatorio se simuló con el periodo reciente disponible. Tenga en cuenta ese aviso al interpretar los resultados.

## 5. Consultar las pestañas

### Resumen ICE

Muestra el número de hogares, el ICE promedio, señales agregadas de reactiva y riesgo tarifario, y una tabla con puntaje y recomendaciones. Puede descargar la tabla con **Descargar tabla del ICE (CSV)**.

El ICE va de 0 a 100 y compara hogares dentro de los datos analizados. Una puntuación alta representa un comportamiento relativamente mejor según los componentes del índice; no es una calificación regulatoria ni una medida absoluta. Las bandas son:

- **Crítico:** menos de 40.
- **Vulnerable:** desde 40 y menos de 60.
- **En transición:** desde 60 y menos de 80.
- **Ejemplar:** 80 o más.

### Radiografía por hogar

Seleccione un hogar para consultar:

- consumo, ICE, probabilidad estimada de mora y estado CREG;
- curva horaria y usos finales estimados;
- señales de calidad eléctrica y perfil de autogeneración;
- productos sugeridos, la señal que los justifica y sus ahorros estimados;
- comparación del estado CREG actual y el escenario con el plan.

Abra **Ver la ficha completa** para leer el reporte del hogar. Use el botón para descargar esa ficha como HTML. Las alertas eléctricas son señales preventivas que requieren revisión; no confirman por sí solas una falla. Los usos finales y ahorros son estimaciones, no mediciones ni garantías.

### Simulador El Niño

Pruebe distintos valores de hogares, adopción del plan y efectividad estimada. La pestaña calcula hogares adoptantes, potencia estimada evitada en punta, energía ahorrada en seis meses y clientes en riesgo o vigilancia.

Los resultados son una extrapolación lineal del promedio de la muestra. Las acciones estructurales que requieren instalaciones se reportan aparte y no se incluyen en el ahorro de acciones inmediatas. El simulador sirve para explorar escenarios, no para presentar un impacto garantizado.

### Método y validación

Presenta la evaluación del modelo de mora, variables de mayor peso, comparación de los pesos del ICE, sensibilidad y auditoría de datos. Use esta pestaña para revisar la calidad y las limitaciones del resultado antes de comunicarlo.

## 6. Descargar y ubicar los resultados

- En el panel lateral, pulse **Fichas de los hogares (ZIP)** para descargar las fichas disponibles.
- La tabla también se puede descargar desde **Resumen ICE**.
- La ficha de un hogar individual se descarga desde **Radiografía por hogar**.
- Los archivos generados se guardan en `outputs/`; las fichas individuales y su índice HTML quedan en `outputs/fichas/`.

Si la aplicación informa que las salidas están incompletas o desactualizadas, ejecute de nuevo el análisis para regenerarlas.

## 7. Solución de problemas

| Situación | Qué hacer |
|---|---|
| Windows no encuentra Python | Instale Python 3.11 o superior y habilite **Add python.exe to PATH** durante la instalación. Después, vuelva a abrir `Iniciar_Windows.bat`. |
| La instalación inicial falla | Compruebe la conexión a Internet y vuelva a iniciar. Si persiste, conserve el mensaje de error de la consola para quien administre el equipo. |
| No se habilita el análisis | Verifique que los cinco CSV aparezcan disponibles y que estén guardados. |
| Se rechaza un archivo | Compruebe el nombre, que sea CSV, que no supere 50 MB y que tenga los encabezados requeridos. El ETL puede reportar columnas adicionales faltantes del esquema completo. |
| El análisis muestra un error | Lea el mensaje en la aplicación y en la ventana de consola. Revise que las fechas, estados de factura y relaciones entre identificadores sean válidos. Corrija la fuente y cargue los archivos actualizados. |
| El navegador no abre la aplicación | Abra `http://localhost:8501` manualmente. Si no responde, compruebe que la ventana de consola siga abierta y que el servidor haya iniciado correctamente. |
| Los resultados no corresponden a los archivos recién cargados | Pulse **▶ Ejecutar análisis** después de guardar los CSV. Las salidas anteriores no se recalculan automáticamente al cargar datos. |

## 8. Uso responsable de los resultados

- Revise el corte, la cobertura y las alertas de calidad antes de comparar hogares.
- Trate la probabilidad de mora, los usos NILM, los diagnósticos eléctricos y los ahorros como estimaciones con incertidumbre.
- No use una puntuación o probabilidad como única base para tomar decisiones sobre una persona.
- Verifique los supuestos regulatorios y comerciales antes de convertir un escenario en una promesa.
- Proteja los CSV y las fichas descargadas de acuerdo con las políticas de manejo de datos de su organización.
