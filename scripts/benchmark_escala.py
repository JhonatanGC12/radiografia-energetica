"""Benchmark de escalabilidad con datos sintéticos (nunca con datos reales).

Mide el tiempo de la etapa de señales por hogar (perfiles + NILM físico +
impedancia + usos finales), que es la que crece con el número de medidores,
y extrapola linealmente a la base residencial de EPM.

    python scripts/benchmark_escala.py --hogares 100 500 1000 --dias 365
"""

from __future__ import annotations

import argparse
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from radiografia import config, etl, pipeline, sintetico  # noqa: E402


def medir(n: int, dias: int, lote: int) -> dict[str, float]:
    with tempfile.TemporaryDirectory() as tmp:
        d = sintetico.generar(Path(tmp) / "raw", n_hogares=n, dias=dias, seed=1)
        t0 = time.perf_counter()
        consumos = etl.cargar_consumos(d / "consumos.csv")
        t1 = time.perf_counter()
        pipeline.senales_por_hogar(consumos, tamano_lote=lote)
        t2 = time.perf_counter()
    return {"hogares": n, "lecturas": len(consumos), "s_carga": t1 - t0, "s_senales": t2 - t1}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--hogares", type=int, nargs="+", default=[100, 500, 1000])
    ap.add_argument("--dias", type=int, default=365)
    ap.add_argument("--lote", type=int, default=500)
    args = ap.parse_args()

    filas = [medir(n, args.dias, args.lote) for n in args.hogares]
    print(f"{'hogares':>8} {'lecturas':>12} {'carga (s)':>10} {'señales (s)':>12} {'ms/hogar':>9}")
    for f in filas:
        print(f"{f['hogares']:>8} {f['lecturas']:>12,} {f['s_carga']:>10.2f} {f['s_senales']:>12.2f} "
              f"{1000 * f['s_senales'] / f['hogares']:>9.2f}")

    n = np.array([f["hogares"] for f in filas], float)
    s = np.array([f["s_senales"] for f in filas], float)
    pendiente = np.polyfit(n, s, 1)[0] if len(n) > 1 else s[0] / n[0]
    total = pendiente * config.HOGARES_EPM_ESCALA
    print(f"\nCosto marginal: {1000 * pendiente:.2f} ms por hogar-año (1 núcleo).")
    print(f"Extrapolación a {config.HOGARES_EPM_ESCALA:,} hogares: ~{total / 3600:.1f} h en 1 núcleo; "
          f"~{total / 3600 / 32:.2f} h con 32 núcleos (lotes independientes).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
