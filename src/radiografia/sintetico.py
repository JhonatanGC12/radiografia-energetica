"""Generador de datos sintéticos con el MISMO esquema que el reto.

Para qué sirve:
  * Pruebas automáticas y CI sin tocar los datos reservados de EPM.
  * Benchmark de escalabilidad (miles de hogares) en scripts/benchmark_escala.py.

Reproduce las particularidades del dataset real: conceptos triplicados en
facturas, acometidas bifásicas y monofásicas, un prosumidor solar, mora
abierta y lecturas instantáneas de V e I. Los valores son ficticios.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

FORMA_BASE = np.array([  # kWh/h relativos (curva del reto)
    0.19, 0.16, 0.14, 0.13, 0.12, 0.13, 0.16, 0.17, 0.17, 0.20, 0.24, 0.24,
    0.24, 0.25, 0.24, 0.22, 0.21, 0.22, 0.23, 0.27, 0.30, 0.30, 0.28, 0.25])


def generar(directorio: Path, n_hogares: int = 12, dias: int = 400, seed: int = 7,
            inicio: str = "2025-08-01") -> Path:
    rng = np.random.default_rng(seed)
    directorio = Path(directorio)
    directorio.mkdir(parents=True, exist_ok=True)
    horas = pd.date_range(inicio, periods=dias * 24, freq="h")
    hora = horas.hour.to_numpy()
    ids = [f"H{i + 1:0{max(2, len(str(n_hogares)))}d}" for i in range(n_hogares)]

    bloques = []
    for k, h in enumerate(ids):
        escala = rng.uniform(0.6, 1.8)
        base = rng.uniform(0.04, 0.15)
        cons = np.maximum(base, FORMA_BASE[hora] * escala + rng.gamma(1.2, 0.05, len(horas)))
        ducha = (rng.random(len(horas)) < 0.08) & np.isin(hora, [6, 7, 19, 20])
        cons = cons + ducha * rng.uniform(0.5, 1.2, len(horas))
        solar = k == 0
        injec = np.where(solar & (hora >= 9) & (hora <= 15), rng.uniform(0, 0.6, len(horas)), 0.0)
        monofasica_240 = k % 7 == 3
        bif = not monofasica_240
        z = rng.uniform(0.05, 0.25)
        i_tot = cons * 1000 / 120 * rng.uniform(0.6, 1.4, len(horas))
        share_a = np.where(ducha & bif, 0.5, rng.uniform(0.2, 0.8, len(horas)))
        ia = i_tot * (share_a if bif else 0.5)
        ib = i_tot * (1 - share_a) if bif else np.zeros(len(horas))
        v_red = (240.0 if monofasica_240 else 121.0) - 2 * (FORMA_BASE[hora] / 0.3)
        va = v_red - z * ia + rng.normal(0, 0.8, len(horas))
        vb = (v_red - z * 1.5 * ib + rng.normal(0, 0.8, len(horas))) if bif else np.zeros(len(horas))
        q_in = cons * rng.uniform(0.05, 0.6)
        q_cap = cons * (0.8 if solar else rng.uniform(0.0, 0.1))
        bloques.append(pd.DataFrame({
            "id_service": h, "date": horas.strftime("%Y-%m-%d %H:%M:%S"),
            "cons": cons.round(2), "injec": injec.round(2),
            "reactive_in": q_in.round(2), "reactive_in_ex": np.maximum(q_in - 0.5 * cons, 0).round(2),
            "reactive_cap": q_cap.round(2), "reactive_ex": (np.maximum(q_in - 0.5 * cons, 0) + q_cap).round(2),
            "ia": ia.round(2), "ib": ib.round(2), "ic": 0, "va": va.round(0), "vb": vb.round(0),
            "vc": 0,
        }))
    pd.concat(bloques).to_csv(directorio / "consumos.csv", index=False)

    facturas, puente, mora = [], [], []
    corte = pd.Timestamp("2026-09-14")
    n_bill = 0
    meses = pd.date_range(pd.Timestamp(inicio) + pd.DateOffset(months=1), horas[-1], freq="MS")
    # estrato por hogar: rota entre 1..5 para probar la inferencia tarifaria
    estratos = {h: (k % 5) + 1 for k, h in enumerate(ids)}
    pct_sub = {1: 0.60, 2: 0.50, 3: 0.15, 4: 0.0, 5: 0.0}
    subsistencia = {h: (173.0 if k % 2 else 130.0) for k, h in enumerate(ids)}
    for k, h in enumerate(ids):
        moroso = rng.random() < 0.35
        est = estratos[h]
        for m in meses:
            n_bill += 1
            emision = m + pd.Timedelta(days=int(rng.integers(7, 13)))
            venc = emision + pd.Timedelta(days=9)
            kwh = float(rng.uniform(70, 230))
            tarifa = float(rng.uniform(740, 840))
            conceptos = [
                {"concept": "Energía activa", "quantity": kwh, "unit_value": tarifa,
                 "total": kwh * tarifa, "asic_code": "FRT00000"},
                {"concept": "Subsidios", "quantity": 1,
                 "unit_value": -pct_sub[est] * min(kwh, subsistencia[h]) * tarifa,
                 "total": -pct_sub[est] * min(kwh, subsistencia[h]) * tarifa, "asic_code": "FRT00000"},
                {"concept": "Contribución", "quantity": 1, "unit_value": 0.2 * kwh * tarifa if est == 5 else 0,
                 "total": 0.2 * kwh * tarifa if est == 5 else 0, "asic_code": "FRT00000"},
                {"concept": "Alumbrado público", "quantity": 1, "unit_value": 4300, "total": 4300,
                 "asic_code": "FRT00000"},
                {"concept": "Energía reactiva en exceso", "quantity": 10.0, "unit_value": 300.0,
                 "total": 3000.0, "asic_code": "FRT00000"},
            ]
            if k == 0:
                conceptos.append({"concept": "Excedentes autogeneración Exc2", "quantity": 12.0,
                                  "unit_value": -110.0, "total": -1320.0, "asic_code": None})
            total = sum(c["total"] for c in conceptos)
            atraso = int(rng.integers(5, 60)) if (moroso and rng.random() < 0.6) else int(rng.integers(-5, 1))
            pago = venc + pd.Timedelta(days=atraso)
            estado = "Pagada"
            if pago > corte:
                pago, estado = pd.NaT, "Pendiente"
            bill = f"F{n_bill:05d}"
            facturas.append({
                "id_service": h, "id_account": f"C{k + 1:02d}", "date": emision.date(),
                "date_expiration": venc.date(),
                "date_payment": None if pd.isna(pago) else pago.date(),
                "state": estado, "payment_value": round(total, 2),
                "concepts": str(conceptos * 3),          # triplicado, como en el dataset real
                "platform_payments": str([{"date": str(pago.date()), "method": "pse",
                                           "payment_Value": total}])
                if (not pd.isna(pago) and rng.random() < 0.5) else None,
            })
            puente.append({"id_bill": bill, "id_service": h})
            if estado == "Pendiente" and venc < corte:
                mora.append({"id_bill": bill, "due_date": venc.date(), "days": (corte - venc).days})
    pd.DataFrame(facturas).to_csv(directorio / "facturas.csv", index=False)
    pd.DataFrame(puente).to_csv(directorio / "fecha_pago.csv", index=False)
    pd.DataFrame(mora, columns=["id_bill", "due_date", "days"]).to_csv(directorio / "dias_mora.csv", index=False)
    pd.DataFrame({"id_account": [f"C{k + 1:02d}" for k in range(n_hogares)],
                  "account_category": "Natural", "id_service": ids}).to_csv(
        directorio / "cuentas.csv", index=False)
    return directorio
