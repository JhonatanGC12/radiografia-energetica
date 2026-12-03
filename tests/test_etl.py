from __future__ import annotations

import shutil

import pandas as pd
import pytest

from radiografia import etl


def test_conceptos_triplicados_se_deduplican(datos_sinteticos):
    f = etl.cargar_facturas(datos_sinteticos / "facturas.csv")
    assert (f["factor_duplicacion"] == 3).all()
    # tras deduplicar, la suma de conceptos cuadra con el valor a pagar
    assert (f["descuadre"].abs() < 1).all()


def test_kwh_no_triplicado(datos_sinteticos):
    f = etl.cargar_facturas(datos_sinteticos / "facturas.csv")
    assert f["kwh_facturado"].between(70, 230).all()


def test_mora_se_une_por_hogar_y_vencimiento(datos_sinteticos):
    d = etl.cargar_todo(datos_sinteticos)
    abiertas = d["facturas"]["dias_mora_abierta"].notna()
    assert (d["facturas"].loc[abiertas, "state"] == "Pendiente").all()


@pytest.mark.parametrize("malicioso", [
    "__import__('os').system('echo hack')",
    "[x for x in ().__class__.__bases__]",
    "{'a': open('/etc/passwd').read()}",
])
def test_parser_no_ejecuta_codigo(malicioso):
    with pytest.raises((ValueError, SyntaxError, etl.DatosInvalidos)):
        etl._parsear_lista(malicioso)


def test_parser_rechaza_entradas_gigantes():
    with pytest.raises(etl.DatosInvalidos):
        etl._parsear_lista("[" + "1," * 20_000 + "]")


def test_parser_rechaza_estructura_inesperada():
    with pytest.raises(etl.DatosInvalidos):
        etl._parsear_lista("[1, 2, 3]")


def test_esquema_incompleto_falla_claro(tmp_path):
    pd.DataFrame({"id_service": ["H01"]}).to_csv(tmp_path / "consumos.csv", index=False)
    with pytest.raises(etl.DatosInvalidos, match="faltan columnas"):
        etl.cargar_consumos(tmp_path / "consumos.csv")


def test_directorio_sin_archivos_falla(tmp_path):
    with pytest.raises(FileNotFoundError):
        etl.verificar_directorio(tmp_path)


def test_consumos_sin_duplicados_ni_negativos(datos_sinteticos):
    c = etl.cargar_consumos(datos_sinteticos / "consumos.csv")
    assert not c.duplicated(["id_service", "date"]).any()
    assert (c[["cons", "ia", "ib"]] >= 0).all().all()


def test_cargar_todo_excluye_ami_y_facturas_posteriores_al_corte(datos_sinteticos, tmp_path):
    raw = tmp_path / "raw"
    shutil.copytree(datos_sinteticos, raw)
    consumos_path = raw / "consumos.csv"
    facturas_path = raw / "facturas.csv"
    consumos = pd.read_csv(consumos_path)
    lecturas_futuras = consumos.iloc[[0]].copy()
    lecturas_futuras["date"] = "2099-01-01 00:00:00"
    pd.concat([consumos, lecturas_futuras]).to_csv(consumos_path, index=False)
    facturas = pd.read_csv(facturas_path)
    facturas_futuras = facturas.iloc[[0]].copy()
    facturas_futuras["date"] = "2099-01-01"
    pd.concat([facturas, facturas_futuras]).to_csv(facturas_path, index=False)

    resultado = etl.cargar_todo(raw)
    limite = resultado["fecha_corte"].normalize()

    assert resultado["consumos"]["date"].dt.normalize().max() <= limite
    assert resultado["facturas"]["date"].dt.normalize().max() <= limite
