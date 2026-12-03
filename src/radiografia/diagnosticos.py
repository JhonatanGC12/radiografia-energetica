"""Diagnósticos de calidad eléctrica y perfil de autogeneración por hogar."""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import config, nilm

UMBRAL_HORAS_RECURRENTES_PCT = 5.0
UMBRAL_DESBALANCE_CORRIENTE_PCT = 20.0
UMBRAL_DIURNO_PCT = 0.38

FASES = (("A", "va", "ia"), ("B", "vb", "ib"), ("C", "vc", "ic"))
HORAS_DIURNAS = tuple(range(8, 17))


def calidad_electrica(consumos: pd.DataFrame, facturas: pd.DataFrame) -> pd.DataFrame:
    """Calcula señales técnicas auditables; no diagnostica una falla concluyente."""
    c = consumos.copy()
    c["reactiva_total"] = c["reactive_in"].fillna(0) + c["reactive_cap"].fillna(0)
    c["fp_hora"] = c["cons"] / np.hypot(c["cons"], c["reactiva_total"]).where(c["cons"] > 0)
    c["hora_motor"] = (
        (c["cons"] > 0) & (c["reactive_in"].fillna(0) / c["cons"].where(c["cons"] > 0) >= 0.40)
    )
    c["horas_reactive_ex"] = c["reactive_ex"].fillna(0) > 0
    c["horas_reactive_in_ex"] = c["reactive_in_ex"].fillna(0) > 0

    por_hogar = c.groupby("id_service")
    lecturas = por_hogar.size().rename("horas_analizadas")
    energia_activa = por_hogar["cons"].sum()
    energia_reactiva = por_hogar["reactiva_total"].sum()
    motor = c[c["hora_motor"]]
    motores_hogar = motor.groupby("id_service")
    energia_motor = motores_hogar["cons"].sum()
    reactiva_motor = motores_hogar["reactiva_total"].sum()
    fp_motor = energia_motor / np.hypot(energia_motor, reactiva_motor).where(energia_motor > 0)

    out = pd.DataFrame(index=lecturas.index)
    out["horas_analizadas"] = lecturas
    out["horas_reactive_ex"] = por_hogar["horas_reactive_ex"].sum()
    out["horas_reactive_in_ex"] = por_hogar["horas_reactive_in_ex"].sum()
    out["reactive_ex_horas_pct"] = 100 * out["horas_reactive_ex"] / lecturas
    out["reactive_in_ex_horas_pct"] = 100 * out["horas_reactive_in_ex"] / lecturas
    out["reactiva_total_kvarh"] = energia_reactiva
    out["reactiva_total_vs_activa"] = energia_reactiva / energia_activa.where(energia_activa > 0)
    out["factor_potencia_promedio"] = por_hogar["fp_hora"].mean()
    fp_total = energia_activa / np.hypot(energia_activa, energia_reactiva).where(energia_activa > 0)
    out["factor_potencia_total"] = fp_total
    out["horas_motor"] = motores_hogar.size().reindex(out.index, fill_value=0)
    out["factor_potencia_motores"] = fp_motor.reindex(out.index)

    fase_flags: dict[str, pd.Series] = {}
    tension_fuera = pd.Series(False, index=c.index)
    corrientes_activas: dict[str, pd.Series] = {}
    for nombre, columna_v, columna_i in FASES:
        activa = c[columna_v].fillna(0) > 0
        fase_flags[nombre] = activa.groupby(c["id_service"]).any()
        corrientes_activas[nombre] = c[columna_i].where(activa)
        mediana_v = c.loc[activa].groupby("id_service")[columna_v].median()
        if not mediana_v.empty:
            nominal = nilm.tension_nominal(mediana_v)
            nominal_hora = c["id_service"].map(nominal)
            tension_fuera |= activa & (
                (c[columna_v] < nominal_hora * (1 - config.V_TOLERANCIA))
                | (c[columna_v] > nominal_hora * (1 + config.V_TOLERANCIA))
            )

    fase_frame = pd.DataFrame(fase_flags).reindex(out.index, fill_value=False)
    out["fases_activas"] = fase_frame.apply(
        lambda fila: ",".join(f for f in fase_frame.columns if fila[f]), axis=1)
    out["fases_activas_num"] = fase_frame.sum(axis=1).astype(int)
    out["tipo_acometida"] = out["fases_activas_num"].map({
        0: "Sin dato", 1: "Monofásico", 2: "Bifásico", 3: "Trifásico",
    })

    lecturas_con_tension = c[[col_v for _, col_v, _ in FASES]].fillna(0).gt(0).any(axis=1)
    denominador_v = lecturas_con_tension.groupby(c["id_service"]).sum().reindex(out.index).clip(lower=1)
    out["horas_tension_fuera"] = tension_fuera.groupby(c["id_service"]).sum().reindex(out.index, fill_value=0)
    out["horas_tension_fuera_pct"] = 100 * out["horas_tension_fuera"] / denominador_v

    corrientes = pd.DataFrame(corrientes_activas)
    n_fases_corriente = corrientes.notna().sum(axis=1)
    media_corriente = corrientes.mean(axis=1)
    desviacion = corrientes.sub(media_corriente, axis=0).abs().max(axis=1)
    asimetria = 100 * desviacion / media_corriente.where(media_corriente > 0.1)
    horas_comparables = (n_fases_corriente >= 2) & (media_corriente > 0.1)
    desbalance = (asimetria > UMBRAL_DESBALANCE_CORRIENTE_PCT) & horas_comparables
    n_horas_comparables = horas_comparables.groupby(c["id_service"]).sum().reindex(out.index).clip(lower=1)
    out["corriente_asimetria_promedio_pct"] = (
        asimetria.where(horas_comparables).groupby(c["id_service"]).mean().reindex(out.index))
    out["horas_corriente_desbalance"] = desbalance.groupby(c["id_service"]).sum().reindex(
        out.index, fill_value=0)
    out["horas_corriente_desbalance_pct"] = (
        100 * out["horas_corriente_desbalance"] / n_horas_comparables)
    out.loc[out["fases_activas_num"] < 2, "corriente_asimetria_promedio_pct"] = np.nan

    if "cop_reactiva_exceso" in facturas:
        vigentes = facturas
        if "state" in facturas:
            vigentes = facturas[facturas["state"] == "Pagada"]
        reactiva_cop = vigentes.groupby("id_service")["cop_reactiva_exceso"].sum()
    else:
        reactiva_cop = pd.Series(dtype=float)
    out["cop_reactiva_exceso_historico"] = reactiva_cop.reindex(out.index).fillna(0)
    out["alerta_tecnica_preventiva"] = (
        (out["cop_reactiva_exceso_historico"] > 0)
        | (out["reactive_ex_horas_pct"] >= UMBRAL_HORAS_RECURRENTES_PCT)
        | (out["reactive_in_ex_horas_pct"] >= UMBRAL_HORAS_RECURRENTES_PCT)
        | (out["horas_tension_fuera_pct"] >= UMBRAL_HORAS_RECURRENTES_PCT)
        | (out["horas_corriente_desbalance_pct"] >= UMBRAL_HORAS_RECURRENTES_PCT)
    )
    out["diagnostico_calidad_electrica"] = out.apply(_texto_diagnostico, axis=1)
    return out


def _texto_diagnostico(fila: pd.Series) -> str:
    senales = []
    if fila["cop_reactiva_exceso_historico"] > 0:
        senales.append(f"sobrecosto pagado por reactiva ${fila['cop_reactiva_exceso_historico']:,.0f} COP")
    if fila["reactive_ex_horas_pct"] >= UMBRAL_HORAS_RECURRENTES_PCT:
        senales.append(f"reactive_ex > 0 en {fila['reactive_ex_horas_pct']:.1f}% de horas")
    if fila["reactive_in_ex_horas_pct"] >= UMBRAL_HORAS_RECURRENTES_PCT:
        senales.append(f"reactive_in_ex > 0 en {fila['reactive_in_ex_horas_pct']:.1f}% de horas")
    if fila["horas_tension_fuera_pct"] >= UMBRAL_HORAS_RECURRENTES_PCT:
        senales.append(f"tensión fuera de rango en {fila['horas_tension_fuera_pct']:.1f}% de horas")
    if fila["horas_corriente_desbalance_pct"] >= UMBRAL_HORAS_RECURRENTES_PCT:
        senales.append(
            f"desbalance de corriente > {UMBRAL_DESBALANCE_CORRIENTE_PCT:.0f}% "
            f"en {fila['horas_corriente_desbalance_pct']:.1f}% de horas comparables")
    return "; ".join(senales) if senales else "Sin alerta recurrente según los umbrales del análisis"


def perfil_autogeneracion(consumos: pd.DataFrame, facturas: pd.DataFrame) -> pd.DataFrame:
    """Clasifica el uso solar/diurno y adjunta liquidaciones de excedentes recientes."""
    c = consumos.copy()
    if "hora" not in c:
        c["hora"] = pd.to_datetime(c["date"]).dt.hour
    c["cons_diurno"] = c["cons"].where(c["hora"].isin(HORAS_DIURNAS), 0.0)
    c["cons_punta"] = c["cons"].where(c["hora"].isin(config.HORAS_PUNTA), 0.0)
    c["injec_solar"] = c["injec"].where(c["hora"].isin(HORAS_DIURNAS), 0.0)
    dias = c.groupby("id_service")["dia"].nunique().clip(lower=1)
    energia = c.groupby("id_service").agg(
        cons_total=("cons", "sum"),
        cons_diurno=("cons_diurno", "sum"),
        cons_punta=("cons_punta", "sum"),
        injec_solar=("injec_solar", "sum"),
        injec_total=("injec", "sum"),
    )
    out = pd.DataFrame(index=energia.index)
    out["consumo_diurno_kwh_mes"] = energia["cons_diurno"] * 30 / dias
    out["consumo_punta_nocturna_kwh_mes"] = energia["cons_punta"] * 30 / dias
    out["inyeccion_solar_kwh_mes"] = energia["injec_solar"] * 30 / dias
    out["inyeccion_total_kwh_mes"] = energia["injec_total"] * 30 / dias
    out["consumo_diurno_pct"] = energia["cons_diurno"] / energia["cons_total"].where(
        energia["cons_total"] > 0)
    promedio_diurno = energia["cons_diurno"] / (dias * len(HORAS_DIURNAS))
    promedio_punta = energia["cons_punta"] / (dias * len(config.HORAS_PUNTA))
    out["pico_punta_vs_diurno"] = promedio_punta / promedio_diurno.where(promedio_diurno > 0)
    es_prosumidor_punta = (
        (out["inyeccion_solar_kwh_mes"] > 0) & (out["pico_punta_vs_diurno"] > 1.0)
    )
    consumidor_diurno = (
        (out["inyeccion_solar_kwh_mes"] == 0) & (out["consumo_diurno_pct"] >= UMBRAL_DIURNO_PCT)
    )
    out["perfil_autogeneracion"] = np.select(
        [es_prosumidor_punta, consumidor_diurno],
        ["Prosumidor_Punta_Nocturna", "Consumidor_Diurno"],
        default="Consumo_Estandar",
    )

    f = facturas.copy()
    if "state" in f:
        f = f[f["state"] != "Cancelada"]
    if "date" in f:
        f = f.sort_values(["id_service", "date"])
    ultimas = f.groupby("id_service", sort=False).tail(1).set_index("id_service")
    columnas = (
        "kwh_exc1", "kwh_exc2", "tarifa_unitaria_exc1", "tarifa_unitaria_exc2",
        "cantidad_comercializacion_excedentes", "tarifa_comercializacion_excedentes",
        "cop_comercializacion_excedentes",
    )
    for columna in columnas:
        if columna in ultimas:
            out[columna] = ultimas[columna].reindex(out.index)
        else:
            out[columna] = np.nan
    out = out.rename(columns={
        "kwh_exc1": "kwh_exc1_ultima_factura",
        "kwh_exc2": "kwh_exc2_ultima_factura",
    })
    return out
