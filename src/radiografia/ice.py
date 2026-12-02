"""Índice de Comportamiento Energético (ICE) 0-100 (pilar 3).

Cuatro subíndices, todos "más alto = mejor":
  S_eficiencia  carga permanente, consumo vs. meta CREG y tendencia.
  S_punta       peso de la punta nocturna y factor de carga.
  S_calidad     factor de potencia, reactiva cobrada, impedancia y tensión.
  S_pago        probabilidad de mora y mora abierta.

Normalización: min-max winsorizado entre P5 y P95 de la muestra para que un
hogar atípico no comprima a los demás. Los pesos estratégicos se contrastan
con pesos objetivos (entropía de Shannon y primera componente principal) y
con un análisis de sensibilidad Monte Carlo.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from . import config

SUBINDICES = ["S_eficiencia", "S_punta", "S_calidad", "S_pago"]
BANDAS = [(0, 40, "Crítico"), (40, 60, "Vulnerable"), (60, 80, "En transición"), (80, 101, "Ejemplar")]

# (columna, sentido): +1 si más es mejor, -1 si más es peor
COMPONENTES: dict[str, list[tuple[str, int]]] = {
    "S_eficiencia": [("base_pct", -1), ("ratio_meta", -1), ("tendencia_pct", -1)],
    "S_punta": [("punta_pct", -1), ("factor_carga", +1)],
    "S_calidad": [("fp_inductivo", +1), ("reactiva_pct_factura", -1),
                  ("z_max_ohm", -1), ("horas_tension_fuera_pct", -1)],
    "S_pago": [("p_mora", -1), ("dias_mora_abierta_max", -1), ("facturas_abiertas", -1)],
}


def escalar(serie: pd.Series, sentido: int) -> pd.Series:
    s = serie.astype(float)
    lo, hi = np.nanpercentile(s, 5), np.nanpercentile(s, 95)
    if not np.isfinite(lo) or hi - lo < 1e-12:
        return pd.Series(50.0, index=s.index)
    z = ((s.clip(lo, hi) - lo) / (hi - lo)).fillna(0.5)
    return 100 * (z if sentido > 0 else 1 - z)


def banda(valor: float) -> str:
    for lo, hi, nombre in BANDAS:
        if lo <= valor < hi:
            return nombre
    return "Crítico"


def subindices(tabla: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame(index=tabla.index)
    for nombre, comps in COMPONENTES.items():
        out[nombre] = pd.concat([escalar(tabla[c], s) for c, s in comps], axis=1).mean(axis=1)
    return out


def calcular_ice(sub: pd.DataFrame, pesos: dict[str, float]) -> pd.Series:
    w = pd.Series(pesos)[SUBINDICES]
    w = w / w.sum()
    return (sub[SUBINDICES] * w).sum(axis=1)


def pesos_entropia(sub: pd.DataFrame) -> dict[str, float]:
    p = sub[SUBINDICES].clip(lower=1e-9)
    p = p / p.sum()
    e = -(p * np.log(p)).sum() / np.log(len(p))
    d = 1 - e
    return (d / d.sum()).to_dict()


def pesos_pca(sub: pd.DataFrame) -> dict[str, float]:
    x = sub[SUBINDICES].to_numpy(float)
    x = (x - x.mean(0)) / x.std(0, ddof=0).clip(min=1e-9)
    _, _, vt = np.linalg.svd(x, full_matrices=False)
    cargas = np.abs(vt[0])
    return dict(zip(SUBINDICES, cargas / cargas.sum(), strict=True))


def validar_pesos(sub: pd.DataFrame, pesos: dict[str, float], seed: int = config.SEED,
                  n_sim: int = 2000, delta: float = 0.05) -> dict:
    base = calcular_ice(sub, pesos)
    comparacion = []
    for nombre, w in (("Entropía", pesos_entropia(sub)), ("PCA (1a componente)", pesos_pca(sub))):
        rho = spearmanr(base, calcular_ice(sub, w)).statistic
        comparacion.append({"metodo": nombre, **{k: round(v, 3) for k, v in w.items()},
                            "spearman_vs_estrategico": round(float(rho), 3)})

    rng = np.random.default_rng(seed)
    banda_base = base.map(banda)
    estables = np.zeros(len(sub))
    rhos = []
    for _ in range(n_sim):
        ruido = {k: max(0.01, v + rng.uniform(-delta, delta)) for k, v in pesos.items()}
        sim = calcular_ice(sub, ruido)
        estables += (sim.map(banda) == banda_base).to_numpy()
        rhos.append(spearmanr(base, sim).statistic)
    return {
        "comparacion": pd.DataFrame(comparacion),
        "estabilidad_banda_pct": pd.Series(100 * estables / n_sim, index=sub.index).round(1),
        "spearman_min_sensibilidad": round(float(np.min(rhos)), 3),
        "spearman_medio_sensibilidad": round(float(np.mean(rhos)), 3),
    }
