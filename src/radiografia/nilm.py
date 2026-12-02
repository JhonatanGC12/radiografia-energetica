"""Rayos X eléctricos: NILM de baja frecuencia basado en física (pilar opcional).

Clave del método: en consumos.csv la energía (cons, reactive_*) es acumulada
en la hora, pero corriente y tensión (ia, ib, va, vb) son lecturas
instantáneas tomadas al cierre de la hora. Eso permite tres "radiografías":

1. Firma 240 V  - en acometidas bifásicas 120/240 V, un equipo de 240 V
   (ducha o calentador eléctrico, estufa) mueve la corriente de las dos fases a
   la vez. Correlación alta ia~ib => presencia de cargas de 240 V.
2. Impedancia de la red interna - con miles de pares simultáneos (V, I) se
   estima, controlando por la hora del día (la tensión de la red cambia por
   hora), la caída de tensión por amperio de cada fase: Z = -dV/dI (ohmios).
   Equivale a MCO con efectos fijos por hora, resuelto en forma cerrada
   (estimador "within": se centra V e I por hogar-hora), lo que lo hace
   vectorizable y lineal en el número de lecturas.
   Una fase con Z muy superior a la otra sugiere conexiones flojas o
   conductores subdimensionados -> revisión de red interna (EPM a tu puerta).
3. Tipo de carga por la reactiva - inductiva alta => motores/compresores;
   capacitiva => electrónica o inversores; factor de potencia ~1 en un pico
   => carga resistiva (ducha, plancha, estufa).

Son señales, no certezas: no hay etiquetas por aparato. Se valida la
coherencia (los usos suman exactamente el consumo medido) y la consistencia
física (potencia instantánea V·I correlaciona con la energía horaria).

Todo el módulo está vectorizado con operaciones agrupadas: no hay bucles por
hogar en Python, por lo que escala a millones de hogares procesando por lotes.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import config

V_ESTANDAR = np.array([120.0, 208.0, 220.0, 240.0])
MIN_LECTURAS_Z = 500

NOMBRES_USOS = {
    "uso_permanente_kwh_mes": "Permanente (nevera y equipos en espera)",
    "uso_resistivo_kwh_mes": "Resistivo potente (ducha, plancha, estufa)",
    "uso_motores_kwh_mes": "Motores (lavadora, bomba, compresor)",
    "uso_iluminacion_tv_kwh_mes": "Iluminación y TV (noche)",
    "uso_otros_kwh_mes": "Otros usos",
}


def tension_nominal(v_mediana: pd.Series) -> pd.Series:
    """Tensión nominal estándar más cercana a la mediana observada."""
    v = v_mediana.to_numpy(float)[:, None]
    return pd.Series(V_ESTANDAR[np.argmin(np.abs(V_ESTANDAR[None, :] - v), axis=1)],
                     index=v_mediana.index)


def _corr_agrupada(df: pd.DataFrame, a: str, b: str, clave: str = "id_service") -> pd.Series:
    """Correlación de Pearson por grupo, vectorizada."""
    g = df.groupby(clave)
    ma, mb = g[a].transform("mean"), g[b].transform("mean")
    da, db = df[a] - ma, df[b] - mb
    tmp = pd.DataFrame({clave: df[clave], "ab": da * db, "aa": da * da, "bb": db * db})
    s = tmp.groupby(clave)[["ab", "aa", "bb"]].sum()
    den = np.sqrt(s["aa"] * s["bb"])
    return (s["ab"] / den.where(den > 0)).astype(float)


def impedancia(df: pd.DataFrame, v: str, i: str) -> pd.DataFrame:
    """Z = -dV/dI con efectos fijos hogar x hora (estimador within) y su error estándar."""
    m = df[(df[v] > 50) & df[v].notna() & df[i].notna()][["id_service", "hora", v, i]]
    g = m.groupby(["id_service", "hora"])
    vc = m[v] - g[v].transform("mean")
    ic = m[i] - g[i].transform("mean")
    tmp = pd.DataFrame({"id_service": m["id_service"], "vi": vc * ic, "ii": ic * ic, "vv": vc * vc})
    s = tmp.groupby("id_service").agg(vi=("vi", "sum"), ii=("ii", "sum"), vv=("vv", "sum"),
                                      n=("vi", "size"))
    beta = s["vi"] / s["ii"].where(s["ii"] > 0)
    dof = (s["n"] - 25).clip(lower=1)                     # 24 efectos fijos + pendiente
    sigma2 = (s["vv"] - beta * s["vi"]) / dof
    se = np.sqrt(sigma2.clip(lower=0) / s["ii"].where(s["ii"] > 0))
    valido = (s["n"] >= MIN_LECTURAS_Z) & (np.sqrt(s["ii"] / s["n"]) >= 0.05)
    return pd.DataFrame({"z": (-beta).where(valido), "z_se": se.where(valido)})


def senales_fisicas(consumos: pd.DataFrame) -> pd.DataFrame:
    c = consumos
    g = c.groupby("id_service")
    dos_fases = ((c["ib"] > 0).groupby(c["id_service"]).mean() > 0.05) & (
        (c["vb"] > 50).groupby(c["id_service"]).mean() > 0.5)
    v_med = c[c["va"] > 50].groupby("id_service")["va"].median()
    v_nom = tension_nominal(v_med)

    za = impedancia(c, "va", "ia")
    zb = impedancia(c, "vb", "ib").where(dos_fases.reindex(za.index, fill_value=False))

    c2 = c.assign(p_inst=(c["va"] * c["ia"] + c["vb"] * c["ib"]) / 1000.0)
    coherencia = _corr_agrupada(c2, "p_inst", "cons")
    corr_ab = _corr_agrupada(c, "ia", "ib").where(dos_fases)

    vn = c["id_service"].map(v_nom)
    fuera = ((c["va"] < vn * (1 - config.V_TOLERANCIA)) | (c["va"] > vn * (1 + config.V_TOLERANCIA)))
    sums = g[["cons", "reactive_in", "reactive_cap", "reactive_ex"]].sum()
    dias = g["dia"].nunique()

    out = pd.DataFrame({
        "tension_nominal_v": v_nom,
        "dos_fases": dos_fases,
        "z_fase_a_ohm": za["z"],
        "z_fase_b_ohm": zb["z"],
        "corr_fases_ab": corr_ab,
        "fp_inductivo": sums["cons"] / np.hypot(sums["cons"], sums["reactive_in"]).where(sums["cons"] > 0),
        "ratio_capacitiva": sums["reactive_cap"] / sums["cons"].where(sums["cons"] > 0),
        "horas_reactiva_exceso_pct": (c["reactive_ex"] > 0).groupby(c["id_service"]).mean(),
        "kvarh_exceso_mes": sums["reactive_ex"] / (dias / 30),
        "horas_tension_fuera_pct": fuera.groupby(c["id_service"]).mean(),
        "coherencia_vi_energia": coherencia,
    })
    out["z_max_ohm"] = out[["z_fase_a_ohm", "z_fase_b_ohm"]].max(axis=1)
    zmin = out[["z_fase_a_ohm", "z_fase_b_ohm"]].min(axis=1)
    out["z_asimetria"] = (out["z_max_ohm"] / zmin.where(zmin > 0)).where(out["dos_fases"])
    out["firma_240v"] = (out["tension_nominal_v"] >= 200) | (out["corr_fases_ab"].fillna(0) >= 0.40)
    return out


def usos_finales(consumos: pd.DataFrame, base_kwh_h: pd.Series) -> pd.DataFrame:
    """Desagrega cada hora en usos estimados. Por construcción suman el total.

    Reglas físicas (umbral relativo a cada hogar, no global):
      - Carga permanente: min(cons, base del hogar) -> nevera, equipos en espera.
      - Del excedente sobre la base:
          * Resistivo potente: excedente en el P85 del hogar y reactiva
            inductiva / activa < 0,25 (FP ~1) -> ducha, plancha, estufa.
          * Motores: reactiva inductiva / activa >= 0,40 -> lavadora, bomba, compresor.
          * Iluminación y TV: resto entre 18:00 y 23:59.
          * Otros: resto (cocina menor, cargadores, uso diurno).
    """
    c = consumos
    base = c["id_service"].map(base_kwh_h).fillna(0.0)
    perm = np.minimum(c["cons"], base)
    exc = c["cons"] - perm
    q_ratio = (c["reactive_in"] / c["cons"].where(c["cons"] > 0)).fillna(0.0)
    p85 = exc.where(exc > 0).groupby(c["id_service"]).quantile(0.85)
    umbral = c["id_service"].map(p85)
    resistivo = (exc >= umbral.fillna(np.inf)) & (q_ratio < 0.25) & (exc > 0)
    motor = ~resistivo & (q_ratio >= 0.40) & (exc > 0)
    noche = ~resistivo & ~motor & (c["hora"] >= 18)
    otros = ~resistivo & ~motor & ~noche
    punta = c["hora"].isin(config.HORAS_PUNTA)

    t = pd.DataFrame({
        "id_service": c["id_service"],
        "uso_permanente_kwh_mes": perm,
        "uso_resistivo_kwh_mes": exc.where(resistivo, 0.0),
        "uso_motores_kwh_mes": exc.where(motor, 0.0),
        "uso_iluminacion_tv_kwh_mes": exc.where(noche, 0.0),
        "uso_otros_kwh_mes": exc.where(otros, 0.0),
        "resistivo_punta": exc.where(resistivo & punta, 0.0),
        "cons": c["cons"],
    })
    s = t.groupby("id_service").sum()
    dias = c.groupby("id_service")["dia"].nunique().clip(lower=1)
    usos = list(NOMBRES_USOS)
    out = s[usos].mul(30 / dias, axis=0)
    out["kw_resistivo_en_punta"] = s["resistivo_punta"] / dias / len(config.HORAS_PUNTA)
    out["kwh_mes_medido"] = s["cons"] * 30 / dias
    out["cierre_balance_pct"] = 100 * out[usos].sum(axis=1) / out["kwh_mes_medido"].where(
        out["kwh_mes_medido"] > 0)
    return out
