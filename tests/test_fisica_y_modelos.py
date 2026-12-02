from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from radiografia import config, creg, ice, mora, nilm, portafolio


# ----------------------------------------------------------------- NILM físico
def _serie_con_impedancia(z_a: float, z_b: float, n: int = 5000, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    hora = np.arange(n) % 24
    v_red = 121 - 3 * np.sin(hora / 24 * 2 * np.pi)          # la red varía por hora
    ia, ib = rng.uniform(0, 20, n), rng.uniform(0, 20, n)
    return pd.DataFrame({
        "id_service": "X", "hora": hora,
        "va": v_red - z_a * ia + rng.normal(0, 0.5, n), "ia": ia,
        "vb": v_red - z_b * ib + rng.normal(0, 0.5, n), "ib": ib,
    })


@pytest.mark.parametrize(("z_a", "z_b"), [(0.10, 0.10), (0.12, 0.40), (0.05, 0.25)])
def test_impedancia_recupera_valor_conocido(z_a, z_b):
    df = _serie_con_impedancia(z_a, z_b)
    za = nilm.impedancia(df, "va", "ia").loc["X", "z"]
    zb = nilm.impedancia(df, "vb", "ib").loc["X", "z"]
    assert za == pytest.approx(z_a, abs=0.01)
    assert zb == pytest.approx(z_b, abs=0.01)


def test_impedancia_requiere_suficientes_lecturas():
    df = _serie_con_impedancia(0.1, 0.1, n=100)
    assert np.isnan(nilm.impedancia(df, "va", "ia").loc["X", "z"])


def test_tension_nominal():
    s = pd.Series([117.0, 217.0, 231.0, 239.0])
    assert nilm.tension_nominal(s).tolist() == [120.0, 220.0, 240.0, 240.0]


def test_usos_finales_cierran_balance(resultados):
    r, _ = resultados
    assert np.allclose(r["maestra"]["cierre_balance_pct"], 100.0)


# ----------------------------------------------------------------------- Mora
def test_panel_sin_fuga_temporal():
    """Una factura posterior en mora NO debe alterar las variables de las anteriores."""
    base = pd.DataFrame({
        "id_service": ["H"] * 4,
        "date": pd.to_datetime(["2026-01-10", "2026-02-10", "2026-03-10", "2026-04-10"]),
        "date_expiration": pd.to_datetime(["2026-01-20", "2026-02-20", "2026-03-20", "2026-04-20"]),
        "date_payment": pd.to_datetime(["2026-01-19", "2026-02-19", "2026-03-19", "2026-04-19"]),
        "state": "Pagada", "payment_value": 100.0, "kwh_facturado": 100.0,
        "cop_reactiva": 0.0, "cop_intereses_mora": 0.0, "pago_digital": False,
        "dias_mora_abierta": np.nan,
    })
    alterado = base.copy()
    alterado.loc[3, "date_payment"] = pd.Timestamp("2026-06-30")       # la última se paga tarde
    corte = pd.Timestamp("2026-09-14")
    a = mora.construir_panel(base, corte)
    b = mora.construir_panel(alterado, corte)
    assert a.loc[:3, mora.VARIABLES].equals(b.loc[:3, mora.VARIABLES])
    assert b.loc[3, "mora"] == 1 and a.loc[3, "mora"] == 0


def test_validacion_mora_reporta_referencia(resultados):
    r, _ = resultados
    v = r["validacion_mora"]
    assert {"GroupKFold por hogar", "Temporal (últimos 4 meses)"} <= set(v["validacion"])
    assert v["brier"].between(0, 1).all()


def test_probabilidades_en_rango(resultados):
    r, _ = resultados
    assert r["maestra"]["p_mora"].between(0, 1).all()


# ----------------------------------------------------------------------- CREG
def test_meta_respeta_piso_de_subsistencia():
    f = pd.DataFrame({
        "id_service": ["H"] * 8, "state": "Pagada",
        "date": pd.date_range("2026-01-05", periods=8, freq="30D"),
        "kwh_facturado": 30.0,                                           # 1 kWh/día, muy bajo
    })
    m = creg.meta_individual(f, pd.Timestamp("2026-09-01"))
    assert m.loc["H", "meta_kwh_dia"] == pytest.approx(config.SUBSISTENCIA_KWH_MES / 30)
    assert bool(m.loc["H", "meta_por_piso"])


def test_recargo_solo_sobre_110_por_ciento():
    metas = pd.DataFrame({"meta_kwh_dia": [5.0, 5.0]}, index=["A", "B"])
    dias = pd.date_range("2026-09-01", periods=30 * 24, freq="h")
    c = pd.concat([
        pd.DataFrame({"id_service": "A", "date": dias, "cons": 6.0 / 24}),   # 120 % de la meta
        pd.DataFrame({"id_service": "B", "date": dias, "cons": 5.2 / 24}),   # 104 %: neutral
    ])
    c["dia"] = c["date"].dt.normalize()
    s = creg.simular(c, metas, pd.Series({"A": 800.0, "B": 800.0}), pd.Timestamp("2026-09-01"))
    assert s.loc["A", "estado_creg"] == "Recargo"
    assert s.loc["B", "estado_creg"] == "Neutral"
    # (6 - 5.5) kWh/día * 30 días * 800 COP * 30 %
    assert s.loc["A", "recargo_cop_mes"] == pytest.approx(0.5 * 30 * 800 * 0.30, rel=1e-6)


# ------------------------------------------------------------------------ ICE
def test_ice_en_rango_y_bandas(resultados):
    r, _ = resultados
    t = r["maestra"]
    assert t["ICE"].between(0, 100).all()
    for s in ice.SUBINDICES:
        assert t[s].between(0, 100).all()
    assert set(t["banda_ICE"]) <= {b for *_, b in ice.BANDAS}


def test_escalar_respeta_sentido():
    s = pd.Series(np.arange(10.0))
    assert ice.escalar(s, +1).iloc[-1] > ice.escalar(s, +1).iloc[0]
    assert ice.escalar(s, -1).iloc[-1] < ice.escalar(s, -1).iloc[0]


def test_pesos_validados(resultados):
    r, _ = resultados
    comp = r["validacion_pesos_ice"]
    assert set(comp["metodo"]) == {"Entropía", "PCA (1a componente)"}


# ----------------------------------------------------------------- Portafolio
def test_maximo_tres_productos_y_con_senal(resultados):
    r, _ = resultados
    p = r["portafolio"]
    assert p.groupby("id_service").size().max() <= 3
    assert p["senal_origen"].str.len().gt(0).all()
    assert set(p["codigo"]) <= set(portafolio.PRODUCTOS)


def test_valor_kwh_respeta_subsidio():
    kwh_mes = pd.Series([200.0, 100.0])
    ahorro = pd.Series([50.0, 50.0])
    tarifa = pd.Series([800.0, 800.0])
    v = portafolio.valor_kwh_ahorrado(kwh_mes, ahorro, tarifa)
    assert v.iloc[0] == pytest.approx(50 * 800)                 # todo sobre subsistencia
    assert v.iloc[1] == pytest.approx(50 * 800 * 0.85)          # todo bajo subsistencia
