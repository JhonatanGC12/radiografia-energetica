"""Inferencia de estrato, subsidio y subsistencia por hogar desde sus facturas.

Así el modelo no queda amarrado a los 22 hogares del reto (todos estrato 3):
con otra base de clientes se infiere el tratamiento tarifario de cada uno.

Reglas (Ley 142 de 1994 y Res. CREG vigentes; valores típicos):
  * Subsidio ~60 % -> estrato 1; ~50 % -> estrato 2; ~15 % -> estrato 3
    (los topes de 60/50 % son máximos legales; se clasifica por cercanía).
  * Sin subsidio ni contribución -> estrato 4.
  * Con contribución (+20 %) -> estratos 5-6 (no se distinguen por factura; se
    reporta como 5, que en la app se muestra "5-6").
  * Subsistencia: el subsidio solo cubre hasta 130 o 173 kWh/mes (según
    altitud); se estima con las facturas que superan 180 kWh.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import config

SUBSIDIOS_REFERENCIA = {1: 0.60, 2: 0.50, 3: 0.15}
SUBSISTENCIAS = np.array([130.0, 173.0])
FACTOR_CREG = {1: 0.30, 2: 0.30, 3: 0.30, 4: 0.50, 5: 0.50, 6: 0.50}


def inferir(facturas: pd.DataFrame) -> pd.DataFrame:
    f = facturas[(facturas["state"] != "Cancelada") & (facturas["kwh_facturado"] > 0)
                 & (facturas["tarifa_kwh"] > 0)].copy()
    filas = []
    for h, g in f.groupby("id_service"):
        sub = -g["cop_subsidio"]
        con = g["cop_contribucion"]
        bajo = g[g["kwh_facturado"] <= 120]
        if (sub > 0).mean() >= 0.5:
            # Se estiman juntos subsidio y subsistencia: la subsistencia correcta es la que
            # hace el % de subsidio más estable entre facturas (menor coeficiente de variación).
            con_sub = g[sub > 0]
            mejor = None
            for s_cand in SUBSISTENCIAS:
                r = -con_sub["cop_subsidio"] / (np.minimum(con_sub["kwh_facturado"], s_cand) * con_sub["tarifa_kwh"])
                cv = float(r.std(ddof=0) / r.mean()) if r.mean() > 0 else np.inf
                # desempate: el % de subsidio debe parecerse a uno legal (60, 50 o 15 %)
                dist = min(abs(float(r.median()) - v) for v in SUBSIDIOS_REFERENCIA.values())
                puntaje = cv + dist
                if mejor is None or puntaje < mejor[0] - 1e-9:
                    mejor = (puntaje, float(s_cand), float(r.median()))
            _, subsist, pct = mejor
            if len(bajo) and (bajo["cop_subsidio"] < 0).any():       # con consumos bajos el % es exacto
                b = bajo[bajo["cop_subsidio"] < 0]
                pct = float(np.median(-b["cop_subsidio"] / (b["kwh_facturado"] * b["tarifa_kwh"])))
            estrato = min(SUBSIDIOS_REFERENCIA, key=lambda k: abs(SUBSIDIOS_REFERENCIA[k] - pct))
        elif (con > 0).mean() >= 0.5:
            pct, estrato, subsist = 0.0, 5, config.SUBSISTENCIA_KWH_MES
        else:
            pct, estrato, subsist = 0.0, 4, config.SUBSISTENCIA_KWH_MES
        filas.append({"id_service": h, "estrato_inferido": int(estrato),
                      "subsidio_pct": round(max(0.0, min(pct, 0.6)), 4),
                      "subsistencia_kwh": subsist,
                      "factor_creg": FACTOR_CREG[int(estrato)]})
    cols = ["estrato_inferido", "subsidio_pct", "subsistencia_kwh", "factor_creg"]
    return pd.DataFrame(filas, columns=["id_service", *cols]).set_index("id_service")


def completar(tabla: pd.DataFrame, indice: pd.Index) -> pd.DataFrame:
    """Rellena hogares sin facturas útiles con los valores por defecto (estrato 3)."""
    defecto = {"estrato_inferido": 3, "subsidio_pct": config.SUBSIDIO_ESTRATO3,
               "subsistencia_kwh": config.SUBSISTENCIA_KWH_MES,
               "factor_creg": config.CREG_FACTOR_ADICIONAL_E123}
    return tabla.reindex(indice).fillna(defecto)
