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
VALOR_KVARH_REFERENCIA = 300.0    # COP/kVArh: orden de magnitud observado en facturas del reto
DESCUENTO_VPP = 0.08              # beneficio sobre kWh suscritos a la planta virtual
DESPLAZAMIENTO_VPP = 0.15         # fracción del consumo en punta desplazable con señales VPP
COBERTURA_SOLAR = 0.80            # autoconsumo efectivo del bloque diurno
RIESGO_MORA_ALTO = 0.50
RELACION_PUNTA_DIURNO_BATERIA = 1.50
PRODUCTOS_GENERACION = {"SOLAR", "SOLAR_BATERIAS", "SOLAR_COMUNITARIA"}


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


def _columna(t: pd.DataFrame, nombre: str, defecto: float | bool | str = 0.0) -> pd.Series:
    valor = t.get(nombre)
    if isinstance(valor, pd.Series):
        return valor.reindex(t.index)
    return pd.Series(defecto, index=t.index)


def candidatos(t: pd.DataFrame) -> list[Recomendacion]:
    """`t` es la tabla maestra por hogar (perfiles + NILM + mora + CREG)."""
    idx = t.index
    cero = pd.Series(0.0, index=idx)
    base_ref = t["base_kwh_h"].quantile(0.25)
    alerta = _columna(t, "alerta_tecnica_preventiva", False).fillna(False).astype(bool)
    perfil = _columna(t, "perfil_autogeneracion", "Consumo_Estandar").fillna("Consumo_Estandar")
    p_mora = t["p_mora"].fillna(0)
    riesgo_alto = p_mora >= RIESGO_MORA_ALTO
    inyeccion = _columna(t, "inyeccion_solar_kwh_mes", 0).fillna(0)
    pico_diurno = _columna(t, "pico_punta_vs_diurno", 0).fillna(0)
    consumo_diurno = _columna(t, "consumo_diurno_kwh_mes", 0).fillna(0)
    consumo_punta = _columna(t, "consumo_punta_nocturna_kwh_mes", 0).fillna(
        t["kw_punta"] * len(config.HORAS_PUNTA) * 30)
    recs: list[Recomendacion] = []

    # 1) EFICIENCIA: carga permanente alta, motores, tendencia o presión CREG
    kwh_base = ((t["base_kwh_h"] - base_ref).clip(lower=0) * 24 * 30)
    kwh_mot = t["uso_motores_kwh_mes"] * REDUCCION_MOTORES
    kwh_ef = kwh_base + kwh_mot
    eleg = ((t["base_pct"] >= 0.45) | (t["uso_motores_kwh_mes"] / t["kwh_mes"] >= 0.25)
            | (t["tendencia_pct"] >= 0.10) | (t["estado_creg"] == "Recargo")
            | alerta | riesgo_alto)
    senal = t.apply(lambda r: (
        f"Carga permanente {_fmt(100 * r.base_pct)}% del consumo "
        f"({_fmt(r.base_kwh_h * 1000)} W día y noche); motores {_fmt(r.uso_motores_kwh_mes)} kWh/mes"), axis=1)
    if "diagnostico_calidad_electrica" in t:
        senal = senal.where(~alerta, t["diagnostico_calidad_electrica"])
    senal = senal.where(~riesgo_alto, "Riesgo alto de mora: diagnóstico de eficiencia sin inversión inicial")
    recs.append(Recomendacion(
        "EFICIENCIA", eleg, senal, kwh_ef,
        _valor(t, kwh_ef),
        (t["base_kwh_h"] - base_ref).clip(lower=0), cero))

    # 2) EPM A TU PUERTA: reactiva cobrada, red interna con impedancia anómala
    eleg = alerta | (t["reactiva_mes_cop"] >= 5000) | (t["z_asimetria"].fillna(1) >= 2) | (
        t["z_max_ohm"] >= 0.20) | (t["horas_tension_fuera_pct"] >= 5.0) | (t["fp_inductivo"] < 0.85)
    senal = t.apply(lambda r: "; ".join(filter(None, [
        f"Paga ${_fmt(r.reactiva_mes_cop)}/mes de reactiva en exceso" if r.reactiva_mes_cop >= 5000 else "",
        (f"Fase B con {_fmt(r.z_asimetria, 1)}x la impedancia de la fase A "
         f"({_fmt(r.z_max_ohm, 2)} Ω): posible conexión floja")
        if r.z_asimetria == r.z_asimetria and r.z_asimetria >= 2 else "",
        f"Inversor inyecta reactiva capacitiva ({_fmt(r.ratio_capacitiva, 2)} kVArh/kWh)"
        if r.ratio_capacitiva >= 0.3 else "",
        f"Factor de potencia bajo ({_fmt(r.fp_inductivo, 2)}): motores o compresores con desgaste"
        if r.fp_inductivo < 0.85 else "",
        f"Tensión fuera de rango {_fmt(r.horas_tension_fuera_pct, 1)}% de las horas"
        if r.horas_tension_fuera_pct >= 5.0 else "",
    ])) or "Revisión preventiva de red interna", axis=1)
    if "diagnostico_calidad_electrica" in t:
        senal = senal.where(~alerta, t["diagnostico_calidad_electrica"])
    # Valor: el cobro de reactiva evitable; si aún no se cobra pero el FP es bajo, el cobro
    # esperado según el exceso medido por el AMI (kVArh/mes x valor unitario típico).
    esperado = t["kvarh_exceso_mes"] * VALOR_KVARH_REFERENCIA
    valor_epm_puerta = pd.Series(
        np.maximum(t["reactiva_mes_cop"], esperado.where(t["fp_inductivo"] < 0.85, 0)),
        index=idx,
    ) * CORRECCION_REACTIVA
    recs.append(Recomendacion(
        "EPM_A_TU_PUERTA", eleg, senal, cero,
        valor_epm_puerta,
        cero, cero))

    # 3) SOLAR: consumo diurno alto, sin inyección y riesgo financiero controlado
    kwh_diurno = t["solar_pct"] * t["kwh_mes"]
    kwh_sol = kwh_diurno * COBERTURA_SOLAR
    eleg = ((perfil == "Consumidor_Diurno") & (t["kwh_mes"] >= t["subsistencia_kwh"])
            & (t["p_mora"] < RIESGO_MORA_ALTO))
    kwp = kwh_diurno / 30 / (config.HSP_DIA * config.RENDIMIENTO_SISTEMA)
    senal = pd.Series([
        f"{_fmt(100 * s)}% del consumo ocurre con sol (8 a. m.-4 p. m.); sistema sugerido ~{_fmt(k, 1)} kWp"
        for s, k in zip(t["solar_pct"], kwp, strict=True)], index=idx)
    recs.append(Recomendacion(
        "SOLAR", eleg, senal, kwh_sol,
        _valor(t, kwh_sol), cero, cero))

    # 4) SOLAR + BATERÍAS: usa excedentes existentes o generación solar dimensionada
    exc1 = _columna(t, "kwh_exc1_ultima_factura", 0).fillna(0)
    exc2 = _columna(t, "kwh_exc2_ultima_factura", 0).fillna(0)
    exc1 = exc1.where(exc1 > 0, _columna(t, "kwh_exc1_mes", 0).fillna(0))
    exc2 = exc2.where(exc2 > 0, t["kwh_exc2_mes"].fillna(0))
    prosumidor = inyeccion > 0
    energia_bateria_prosumidor = np.minimum(exc1 + exc2, consumo_punta)
    energia_bateria_nuevo = np.minimum(consumo_diurno * COBERTURA_SOLAR, consumo_punta)
    kwh_bat = energia_bateria_prosumidor.where(prosumidor, energia_bateria_nuevo)
    q_exc1 = exc1
    q_exc2 = exc2
    precio_exc1 = -_columna(t, "tarifa_unitaria_exc1", 0).fillna(0)
    precio_exc2 = -_columna(t, "tarifa_unitaria_exc2", 0).fillna(0)
    precio_exc2 = precio_exc2.where(precio_exc2 != 0, t["precio_exc2"].fillna(0))
    precio_venta = ((q_exc1 * precio_exc1 + q_exc2 * precio_exc2) /
                    (q_exc1 + q_exc2).where((q_exc1 + q_exc2) > 0)).fillna(0)
    margen = (t["tarifa_kwh"] - precio_venta).clip(lower=0).where(prosumidor, t["tarifa_kwh"])
    valor_cliente_bateria = pd.Series(
        np.where(prosumidor, kwh_bat * margen, _valor(t, kwh_bat)), index=idx)
    bateria_diurna = (perfil == "Consumidor_Diurno") & (pico_diurno >= RELACION_PUNTA_DIURNO_BATERIA)
    eleg = ((prosumidor & (kwh_bat > 0)) | (bateria_diurna & (kwh_bat > 0))) & ~riesgo_alto
    senal = t.apply(lambda r: (
        f"Inyección solar {_fmt(r.get('inyeccion_solar_kwh_mes', r.kwh_inyectado_mes))} kWh/mes; "
        f"excedentes Exc1/Exc2 {_fmt(r.get('kwh_exc1_ultima_factura', 0) or 0)} / "
        f"{_fmt(r.get('kwh_exc2_ultima_factura', 0) or 0)} kWh por factura; "
        f"pico punta/diurno {_fmt(r.get('pico_punta_vs_diurno', 0), 2)}x"), axis=1)
    recs.append(Recomendacion(
        "SOLAR_BATERIAS", eleg, senal, kwh_bat,
        valor_cliente_bateria,
        np.minimum(kwh_bat / 30 / len(config.HORAS_PUNTA), t["kw_punta"]), cero))

    # 5) SOLAR COMUNITARIA / VPP: flexibilidad de punta sin CAPEX individual
    kwh_vpp_punta = t["kw_punta"] * len(config.HORAS_PUNTA) * 30 * DESPLAZAMIENTO_VPP
    eleg = t["punta_pct"] >= 0.22
    senal = t.apply(lambda r: (
        f"{_fmt(100 * r.punta_pct)}% del consumo en la punta 6-10 p. m. "
        f"({_fmt(r.kw_punta * 1000)} W promedio en punta)"), axis=1)
    recs.append(Recomendacion(
        "SOLAR_COMUNITARIA", eleg, senal, cero,
        DESCUENTO_VPP * t["tarifa_kwh"] * np.minimum(t["kwh_mes"], t["subsistencia_kwh"]),
        kwh_vpp_punta / 30 / len(config.HORAS_PUNTA), cero))

    # 6) PREPAGO: estrés de pago -> control del gasto y deuda sin intereses
    perdida_esperada = t["p_mora"] * t["intereses_mora_mes_cop"].clip(lower=0)
    eleg = riesgo_alto | (t["dias_mora_abierta_max"] >= 60)
    senal = t.apply(lambda r: (
        f"Oferta voluntaria de control del gasto; probabilidad de mora {_fmt(100 * r.p_mora)}%; "
        f"{int(r.facturas_abiertas)} factura(s) abiertas "
        f"(máx. {int(r.dias_mora_abierta_max)} días)"), axis=1)
    recs.append(Recomendacion(
        "PREPAGO", eleg, senal, cero,
        t["intereses_mora_mes_cop"].clip(lower=0),
        cero, perdida_esperada + t["p_mora"] * t["factura_media_cop"] * 0.05))
    return recs


def recomendar(t: pd.DataFrame, max_productos: int = 3) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Selecciona paquetes compatibles y devuelve (detalle largo, resumen por hogar)."""
    if max_productos < 1:
        raise ValueError("max_productos debe ser >= 1")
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
    det = det[det["elegible"]]
    seleccionados = []
    for hogar, grupo in det.groupby("id_service", sort=False):
        fila = t.loc[hogar]
        codigos = set(grupo["codigo"])
        elegibles = grupo.set_index("codigo", drop=False)
        elegido: list[str] = []

        def agregar(codigo: str) -> None:
            if codigo in codigos and codigo not in elegido and len(elegido) < max_productos:
                elegido.append(codigo)

        riesgo_alto = float(fila["p_mora"]) >= RIESGO_MORA_ALTO
        alerta = bool(fila.get("alerta_tecnica_preventiva", False))
        perfil = str(fila.get("perfil_autogeneracion", "Consumo_Estandar"))

        if alerta:
            agregar("EPM_A_TU_PUERTA")
            if "EPM_A_TU_PUERTA" not in elegido:
                agregar("EFICIENCIA")
        if riesgo_alto:
            agregar("EFICIENCIA")
            agregar("PREPAGO")

        generaciones = codigos & PRODUCTOS_GENERACION
        if riesgo_alto:
            generaciones.discard("SOLAR")
            generaciones.discard("SOLAR_BATERIAS")
        recomendacion_generacion = ""
        if perfil == "Prosumidor_Punta_Nocturna":
            opciones = [c for c in ("SOLAR_BATERIAS", "SOLAR_COMUNITARIA") if c in generaciones]
            if opciones:
                recomendacion_generacion = max(
                    opciones,
                    key=lambda codigo: float(elegibles.loc[codigo, "kw_evitados_punta"])
                    * len(config.HORAS_PUNTA) * 30,
                )
        elif perfil == "Consumidor_Diurno":
            if "SOLAR_BATERIAS" in generaciones and float(fila.get("pico_punta_vs_diurno", 0)) >= (
                    RELACION_PUNTA_DIURNO_BATERIA):
                recomendacion_generacion = "SOLAR_BATERIAS"
            elif "SOLAR" in generaciones:
                recomendacion_generacion = "SOLAR"
        elif "SOLAR_COMUNITARIA" in generaciones:
            recomendacion_generacion = "SOLAR_COMUNITARIA"
        agregar(recomendacion_generacion)

        resto = grupo[~grupo["codigo"].isin(set(elegido) | PRODUCTOS_GENERACION)]
        if riesgo_alto:
            resto = resto[~resto["codigo"].isin({"SOLAR", "SOLAR_BATERIAS"})]
        for codigo in resto.sort_values("puntaje", ascending=False)["codigo"]:
            agregar(str(codigo))

        if elegido:
            paquete = elegibles.loc[elegido].copy()
            paquete = _netear_ahorros(paquete, fila)
            seleccionados.append(paquete)

    top = pd.concat(seleccionados, ignore_index=True) if seleccionados else det.iloc[0:0].copy()
    top["prioridad"] = top.groupby("id_service").cumcount() + 1
    top = top.reset_index(drop=True)
    return top, _ancho(top, t.index, max_productos)


def _netear_ahorros(paquete: pd.DataFrame, hogar: pd.Series) -> pd.DataFrame:
    """Resta solapamientos horarios y aplica el tope global de ahorro energético."""
    p = paquete.copy()
    por_codigo = p.set_index("codigo")
    total = max(float(hogar.get("kwh_mes", 0)), 0.0)
    ahorro_ef = float(por_codigo.at["EFICIENCIA", "kwh_ahorro_mes"]) if "EFICIENCIA" in por_codigo.index else 0.0
    fraccion_diurna = float(hogar.get("consumo_diurno_pct", hogar.get("solar_pct", 0)) or 0)
    fraccion_punta = float(hogar.get("punta_pct", 0) or 0)
    if "SOLAR" in por_codigo.index:
        dia = float(hogar.get("consumo_diurno_kwh_mes", total * fraccion_diurna) or 0)
        dia_disponible = max(dia - ahorro_ef * fraccion_diurna, 0.0)
        p.loc[p["codigo"] == "SOLAR", "kwh_ahorro_mes"] = dia_disponible * COBERTURA_SOLAR
    if "SOLAR_BATERIAS" in por_codigo.index:
        punta = float(hogar.get(
            "consumo_punta_nocturna_kwh_mes",
            float(hogar.get("kw_punta", 0)) * len(config.HORAS_PUNTA) * 30,
        ) or 0)
        punta_disponible = max(punta - ahorro_ef * fraccion_punta, 0.0)
        p.loc[p["codigo"] == "SOLAR_BATERIAS", "kwh_ahorro_mes"] = np.minimum(
            p.loc[p["codigo"] == "SOLAR_BATERIAS", "kwh_ahorro_mes"], punta_disponible)

    codigos_energia = {"EFICIENCIA", "SOLAR", "SOLAR_BATERIAS"}
    seleccion_energia = p["codigo"].isin(codigos_energia)
    bruto = float(p.loc[seleccion_energia, "kwh_ahorro_mes"].sum())
    limite = min(total, 0.35 * total)
    factor = min(1.0, limite / bruto) if bruto > 0 else 1.0
    p.loc[seleccion_energia, "kwh_ahorro_mes"] *= factor
    p.loc[seleccion_energia, "cop_ahorro_cliente_mes"] *= factor
    return p


def _ancho(top: pd.DataFrame, indice: pd.Index, n: int) -> pd.DataFrame:
    w = pd.DataFrame(index=indice)
    for k in range(1, n + 1):
        sel = top[top["prioridad"] == k].set_index("id_service")
        w[f"producto_{k}"] = sel["codigo"]
        w[f"senal_{k}"] = sel["senal_origen"]
    w = w.fillna("")
    w["paquete_recomendado_sin_redundancia"] = top.groupby("id_service")["codigo"].agg(" + ".join)
    agg = top.groupby("id_service")[[
        "kwh_ahorro_mes", "cop_ahorro_cliente_mes", "kw_evitados_punta", "cop_valor_epm_mes",
    ]].sum()
    w["paquete_recomendado_sin_redundancia"] = w["paquete_recomendado_sin_redundancia"].fillna("")
    return w.join(agg).fillna({
        "kwh_ahorro_mes": 0, "cop_ahorro_cliente_mes": 0, "kw_evitados_punta": 0,
        "cop_valor_epm_mes": 0,
    })
