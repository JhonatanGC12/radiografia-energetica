"""Gemelo regulatorio de la Resolución CREG 101 120 de 2026 (pilar 5, El Niño).

Reproduce para cada hogar la meta individual del programa transitorio y
la compara con su consumo AMI de septiembre de 2026 (primer mes del programa):

  meta diaria = mediana de los consumos promedio diarios de los ciclos
                completos de los 12 meses previos (art. 6), con piso en la
                subsistencia para estratos 1-3; se exige >= 180 días de historia.
  > 110 % de la meta  -> cobro adicional de +30 % del CU (estratos 1-3) sobre
                         los kWh por encima del 110 %.
  < 90 % de la meta   -> consumo ahorrado reconocido, tope 30 % de la meta.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import config

CICLO_MIN, CICLO_MAX = 25, 35  # días de un ciclo de lectura "completo"


def inicio_programa(consumos: pd.DataFrame, minimo_dias: int = 7) -> tuple[pd.Timestamp, bool]:
    """Inicio real del programa si el AMI lo cubre; si no (datos de otro período),
    se simula "si el programa aplicara hoy" con los últimos 30 días medidos."""
    real = pd.Timestamp(config.CREG_INICIO)
    ultimo = consumos["date"].max().normalize()
    if (ultimo - real).days >= minimo_dias:
        return real, False
    return ultimo - pd.Timedelta(days=30), True


def meta_individual(facturas: pd.DataFrame, inicio: pd.Timestamp,
                    subsistencia_kwh: pd.Series | None = None) -> pd.DataFrame:
    f = facturas[facturas["state"] != "Cancelada"].sort_values(["id_service", "date"]).copy()
    f["dias_ciclo"] = f.groupby("id_service")["date"].diff().dt.days
    ventana = f[(f["date"] < inicio) & (f["date"] >= inicio - pd.DateOffset(months=12))]
    completos = ventana[ventana["dias_ciclo"].between(CICLO_MIN, CICLO_MAX)].copy()
    completos["kwh_dia"] = completos["kwh_facturado"] / completos["dias_ciclo"]
    g = completos.groupby("id_service")
    out = pd.DataFrame({
        "ciclos_validos": g.size(),
        "dias_historia": g["dias_ciclo"].sum(),
        "mediana_kwh_dia": g["kwh_dia"].median(),
    }).reindex(sorted(f["id_service"].unique()))
    if subsistencia_kwh is None:
        piso = pd.Series(config.SUBSISTENCIA_KWH_MES / 30, index=out.index)
    else:
        piso = (subsistencia_kwh.reindex(out.index).fillna(config.SUBSISTENCIA_KWH_MES) / 30)
    out["historia_suficiente"] = out["dias_historia"].fillna(0) >= config.CREG_MIN_DIAS_HISTORIA
    out["meta_kwh_dia"] = np.maximum(out["mediana_kwh_dia"].fillna(piso), piso)
    out["meta_por_piso"] = out["mediana_kwh_dia"].fillna(0) < piso
    return out


def simular(consumos: pd.DataFrame, metas: pd.DataFrame, tarifas: pd.Series,
            inicio: pd.Timestamp, estres_consumo: float = 0.0,
            factor: pd.Series | None = None) -> pd.DataFrame:
    """Compara el consumo AMI desde el inicio del programa contra la meta.

    `estres_consumo` permite proyectar El Niño (p. ej. 0,05 = +5 % por calor).
    """
    prog = consumos[consumos["date"] >= inicio]
    dias = prog.groupby("id_service")["dia"].nunique()
    kwh_dia = prog.groupby("id_service")["cons"].sum() / dias
    s = metas.copy()
    s["kwh_dia_programa"] = kwh_dia * (1 + estres_consumo)
    s["ratio_meta"] = s["kwh_dia_programa"] / s["meta_kwh_dia"]
    s["estado_creg"] = np.select(
        [s["ratio_meta"] > config.CREG_BANDA_ALTA, s["ratio_meta"] < config.CREG_BANDA_BAJA],
        ["Recargo", "Ahorro reconocido"], default="Neutral",
    )
    meta_mes = s["meta_kwh_dia"] * 30
    cons_mes = s["kwh_dia_programa"] * 30
    s["kwh_gravados_mes"] = (cons_mes - config.CREG_BANDA_ALTA * meta_mes).clip(lower=0)
    f = (factor.reindex(s.index).fillna(config.CREG_FACTOR_ADICIONAL_E123) if factor is not None
         else config.CREG_FACTOR_ADICIONAL_E123)
    s["recargo_cop_mes"] = s["kwh_gravados_mes"] * tarifas.reindex(s.index) * f
    s["kwh_ahorro_reconocido_mes"] = np.minimum(
        (config.CREG_BANDA_BAJA * meta_mes - cons_mes).clip(lower=0),
        config.CREG_TOPE_AHORRO * meta_mes,
    )
    s["kwh_para_salir_de_recargo"] = s["kwh_gravados_mes"]
    s["kwh_para_ganar_ahorro"] = (cons_mes - config.CREG_BANDA_BAJA * meta_mes).clip(lower=0)
    return s
