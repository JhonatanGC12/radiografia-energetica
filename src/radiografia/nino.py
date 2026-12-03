"""Estrategia ante El Niño: plan por hogar y aporte agregado (pilar 5).

Entregables del reto: MW evitados en punta, GWh ahorrados y clientes en
riesgo por alza tarifaria. Se reportan para la muestra (22 hogares) y se
escalan a la base residencial de EPM con escenarios de adopción explícitos.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import config

DESPLAZAMIENTO_HABITO = 0.50   # fracción de la carga resistiva en punta que se mueve de hora
TOPE_AHORRO = 0.35             # ningún plan promete más del 35 % del consumo
TOPE_PUNTA = 0.20              # ni más del 20 % de su demanda en punta (conservador frente a programas reales)
ESTRES_CONSUMO_NINO = 0.05     # +5 % de consumo por calor (supuesto del escenario)


ESTRUCTURALES = ("SOLAR", "SOLAR_BATERIAS")   # requieren obra: no alcanzan la ventana de El Niño


def plan_por_hogar(t: pd.DataFrame, top_largo: pd.DataFrame, creg_estres: pd.DataFrame) -> pd.DataFrame:
    """Plan de El Niño: solo acciones desplegables en semanas (inmediatas).

    Las estructurales (paneles, baterías) se reportan aparte como potencial de
    mediano plazo para no inflar el aporte de la temporada seca.
    """
    p = pd.DataFrame(index=t.index)
    inmediatas = top_largo[~top_largo["codigo"].isin(ESTRUCTURALES)]
    estructurales = top_largo[top_largo["codigo"].isin(ESTRUCTURALES)]
    sum_inm = inmediatas.groupby("id_service")[["kwh_ahorro_mes", "kw_evitados_punta",
                                                "cop_ahorro_cliente_mes"]].sum().reindex(t.index).fillna(0)
    sum_est = estructurales.groupby("id_service")["kwh_ahorro_mes"].sum().reindex(t.index).fillna(0)
    p["kwh_ahorro_mes"] = np.minimum(sum_inm["kwh_ahorro_mes"], TOPE_AHORRO * t["kwh_mes"])
    p["kwh_estructural_mes"] = sum_est
    p["kw_habito_punta"] = t["kw_resistivo_en_punta"] * DESPLAZAMIENTO_HABITO
    p["kw_evitados_punta"] = np.minimum(sum_inm["kw_evitados_punta"] + p["kw_habito_punta"],
                                        TOPE_PUNTA * t["kw_punta"])
    p["cop_ahorro_mes"] = sum_inm["cop_ahorro_cliente_mes"]

    meta_mes = t["meta_kwh_dia"] * 30
    cons_post = t["kwh_dia_programa"] * 30 - p["kwh_ahorro_mes"]
    p["ratio_meta_actual"] = t["ratio_meta"]
    p["ratio_meta_con_plan"] = cons_post / meta_mes
    p["estado_creg_actual"] = t["estado_creg"]
    p["estado_creg_con_plan"] = np.select(
        [p["ratio_meta_con_plan"] > config.CREG_BANDA_ALTA, p["ratio_meta_con_plan"] < config.CREG_BANDA_BAJA],
        ["Recargo", "Ahorro reconocido"], default="Neutral")

    p["ratio_meta_nino"] = creg_estres["ratio_meta"].reindex(t.index)
    recargo_nino = p["ratio_meta_nino"] > config.CREG_BANDA_ALTA
    pago_fragil = t["p_mora"] >= 0.5
    p["riesgo_alza_tarifaria"] = np.select(
        [recargo_nino & pago_fragil, recargo_nino | pago_fragil],
        ["Alto", "Medio"], default="Bajo")
    p["recargo_nino_cop_mes"] = creg_estres["recargo_cop_mes"].reindex(t.index).fillna(0)
    return p


def aporte(plan: pd.DataFrame, kwh_mes: pd.Series) -> dict[str, pd.DataFrame]:
    n = len(plan)
    muestra = pd.DataFrame([{
        "hogares": n,
        "kW_evitados_punta": plan["kw_evitados_punta"].sum(),
        "MWh_ahorrados_6m": plan["kwh_ahorro_mes"].sum() * config.MESES_NINO / 1000,
        "MWh_potencial_solar_6m": plan["kwh_estructural_mes"].sum() * config.MESES_NINO / 1000,
        "ahorro_pct_consumo": 100 * plan["kwh_ahorro_mes"].sum() / kwh_mes.sum(),
        "clientes_riesgo_alto": int((plan["riesgo_alza_tarifaria"] == "Alto").sum()),
        "clientes_riesgo_medio": int((plan["riesgo_alza_tarifaria"] == "Medio").sum()),
        "en_recargo_hoy": int((plan["estado_creg_actual"] == "Recargo").sum()),
        "en_recargo_con_plan": int((plan["estado_creg_con_plan"] == "Recargo").sum()),
        "en_recargo_si_nino_sin_plan": int((plan["ratio_meta_nino"] > config.CREG_BANDA_ALTA).sum()),
    }])

    kw_hogar = plan["kw_evitados_punta"].mean()
    kwh_hogar = plan["kwh_ahorro_mes"].mean()
    alto_pct = (plan["riesgo_alza_tarifaria"] == "Alto").mean()
    medio_pct = (plan["riesgo_alza_tarifaria"] == "Medio").mean()
    consumo_hogar = kwh_mes.mean()
    filas = []
    for e in config.ESCENARIOS:
        hogares = config.HOGARES_EPM_ESCALA * e.adopcion
        filas.append({
            "escenario": e.nombre,
            "adopcion_pct": 100 * e.adopcion,
            "hogares_adoptantes": int(hogares),
            "MW_evitados_punta": hogares * kw_hogar / 1000,
            "GWh_ahorrados_6m": hogares * kwh_hogar * config.MESES_NINO / 1e6,
            # energía ahorrada expresada en hogares abastecidos durante los 6 meses
            "hogares_equivalentes_abastecidos": int(hogares * kwh_hogar / consumo_hogar) if consumo_hogar else 0,
            "clientes_riesgo_alto": int(config.HOGARES_EPM_ESCALA * alto_pct),
            "clientes_en_vigilancia": int(config.HOGARES_EPM_ESCALA * medio_pct),
        })
    return {"muestra": muestra.round(2), "escalado": pd.DataFrame(filas).round(1)}
