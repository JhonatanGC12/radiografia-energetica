# Supuestos y parámetros

Todo valor numérico vive en `src/radiografia/config.py` o al inicio de cada módulo, para que se pueda auditar y recalibrar sin tocar la lógica.

| Parámetro | Valor | Fuente / justificación |
|---|---|---|
| Estrato | Inferido por hogar (`tarifa.py`); en el reto, 3 para los 22 | El subsidio es exactamente el 15 % sobre los primeros 130 kWh y no hay contribución |
| Consumo de subsistencia | Inferido por hogar: 130 o 173 kWh/mes | Tope del subsidio observado en las facturas de más de 180 kWh |
| Meta CREG | Mediana de consumos diarios de ciclos completos (25-35 días) de los 12 meses previos; piso = subsistencia; ≥ 180 días | Res. CREG 101 120 de 2026, art. 6 |
| Banda neutral / ahorro / recargo | 90 % – 110 %; tope de ahorro 30 % de la meta; +30 % del CU para estratos 1-3 | Res. CREG 101 120 de 2026, arts. 10 y 13 |
| Inicio del programa | 1 de septiembre de 2026 | Res. CREG 101 126 de 2026 |
| Tarifa por hogar | `unit_value` de "Energía activa" de su última factura | Dato propio de cada hogar, no una tarifa plana |
| Horas punta | 18:00-21:59 | Pico de la curva del reto (8 p. m.) |
| Carga permanente | P10 de 1-4 a. m. por mes; mediana entre meses | Robusto a noches atípicas |
| Tolerancia de tensión | ±10 % del nominal | NTC 1340 |
| Horas sol pico | 4,2 h/día | Supuesto conservador; reemplazar por el Atlas IDEAM-UPME del municipio |
| Rendimiento FV | 78 % | Pérdidas típicas de inversor, temperatura y suciedad |
| Reducción por EFICIENCIA | Carga permanente hasta el P25 de la muestra + 15 % de motores | Meta alcanzable que ya logra el 25 % de los hogares |
| Corrección de reactiva | 80 % del cobro actual | Revisión o compensación; parte del cobro puede persistir |
| VPP | 8 % de descuento sobre kWh suscritos; 15 % de la punta desplazable | Supuesto de diseño del producto |
| Desplazamiento por hábito | 50 % de la carga resistiva en punta | Mover la ducha o la plancha fuera de 6-10 p. m. |
| Estrés El Niño | +5 % de consumo | Escenario de calor; editable en el simulador |
| Hogares para escalar | 2.500.000 | Parámetro editable (base residencial aproximada) |
| Tope del plan | 35 % del consumo | Ningún plan promete más |
| Etiqueta de mora | Pago después del vencimiento, o vencida sin pagar a la fecha de corte | Definición operativa con intereses |
