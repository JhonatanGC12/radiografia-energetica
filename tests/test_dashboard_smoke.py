"""Pruebas de humo de la aplicación: ejecutan el script completo con Streamlit
y Altair simulados para detectar errores de nombres, columnas o tipos."""

from __future__ import annotations

import io
import runpy
import shutil
import sys
import zipfile
from pathlib import Path
from unittest import mock

import pandas as pd
import pytest

from radiografia import tablero

RAIZ = Path(__file__).resolve().parents[1]


def _streamlit_falso() -> mock.MagicMock:
    st = mock.MagicMock(name="streamlit")
    st.cache_data = mock.MagicMock(side_effect=lambda **_: (lambda f: f))
    # columnas, pestañas y sidebar se comportan como el propio st (heredan los side_effect)
    st.columns.side_effect = lambda spec, **_: [st] * (spec if isinstance(spec, int) else len(spec))
    st.tabs.side_effect = lambda nombres: [st] * len(nombres)
    st.sidebar = st
    st.selectbox.side_effect = lambda label, opciones, index=0, **_: opciones[index]
    st.slider.side_effect = lambda label, lo, hi, valor, paso=None, **_: valor
    st.number_input.side_effect = lambda label, lo, hi, valor, paso=None, **_: valor
    st.file_uploader.return_value = None
    st.button.return_value = False
    st.stop.side_effect = SystemExit("st.stop")
    return st


def _correr(st) -> None:
    modulos = {"streamlit": st, "streamlit.components": st.components,
               "streamlit.components.v1": st.components.v1, "altair": mock.MagicMock(name="altair")}
    with mock.patch.dict(sys.modules, modulos):
        runpy.run_path(str(RAIZ / "app" / "dashboard.py"), run_name="__main__")


def test_dashboard_con_resultados(resultados, datos_sinteticos, monkeypatch):
    _, out = resultados
    st = _streamlit_falso()
    monkeypatch.delattr(tablero, "fila_hogar")
    monkeypatch.setenv("RADIOGRAFIA_OUT", str(out))
    monkeypatch.setenv("RADIOGRAFIA_DATA", str(datos_sinteticos))
    monkeypatch.setenv("RADIOGRAFIA_DEMO_SINTETICA", "1")
    _correr(st)
    st.error.assert_not_called()
    assert any("datos son sintéticos" in str(c.args[0]) for c in st.warning.call_args_list)
    assert st.altair_chart.call_count >= 5
    st.download_button.assert_called()
    st.components.v1.html.assert_called_once()          # la ficha se ve dentro de la app


def test_dashboard_sin_resultados_muestra_bienvenida(tmp_path, monkeypatch):
    st = _streamlit_falso()
    monkeypatch.setenv("RADIOGRAFIA_OUT", str(tmp_path / "vacio"))
    monkeypatch.setenv("RADIOGRAFIA_DATA", str(tmp_path / "sin_datos"))
    with pytest.raises(SystemExit):
        _correr(st)
    st.error.assert_not_called()
    assert any("Ejecutar análisis" in str(c.args[0]) for c in st.info.call_args_list)


def test_boton_ejecuta_y_genera_salidas(datos_sinteticos, tmp_path, monkeypatch):
    st = _streamlit_falso()
    st.button.side_effect = lambda etiqueta, **_: "Ejecutar" in etiqueta
    out = tmp_path / "salidas_app"
    monkeypatch.setenv("RADIOGRAFIA_OUT", str(out))
    monkeypatch.setenv("RADIOGRAFIA_DATA", str(datos_sinteticos))
    _correr(st)
    st.error.assert_not_called()
    assert tablero.salidas_listas(out)


# ------------------------------------------------------ carga segura de archivos
def test_guardar_archivos_valida(tmp_path):
    ok = b"id_bill,id_service\nF1,H1\n"
    assert tablero.guardar_archivos([("Fecha_Pago.csv", ok)], tmp_path) == ["fecha_pago.csv"]
    assert (tmp_path / "fecha_pago.csv").read_bytes() == ok


@pytest.mark.parametrize("nombre", ["../../evil.csv", "otro.csv", "consumos.csv.exe"])
def test_guardar_archivos_rechaza_nombres(tmp_path, nombre):
    with pytest.raises(ValueError):
        tablero.guardar_archivos([(nombre, b"id_bill,id_service\n")], tmp_path)
    assert not any(tmp_path.iterdir())


def test_guardar_archivos_rechaza_encabezado(tmp_path):
    with pytest.raises(ValueError, match="encabezado"):
        tablero.guardar_archivos([("cuentas.csv", b"a,b,c\n1,2,3\n")], tmp_path)


def test_zip_fichas(resultados):
    _, out = resultados
    assert tablero.zip_fichas(out)[:2] == b"PK"


def test_zip_fichas_excluye_hogares_que_no_estan_en_la_tabla(resultados, tmp_path):
    r, out = resultados
    copia = tmp_path / "salidas"
    copia.mkdir()
    shutil.copy2(out / "tabla_ice.csv", copia / "tabla_ice.csv")
    shutil.copytree(out / "fichas", copia / "fichas")
    (copia / "fichas" / "ficha_H999.html").write_text("obsoleta", encoding="utf-8")

    with zipfile.ZipFile(io.BytesIO(tablero.zip_fichas(copia))) as archivo:
        nombres = {Path(nombre).name for nombre in archivo.namelist()}

    esperados = {"index.html"} | {f"ficha_{hogar}.html" for hogar in r["tabla_ice"].index}
    assert nombres == esperados


def test_salidas_completan_fases_desde_diagnostico_si_maestra_no_las_tiene(resultados, tmp_path):
    _, out = resultados
    copia = tmp_path / "salidas_legacy"
    shutil.copytree(out, copia)
    maestra = pd.read_csv(copia / "maestra.csv")
    maestra.drop(columns=["fases_activas"]).to_csv(copia / "maestra.csv", index=False)

    assert tablero.salidas_listas(copia)
    cargadas = tablero.cargar_salidas(copia)
    assert "fases_activas" in cargadas["maestra"]
    assert cargadas["maestra"]["fases_activas"].equals(
        cargadas["diagnostico_electrico"]["fases_activas"])


def test_fila_hogar_usa_diagnostico_si_maestra_y_tabla_ice_son_antiguas(resultados):
    r, _ = resultados
    hogar = r["diagnostico_electrico"].index[0]
    r["maestra"] = r["maestra"].drop(columns=["fases_activas", "tipo_acometida"])
    r["tabla_ice"] = r["tabla_ice"].drop(columns=["fases_activas", "tipo_acometida"])

    fila = tablero.fila_hogar(r, hogar)

    assert fila["fases_activas"] == r["diagnostico_electrico"].loc[hogar, "fases_activas"]
    assert fila["tipo_acometida"] == r["diagnostico_electrico"].loc[hogar, "tipo_acometida"]
