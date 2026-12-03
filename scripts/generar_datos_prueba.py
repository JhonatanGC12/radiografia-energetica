"""Genera 3 bases de datos FICTICIAS (mismo esquema del reto) para probar la aplicación.

    python scripts/generar_datos_prueba.py --out datos_prueba

Cada carpeta trae los 5 CSV y un LEEME.txt con lo que la app debería mostrar.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from radiografia import sintetico  # noqa: E402

ESCENARIOS = {
    "A_ciudad_50_hogares": (
        dict(n_hogares=50, dias=420, inicio="2025-08-01", seed=21, prosumidores=4, estratos_ciclo=6,
             facturas_desde_ami=True, anomalias=True),
        "50 hogares de estratos 1 a 6, 4 con paneles solares, período que cubre el programa CREG.\n"
        "Anomalías sembradas para que la app las detecte:\n"
        "  - H50: vivienda desocupada los últimos 45 días -> alerta de consumo casi nulo.\n"
        "  - H49: factura ~40 % menos de lo que mide el medidor -> alerta de posible pérdida no técnica.\n"
        "  - H48: reactiva inductiva muy alta -> EPM a tu puerta / calidad eléctrica baja.\n"
        "  - H01-H04: prosumidores -> Solar + Baterías.\n"
        "  - Estratos 1 a 4 y '5-6' inferidos de la factura; subsistencia 130 o 173 kWh.\n"),
    "B_otro_periodo_2023_2024": (
        dict(n_hogares=25, dias=400, inicio="2023-06-01", seed=33, prosumidores=2, estratos_ciclo=4,
             facturas_desde_ami=True),
        "25 hogares con datos de 2023-2024 (antes del programa CREG 101 120).\n"
        "La app debe avisar que el gemelo CREG se SIMULA con los últimos 30 días.\n"),
    "C_pocos_hogares": (
        dict(n_hogares=5, dias=200, inicio="2026-02-15", seed=44, facturas_desde_ami=True),
        "Solo 5 hogares y 200 días de historia: la app no debe fallar.\n"
        "Con tan pocos datos la segmentación y la mora se simplifican (se informa en 'Método').\n"),
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path("datos_prueba"))
    args = ap.parse_args()
    for nombre, (params, leeme) in ESCENARIOS.items():
        d = sintetico.generar(args.out / nombre, **params)
        (d / "LEEME.txt").write_text("DATOS FICTICIOS generados por computador (no son clientes reales).\n\n"
                                     + leeme, encoding="utf-8")
        print(f"Generado: {d}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
