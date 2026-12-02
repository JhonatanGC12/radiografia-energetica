"""Motor de portafolio: hasta 3 productos priorizados por hogar (pilar 4).

Cada recomendación nace de una señal medible (AMI o factura) y se cuantifica
en kWh/mes, COP/mes para el cliente, kW evitados en punta y valor para EPM.
Las reglas son tablas de datos (no if anidados) para poder auditarlas y
recalibrarlas sin tocar código.

Valoración del kWh: los hogares son estrato 3 con subsidio del 15 % sobre los
primeros 130 kWh. El ahorro se descuenta del consumo marginal: los kWh por
encima de la subsistencia valen tarifa plena; los de abajo, tarifa subsidiada.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import config

PRODUCTOS = {
    "EFICIENCIA": "Eficiencia energética (diagnóstico profundo)",
    "SOLAR": "Solar",
    "SOLAR_COMUNITARIA": "Solar comunitaria (VPP)",
    "SOLAR_BATERIAS": "Solar + Baterías",
    "EPM_A_TU_PUERTA": "EPM a tu puerta",
    "PREPAGO": "Energía prepago",
}

# Supuestos de efectividad (editables, documentados en docs/supuestos.md)
REDUCCION_MOTORES = 0.15          # mantenimiento o cambio de motores/compresores
CORRECCION_REACTIVA = 0.80        # fracción del cobro de reactiva evitable tras la revisión
DESCUENTO_VPP = 0.08              # beneficio sobre kWh suscritos a la planta virtual
DESPLAZAMIENTO_VPP = 0.15         # fracción del consumo en punta desplazable con señales VPP
COBERTURA_SOLAR = 0.80            # autoconsumo efectivo del bloque diurno


def valor_kwh_ahorrado(kwh_mes: pd.Series, ahorro_kwh: pd.Series, tarifa: pd.Series,
                      kwh_gravados: pd.Series | None = None, subsistencia: pd.Series | float | None = None,
                      subsidio_pct: pd.Series | float | None = None,
                      factor_creg: pd.Series | float | None = None) -> pd.Series:
    """COP/mes de reducir `ahorro_kwh` desde el consumo actual `kwh_mes`.

    Usa el estrato inferido de cada hogar (subsidio y subsistencia) e incluye el
    recargo CREG 101 120 evitado si el hogar está sobre el 110 % de su meta.
    """
    sub = config.SUBSISTENCIA_KWH_MES if subsistencia is None else subsistencia
    pct = config.SUBSIDIO_ESTRATO3 if subsidio_pct is None else subsidio_pct
    fac = config.CREG_FACTOR_ADICIONAL_E123 if factor_creg is None else factor_creg
    tramo_pleno = np.minimum(ahorro_kwh, (kwh_mes - sub).clip(lower=0))
    tramo_sub = (ahorro_kwh - tramo_pleno).clip(lower=0)
    valor = tramo_pleno * tarifa + tramo_sub * tarifa * (1 - pct)
    if kwh_gravados is not None:
        valor = valor + np.minimum(ahorro_kwh, kwh_gravados.fillna(0)) * tarifa * fac
    return valor


def _valor(t: pd.DataFrame, ahorro: pd.Series) -> pd.Series:
    return valor_kwh_ahorrado(t["kwh_mes"], ahorro, t["tarifa_kwh"], t["kwh_gravados_mes"],
                              t["subsistencia_kwh"], t["subsidio_pct"], t["factor_creg"])


@dataclass(frozen=True)
class Recomendacion:
    codigo: str
    elegible: pd.Series
    senal: pd.Series
    kwh_mes: pd.Series
    cop_cliente_mes: pd.Series
    kw_punta: pd.Series
    cop_epm_mes: pd.Series


def _fmt(x: float, nd: int = 0) -> str:
    return f"{x:,.{nd}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def candidatos(t: pd.DataFrame) -> list[Recomendacion]:
    """`t` es la tabla maestra por hogar (perfiles + NILM + mora + CREG)."""
    idx = t.index
    cero = pd.Series(0.0, index=idx)
    base_ref = t["base_kwh_h"].quantile(0.25)
    recs: list[Recomendacion] = []

    # 1) EFICIENCIA: carga permanente alta, motores, tendencia o presión CREG
    kwh_base = ((t["base_kwh_h"] - base_ref).clip(lower=0) * 24 * 30)
    kwh_mot = t["uso_motores_kwh_mes"] * REDUCCION_MOTORES
    kwh_ef = kwh_base + kwh_mot
    eleg = (t["base_pct"] >= 0.45) | (t["uso_motores_kwh_mes"] / t["kwh_mes"] >= 0.25) | (
        t["tendencia_pct"] >= 0.10) | (t["estado_creg"] == "Recargo")
    senal = t.apply(lambda r: (
        f"Carga permanente {_fmt(100 * r.base_pct)}% del consumo "
        f"({_fmt(r.base_kwh_h * 1000)} W día y noche); motores {_fmt(r.uso_motores_kwh_mes)} kWh/mes"), axis=1)
    recs.append(Recomendacion(
        "EFICIENCIA", eleg & (kwh_ef > 1), senal, kwh_ef,
        _valor(t, kwh_ef),
        (t["base_kwh_h"] - base_ref).clip(lower=0), cero))

    # 2) EPM A TU PUERTA: reactiva cobrada, red interna con impedancia anómala
    eleg = (t["reactiva_mes_cop"] >= 5000) | (t["z_asimetria"].fillna(1) >= 2) | (
        t["z_max_ohm"] >= 0.20) | (t["horas_tension_fuera_pct"] >= 0.05)
    senal = t.apply(lambda r: "; ".join(filter(None, [
        f"Paga ${_fmt(r.reactiva_mes_cop)}/mes de reactiva en exceso" if r.reactiva_mes_cop >= 5000 else "",
        (f"Fase B con {_fmt(r.z_asimetria, 1)}x la impedancia de la fase A "
         f"({_fmt(r.z_max_ohm, 2)} Ω): posible conexión floja")
        if r.z_asimetria == r.z_asimetria and r.z_asimetria >= 2 else "",
        f"Inversor inyecta reactiva capacitiva ({_fmt(r.ratio_capacitiva, 2)} kVArh/kWh)"
        if r.ratio_capacitiva >= 0.3 else "",
        f"Tensión fuera de rango {_fmt(100 * r.horas_tension_fuera_pct, 1)}% de las horas"
        if r.horas_tension_fuera_pct >= 0.05 else "",
    ])) or "Revisión preventiva de red interna", axis=1)
    recs.append(Recomendacion(
        "EPM_A_TU_PUERTA", eleg, senal, cero,
        t["reactiva_mes_cop"] * CORRECCION_REACTIVA, cero, cero))

    # 3) SOLAR: consumo diurno alto, sin paneles, capacidad de pago
    kwh_diurno = t["solar_pct"] * t["kwh_mes"]
    kwh_sol = kwh_diurno * COBERTURA_SOLAR
    eleg = (t["solar_pct"] >= 0.38) & (t["kwh_mes"] >= t["subsistencia_kwh"]) & (
        t["kwh_inyectado_mes"] < 1) & (t["p_mora"] < 0.5)
    kwp = kwh_diurno / 30 / (config.HSP_DIA * config.RENDIMIENTO_SISTEMA)
    senal = pd.Series([
        f"{_fmt(100 * s)}% del consumo ocurre con sol (8 a. m.-4 p. m.); sistema sugerido ~{_fmt(k, 1)} kWp"
        for s, k in zip(t["solar_pct"], kwp, strict=True)], index=idx)
    recs.append(Recomendacion(
        "SOLAR", eleg, senal, kwh_sol,
        _valor(t, kwh_sol), cero, cero))

    # 4) SOLAR + BATERÍAS: prosumidor que vende barato (Exc2) y compra caro en la noche
    kwh_bat = np.minimum(t["kwh_exc2_mes"].fillna(0), t["kw_punta"] * len(config.HORAS_PUNTA) * 30)
    margen = (t["tarifa_kwh"] - t["precio_exc2"].fillna(0)).clip(lower=0)
    eleg = t["kwh_inyectado_mes"] >= 1
    senal = t.apply(lambda r: (
        f"Inyecta {_fmt(r.kwh_inyectado_mes)} kWh/mes; vende excedentes Exc2 a "
        f"${_fmt(r.precio_exc2 if r.precio_exc2 == r.precio_exc2 else 0)}/kWh y compra en punta a "
        f"${_fmt(r.tarifa_kwh)}/kWh"), axis=1)
    recs.append(Recomendacion(
        "SOLAR_BATERIAS", eleg, senal, kwh_bat, kwh_bat * margen,
        kwh_bat / 30 / len(config.HORAS_PUNTA), cero))

    # 5) SOLAR COMUNITARIA / VPP: punta nocturna alta, sin capital para paneles propios
    kwh_vpp_punta = t["kw_punta"] * len(config.HORAS_PUNTA) * 30 * DESPLAZAMIENTO_VPP
    eleg = (t["punta_pct"] >= 0.22) & (t["kwh_inyectado_mes"] < 1)
    senal = t.apply(lambda r: (
        f"{_fmt(100 * r.punta_pct)}% del consumo en la punta 6-10 p. m. "
        f"({_fmt(r.kw_punta * 1000)} W promedio en punta)"), axis=1)
    recs.append(Recomendacion(
        "SOLAR_COMUNITARIA", eleg, senal, cero,
        DESCUENTO_VPP * t["tarifa_kwh"] * np.minimum(t["kwh_mes"], t["subsistencia_kwh"]),
        kwh_vpp_punta / 30 / len(config.HORAS_PUNTA), cero))

    # 6) PREPAGO: estrés de pago -> control del gasto y deuda sin intereses
    perdida_esperada = t["p_mora"] * t["intereses_mora_mes_cop"].clip(lower=0)
    eleg = (t["p_mora"] >= 0.5) | (t["dias_mora_abierta_max"] >= 60)
    senal = t.apply(lambda r: (
        f"Probabilidad de mora {_fmt(100 * r.p_mora)}%; {int(r.facturas_abiertas)} factura(s) abiertas "
        f"(máx. {int(r.dias_mora_abierta_max)} días)"), axis=1)
    recs.append(Recomendacion(
        "PREPAGO", eleg, senal, cero,
        t["intereses_mora_mes_cop"].clip(lower=0),
        cero, perdida_esperada + t["p_mora"] * t["factura_media_cop"] * 0.05))
    return recs


def recomendar(t: pd.DataFrame, max_productos: int = 3) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Devuelve (detalle largo de candidatos, top-N ancho por hogar)."""
    filas = []
    for r in candidatos(t):
        d = pd.DataFrame({
            "id_service": t.index,
            "codigo": r.codigo,
            "producto": PRODUCTOS[r.codigo],
            "elegible": r.elegible.to_numpy(),
            "senal_origen": r.senal.to_numpy(),
            "kwh_ahorro_mes": r.kwh_mes.to_numpy(),
            "cop_ahorro_cliente_mes": r.cop_cliente_mes.to_numpy(),
            "kw_evitados_punta": r.kw_punta.to_numpy(),
            "cop_valor_epm_mes": r.cop_epm_mes.to_numpy(),
        })
        filas.append(d)
    det = pd.concat(filas, ignore_index=True)
    num = ["kwh_ahorro_mes", "cop_ahorro_cliente_mes", "kw_evitados_punta", "cop_valor_epm_mes"]
    det[num] = det[num].fillna(0.0).clip(lower=0)
    # Prioridad = beneficio total en pesos (cliente + EPM) + valor del kW de punta evitado
    # en El Niño (cada kW en punta desplaza generación térmica cara).
    det["puntaje"] = (det["cop_ahorro_cliente_mes"] + det["cop_valor_epm_mes"]
                      + det["kw_evitados_punta"] * 30 * len(config.HORAS_PUNTA) * det["id_service"].map(
                          t["tarifa_kwh"]))
    det = det[det["elegible"]].sort_values(["id_service", "puntaje"], ascending=[True, False])
    det["prioridad"] = det.groupby("id_service").cumcount() + 1
    top = det[det["prioridad"] <= max_productos].reset_index(drop=True)
    return top, _ancho(top, t.index, max_productos)


def _ancho(top: pd.DataFrame, indice: pd.Index, n: int) -> pd.DataFrame:
    w = pd.DataFrame(index=indice)
    for k in range(1, n + 1):
        sel = top[top["prioridad"] == k].set_index("id_service")
        w[f"producto_{k}"] = sel["codigo"]
        w[f"senal_{k}"] = sel["senal_origen"]
    w = w.fillna("")
    agg = top.groupby("id_service")[["kwh_ahorro_mes", "cop_ahorro_cliente_mes", "kw_evitados_punta"]].sum()
    return w.join(agg).fillna({"kwh_ahorro_mes": 0, "cop_ahorro_cliente_mes": 0, "kw_evitados_punta": 0})
