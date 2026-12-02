"""Lógica del dashboard, separada de Streamlit para poder probarla.

El tablero solo lee las SALIDAS agregadas del pipeline (outputs/), nunca los
datos crudos de EPM.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from . import config, nilm

TABLAS = {
    "tabla_ice": True, "maestra": True, "portafolio": False, "plan_nino": True,
    "aporte_muestra": False, "aporte_escalado": False, "validacion_mora": False,
    "coeficientes_mora": False, "validacion_pesos_ice": False, "siluetas_clustering": False,
    "curvas_24h": True, "auditoria": True,
}


def cargar_salidas(out_dir: Path) -> dict:
    out_dir = Path(out_dir).resolve()
    faltan = [n for n in TABLAS if not (out_dir / f"{n}.csv").is_file()]
    if faltan:
        raise FileNotFoundError(
            f"Faltan salidas en {out_dir}: {faltan}. Ejecute primero: "
            "python -m radiografia.pipeline --data-dir data/raw --out outputs")
    r: dict = {}
    for nombre, con_indice in TABLAS.items():
        r[nombre] = pd.read_csv(out_dir / f"{nombre}.csv", index_col=0 if con_indice else None)
    r["curvas_24h"].columns = r["curvas_24h"].columns.astype(int)
    r["metadatos"] = json.loads((out_dir / "metadatos.json").read_text(encoding="utf-8"))
    return r


def curva_larga(r: dict, hogar: str) -> pd.DataFrame:
    c = r["curvas_24h"].loc[hogar]
    base = float(r["maestra"].loc[hogar, "base_kwh_h"])
    return pd.DataFrame({"hora": c.index.astype(int), "kWh por hora": c.values, "carga_permanente": base,
                         "franja": ["Punta" if h in config.HORAS_PUNTA else "Fuera de punta" for h in c.index]})


def usos_hogar(r: dict, hogar: str) -> pd.DataFrame:
    fila = r["maestra"].loc[hogar]
    return pd.DataFrame({"uso": list(nilm.NOMBRES_USOS.values()),
                         "kWh/mes": [float(fila[c]) for c in nilm.NOMBRES_USOS]}).sort_values(
        "kWh/mes", ascending=False)


def simular_nino(plan: pd.DataFrame, hogares: int, adopcion: float, factor_efectividad: float = 1.0
                 ) -> dict[str, float]:
    """Simulador en vivo: escala el promedio por hogar de la muestra."""
    if not 0 <= adopcion <= 1:
        raise ValueError("adopcion debe estar entre 0 y 1")
    if hogares < 0:
        raise ValueError("hogares debe ser >= 0")
    n = hogares * adopcion
    kw = plan["kw_evitados_punta"].mean() * factor_efectividad
    kwh = plan["kwh_ahorro_mes"].mean() * factor_efectividad
    riesgo = (plan["riesgo_alza_tarifaria"] != "Bajo").mean()
    return {
        "hogares_adoptantes": n,
        "MW_evitados_punta": n * kw / 1000,
        "GWh_ahorrados_6m": n * kwh * config.MESES_NINO / 1e6,
        "clientes_en_riesgo": hogares * riesgo,
    }
