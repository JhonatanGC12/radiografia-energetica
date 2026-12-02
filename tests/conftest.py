"""Las pruebas usan SOLO datos sintéticos: nunca los datos reservados de EPM."""

from __future__ import annotations

import warnings

import pytest

from radiografia import sintetico

warnings.filterwarnings("ignore", category=RuntimeWarning)


@pytest.fixture(scope="session")
def datos_sinteticos(tmp_path_factory):
    d = tmp_path_factory.mktemp("datos") / "raw"
    sintetico.generar(d, n_hogares=10, dias=400, seed=11)
    return d


@pytest.fixture(scope="session")
def resultados(datos_sinteticos, tmp_path_factory):
    from radiografia import pipeline

    out = tmp_path_factory.mktemp("salidas")
    return pipeline.ejecutar(datos_sinteticos, out), out
