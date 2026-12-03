"""Parámetros del modelo.

Todo supuesto numérico vive aquí, con su fuente o justificación, para que
el jurado pueda auditarlo y EPM pueda recalibrarlo sin tocar la lógica.
"""

from __future__ import annotations

from dataclasses import dataclass, field

SEED = 42
VERSION_ESQUEMA_SALIDAS = 2

# Fecha de corte de facturación y mora (diccionario de datos, sección 1).
FECHA_CORTE = "2026-09-14"

# --- Bandas horarias ---------------------------------------------------------
HORAS_MADRUGADA = (1, 2, 3, 4)          # carga permanente: nadie cocina ni se ducha
HORAS_SOLARES = tuple(range(8, 17))     # 08:00-16:59, ventana útil fotovoltaica
HORAS_PUNTA = (18, 19, 20, 21)          # punta nocturna del SIN (pico de la curva del reto: 8 p. m.)

# --- Tarifa y subsidio (inferidos de facturas.csv) ----------------------------
# El subsidio observado es exactamente 15 % sobre los primeros 130 kWh/mes
# en los 22 hogares -> estrato 3, subsistencia de 130 kWh/mes (altitud > 1000 m).
SUBSISTENCIA_KWH_MES = 130.0
SUBSIDIO_ESTRATO3 = 0.15

# --- Resolución CREG 101 120 de 2026 (programa transitorio ante El Niño) --------
# Meta = mediana de los consumos promedio diarios de los ciclos completos de los
# 12 meses anteriores; piso = subsistencia para estratos 1-3 (art. 6).
# Banda neutral 90 %-110 %; sobre 110 % se cobra adicional (art. 10);
# bajo 90 % se reconoce ahorro, con tope del 30 % de la meta (art. 13).
CREG_INICIO = "2026-09-01"
CREG_BANDA_BAJA = 0.90
CREG_BANDA_ALTA = 1.10
CREG_FACTOR_ADICIONAL_E123 = 0.30       # +30 % del CU para estratos 1, 2 y 3
CREG_TOPE_AHORRO = 0.30
CREG_MIN_DIAS_HISTORIA = 180

# --- Calidad de potencia --------------------------------------------------------
# NTC 1340: tensión de servicio admisible ±10 % del valor nominal.
V_NOMINAL_FASE = 120.0
V_TOLERANCIA = 0.10

# --- Solar (supuestos conservadores, documentados) -----------------------------
# Supuesto conservador de horas sol pico para el Valle de Aburrá. Debe
# reemplazarse por el valor del Atlas de Radiación Solar IDEAM-UPME del municipio.
HSP_DIA = 4.2
RENDIMIENTO_SISTEMA = 0.78              # pérdidas de inversor, temperatura y suciedad

# --- Escalamiento a EPM (escenarios del aporte ante El Niño) -----------------------
# Parámetro editable: hogares residenciales a los que se extrapola la muestra.
HOGARES_EPM_ESCALA = 2_500_000
MESES_NINO = 6                          # vigencia inicial del programa CREG


@dataclass(frozen=True)
class Escenario:
    nombre: str
    adopcion: float                     # fracción de hogares que aplica el plan


ESCENARIOS: tuple[Escenario, ...] = (
    Escenario("Conservador", 0.10),
    Escenario("Base", 0.20),
    Escenario("Ambicioso", 0.35),
)


@dataclass(frozen=True)
class PesosICE:
    """Pesos estratégicos del ICE. Se validan contra entropía y PCA en ice.py."""

    eficiencia: float = 0.30
    punta: float = 0.20
    calidad: float = 0.20
    pago: float = 0.30

    def como_dict(self) -> dict[str, float]:
        return {
            "S_eficiencia": self.eficiencia,
            "S_punta": self.punta,
            "S_calidad": self.calidad,
            "S_pago": self.pago,
        }


@dataclass(frozen=True)
class Config:
    pesos: PesosICE = field(default_factory=PesosICE)
    seed: int = SEED
