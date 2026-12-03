"""El modelo debe funcionar con OTRA información del mismo esquema:
otro período, otros tamaños, pocos hogares, sin mora y otros estratos."""

from __future__ import annotations

import pandas as pd
import pytest

from radiografia import etl, pipeline, sintetico, tarifa


@pytest.mark.parametrize(("nombre", "kw"), [
    ("otro_periodo", dict(n_hogares=10, dias=400, inicio="2024-03-01")),
    ("tres_hogares", dict(n_hogares=3, dias=400, inicio="2025-08-01")),
    ("poca_historia", dict(n_hogares=6, dias=120, inicio="2026-05-15")),
    ("ids_tres_digitos", dict(n_hogares=120, dias=200, inicio="2026-03-01")),
])
def test_pipeline_con_otros_datos(tmp_path, nombre, kw):
    d = sintetico.generar(tmp_path / nombre, seed=3, **kw)
    r = pipeline.ejecutar(d, tmp_path / f"out_{nombre}")
    t = r["tabla_ice"]
    assert len(t) == kw["n_hogares"]
    assert t["ICE"].between(0, 100).all()
    assert t["consumo_vs_meta_creg"].notna().all(), "el gemelo CREG no debe quedar vacío"
    assert set(t["estado_creg_101120"]) <= {"Recargo", "Neutral", "Ahorro reconocido"}


def test_periodo_sin_programa_se_simula(tmp_path):
    d = sintetico.generar(tmp_path / "raw", n_hogares=6, dias=400, inicio="2024-03-01", seed=5)
    import json
    pipeline.ejecutar(d, tmp_path / "out")
    meta = json.loads((tmp_path / "out" / "metadatos.json").read_text(encoding="utf-8"))
    assert meta["creg_simulado"] is True


def test_inferencia_de_estrato(tmp_path):
    d = sintetico.generar(tmp_path / "raw", n_hogares=10, dias=400, seed=9)
    f = etl.cargar_facturas(d / "facturas.csv")
    inf = tarifa.inferir(f)
    esperado = pd.Series({f"H{k + 1:02d}": [1, 2, 3, 4, 5][k % 5] for k in range(10)})
    assert (inf["estrato_inferido"] == esperado.reindex(inf.index)).all()
    assert set(inf.loc[inf["estrato_inferido"] <= 3, "subsistencia_kwh"]) <= {130.0, 173.0}
    assert (inf.loc[inf["estrato_inferido"] >= 4, "factor_creg"] == 0.50).all()


def test_fecha_corte_se_infiere(datos_sinteticos):
    d = etl.cargar_todo(datos_sinteticos)
    assert d["fecha_corte"] == pd.Timestamp("2026-09-14")


def test_detecta_anomalias_sembradas(tmp_path):
    """Datos con 3 anomalías conocidas: la app debe encontrar las tres."""
    d = sintetico.generar(tmp_path / "raw", n_hogares=12, dias=420, inicio="2025-08-01", seed=21,
                          prosumidores=2, estratos_ciclo=6, facturas_desde_ami=True, anomalias=True)
    r = pipeline.ejecutar(d, tmp_path / "out")
    t, m = r["tabla_ice"], r["maestra"]
    assert "casi nulo" in str(t.loc["H12", "alerta_calidad_datos"])            # vivienda desocupada
    assert "medidor y factura" in str(t.loc["H11", "alerta_calidad_datos"])    # posible pérdida
    assert "EPM_A_TU_PUERTA" in t.loc["H10", ["producto_1", "producto_2", "producto_3"]].tolist()
    assert m.loc["H10", "fp_inductivo"] < 0.85                                  # reactiva alta
    assert "SOLAR_BATERIAS" in r["portafolio"].query("id_service == 'H01'")["codigo"].tolist()


def test_estratos_1_a_6_con_subsistencia_173(tmp_path):
    d = sintetico.generar(tmp_path / "raw", n_hogares=12, dias=400, seed=21, estratos_ciclo=6,
                          facturas_desde_ami=True)
    inf = tarifa.inferir(etl.cargar_facturas(d / "facturas.csv"))
    esperado = pd.Series({f"H{k + 1:02d}": min((k % 6) + 1, 5) for k in range(12)})   # 5 y 6 -> "5-6"
    assert (inf["estrato_inferido"] == esperado.reindex(inf.index)).all()
