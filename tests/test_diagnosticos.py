from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from radiografia import diagnosticos, etl


def _lecturas(id_service: str, horas: list[int], consumo: float = 1.0,
              injec: float = 0.0) -> pd.DataFrame:
    fechas = pd.to_datetime([f"2026-09-01 {hora:02d}:00:00" for hora in horas])
    return pd.DataFrame({
        "id_service": id_service,
        "date": fechas,
        "hora": fechas.hour,
        "dia": fechas.normalize(),
        "cons": consumo,
        "injec": injec,
        "reactive_in": 0.5,
        "reactive_in_ex": 0.0,
        "reactive_cap": 0.5,
        "reactive_ex": 0.0,
        "va": 120.0,
        "vb": 0.0,
        "vc": 0.0,
        "ia": 10.0,
        "ib": 0.0,
        "ic": 0.0,
    })


def test_calidad_electrica_detecta_excesos_y_anomalias():
    c = _lecturas("H01", list(range(20)))
    c.loc[0, "va"] = 133.0
    c.loc[:1, "reactive_in_ex"] = 0.2
    c.loc[:2, "reactive_ex"] = 0.3
    f = pd.DataFrame({
        "id_service": ["H01", "H01", "H01"],
        "state": ["Pagada", "Pendiente", "Cancelada"],
        "cop_reactiva_exceso": [1250.0, 800.0, 400.0],
    })

    r = diagnosticos.calidad_electrica(c, f).loc["H01"]

    assert r["fases_activas"] == "A"
    assert r["tipo_acometida"] == "Monofásico"
    assert r["horas_reactive_ex"] == 3
    assert r["horas_reactive_in_ex"] == 2
    assert r["horas_tension_fuera_pct"] == 5.0
    assert r["factor_potencia_total"] == pytest.approx(1 / np.sqrt(2))
    assert r["factor_potencia_motores"] == pytest.approx(1 / np.sqrt(2))
    assert r["cop_reactiva_exceso_historico"] == 1250.0
    assert bool(r["alerta_tecnica_preventiva"])


def test_perfil_autogeneracion_clasifica_consumidor_prosumidor_y_estandar():
    c = pd.concat([
        _lecturas("H01", list(range(24)), consumo=2.0),
        _lecturas("H02", list(range(24)), consumo=1.0),
        _lecturas("H03", list(range(24)), consumo=1.0),
        _lecturas("H04", list(range(24)), consumo=1.0),
    ], ignore_index=True)
    c.loc[(c["id_service"] == "H01") & c["hora"].between(17, 20), "cons"] = 0.1
    c.loc[(c["id_service"] == "H02") & c["hora"].between(18, 21), "cons"] = 2.0
    c.loc[(c["id_service"] == "H02") & (c["hora"] == 12), "injec"] = 0.5
    c.loc[(c["id_service"] == "H03") & c["hora"].between(0, 23), "cons"] = 1.0
    c.loc[(c["id_service"] == "H04") & (c["hora"] == 12), "injec"] = 0.5

    f = pd.DataFrame({
        "id_service": ["H02"],
        "date": pd.to_datetime(["2026-09-01"]),
        "state": ["Pagada"],
        "kwh_exc1": [2.0],
        "kwh_exc2": [5.0],
        "tarifa_unitaria_exc1": [-100.0],
        "tarifa_unitaria_exc2": [-110.0],
        "cop_comercializacion_excedentes": [30.0],
    })

    r = diagnosticos.perfil_autogeneracion(c, f)

    assert r.loc["H01", "perfil_autogeneracion"] == "Consumidor_Diurno"
    assert r.loc["H02", "perfil_autogeneracion"] == "Prosumidor_Punta_Nocturna"
    assert r.loc["H03", "perfil_autogeneracion"] == "Consumo_Estandar"
    assert r.loc["H04", "perfil_autogeneracion"] == "Consumo_Estandar"
    assert r.loc["H02", "inyeccion_solar_kwh_mes"] > 0
    assert r.loc["H02", "kwh_exc1_ultima_factura"] == 2.0
    assert r.loc["H02", "kwh_exc2_ultima_factura"] == 5.0
    assert r.loc["H02", "tarifa_unitaria_exc2"] == -110.0
    assert r.loc["H02", "cop_comercializacion_excedentes"] == 30.0


def test_cargar_facturas_extrae_liquidacion_sin_triplicar(tmp_path):
    conceptos = [
        {"concept": "Energía reactiva en exceso", "quantity": 3, "unit_value": 5, "total": 15},
        {"concept": "Ajuste energía reactiva en exceso", "quantity": 1, "unit_value": 2, "total": 2},
        {"concept": "Excedentes autogeneración Exc1", "quantity": 2, "unit_value": -100, "total": -200},
        {"concept": "Excedentes autogeneración Exc2", "quantity": 5, "unit_value": -110, "total": -550},
        {"concept": "Comercialización excedentes autogeneración", "quantity": 1, "unit_value": 30,
         "total": 30},
    ]
    pd.DataFrame([{
        "id_service": "H01", "id_account": "A1", "date": "2026-09-01",
        "date_expiration": "2026-09-10", "date_payment": "2026-09-09", "state": "Pagada",
        "payment_value": -703, "concepts": str(conceptos * 3), "platform_payments": "[]",
    }]).to_csv(tmp_path / "facturas.csv", index=False)

    f = etl.cargar_facturas(tmp_path / "facturas.csv").iloc[0]

    assert f["cop_reactiva_exceso"] == 17
    assert f["kwh_exc1"] == 2
    assert f["kwh_exc2"] == 5
    assert f["tarifa_unitaria_exc1"] == -100
    assert f["tarifa_unitaria_exc2"] == -110
    assert f["cop_comercializacion_excedentes"] == 30

