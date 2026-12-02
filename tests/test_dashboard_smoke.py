"""Prueba de humo del dashboard: ejecuta el script completo con Streamlit y
Altair simulados para detectar errores de nombres, columnas o tipos."""

from __future__ import annotations

import runpy
import sys
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parents[1]


def _streamlit_falso() -> mock.MagicMock:
    st = mock.MagicMock(name="streamlit")
    st.cache_data = lambda **_: (lambda f: f)
    # columnas y pestañas se comportan como el propio st (así heredan los side_effect)
    st.columns.side_effect = lambda spec, **_: [st] * (spec if isinstance(spec, int) else len(spec))
    st.tabs.side_effect = lambda nombres: [st] * len(nombres)
    st.selectbox.side_effect = lambda label, opciones, index=0, **_: opciones[index]
    st.slider.side_effect = lambda label, lo, hi, valor, paso=None, **_: valor
    st.number_input.side_effect = lambda label, lo, hi, valor, paso=None, **_: valor
    st.stop.side_effect = SystemExit("st.stop")
    return st


def test_dashboard_se_ejecuta(resultados, monkeypatch):
    _, out = resultados
    st = _streamlit_falso()
    monkeypatch.setenv("RADIOGRAFIA_OUT", str(out))
    with mock.patch.dict(sys.modules, {"streamlit": st, "altair": mock.MagicMock(name="altair")}):
        runpy.run_path(str(RAIZ / "app" / "dashboard.py"), run_name="__main__")
    st.error.assert_not_called()
    assert st.altair_chart.call_count >= 5
