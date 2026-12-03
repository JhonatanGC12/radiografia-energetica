from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]

ENTREGABLES = [
    "tabla_ice.csv", "portafolio.csv", "plan_nino.csv", "aporte_muestra.csv",
    "aporte_escalado.csv", "validacion_mora.csv", "diagnostico_electrico.csv",
    "perfil_autogeneracion.csv", "metadatos.json",
]


def test_pipeline_genera_entregables(resultados):
    _, out = resultados
    for nombre in ENTREGABLES:
        assert (out / nombre).is_file(), nombre
    meta = json.loads((out / "metadatos.json").read_text(encoding="utf-8"))
    assert meta["semilla"] == 42


def test_tabla_ice_completa(resultados):
    r, _ = resultados
    t = r["tabla_ice"]
    obligatorias = {"ICE", "S_eficiencia", "S_punta", "S_calidad", "S_pago",
                    "segmento_energetico", "producto_1", "riesgo_alza_tarifaria",
                    "diagnostico_calidad_electrica", "perfil_autogeneracion",
                    "paquete_recomendado_sin_redundancia", "senal_1", "senal_2", "senal_3",
                    "alerta_tecnica_preventiva", "cop_valor_epm_mes"}
    assert obligatorias <= set(t.columns)
    assert t["ICE"].notna().all()


def test_reproducible(datos_sinteticos, tmp_path):
    from radiografia import pipeline

    a = pipeline.ejecutar(datos_sinteticos, tmp_path / "a")["tabla_ice"]
    b = pipeline.ejecutar(datos_sinteticos, tmp_path / "b")["tabla_ice"]
    assert a.equals(b)


def test_lotes_no_cambian_resultado(datos_sinteticos):
    from radiografia import etl, pipeline

    c = etl.cargar_consumos(datos_sinteticos / "consumos.csv")
    uno = pipeline.senales_por_hogar(c, tamano_lote=10_000)
    varios = pipeline.senales_por_hogar(c, tamano_lote=3)
    assert uno.round(9).equals(varios.round(9))


def test_gitignore_protege_datos():
    reglas = (RAIZ / ".gitignore").read_text(encoding="utf-8")
    for patron in ("data/", "outputs/", "*.csv", ".env"):
        assert patron in reglas


def _git_ls_files() -> list[str]:
    try:
        r = subprocess.run(["git", "ls-files"], cwd=RAIZ, capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("no es un repositorio git")
    return r.stdout.splitlines()


def test_ningun_dato_versionado():
    archivos = _git_ls_files()
    prohibidos = [f for f in archivos if f.endswith((".csv", ".zip", ".parquet", ".xlsx"))
                  or f.startswith(("data/", "outputs/"))]
    assert prohibidos == []
