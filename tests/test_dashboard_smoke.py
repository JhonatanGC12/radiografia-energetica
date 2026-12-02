"""Pruebas de humo de la aplicación: ejecutan el script completo con Streamlit
y Altair simulados para detectar errores de nombres, columnas o tipos."""

from __future__ import annotations

import runpy
import sys
from pathlib import Path
from unittest import mock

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
    with mock.patch.dict(sys.modules, {"streamlit": st, "altair": mock.MagicMock(name="altair")}):
        runpy.run_path(str(RAIZ / "app" / "dashboard.py"), run_name="__main__")


def test_dashboard_con_resultados(resultados, datos_sinteticos, monkeypatch):
    _, out = resultados
    st = _streamlit_falso()
    monkeypatch.setenv("RADIOGRAFIA_OUT", str(out))
    monkeypatch.setenv("RADIOGRAFIA_DATA", str(datos_sinteticos))
    _correr(st)
    st.error.assert_not_called()
    assert st.altair_chart.call_count >= 5
    st.download_button.assert_called()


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
