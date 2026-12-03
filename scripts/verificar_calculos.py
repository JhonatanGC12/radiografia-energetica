"""Verificación independiente: recalcula cifras clave desde los CSV crudos SIN usar el paquete.

    python scripts/verificar_calculos.py data/raw outputs
"""
import ast
import sys

import numpy as np
import pandas as pd

d, o = sys.argv[1], sys.argv[2]
c = pd.read_csv(f"{d}/consumos.csv", parse_dates=["date"])
f = pd.read_csv(f"{d}/facturas.csv", parse_dates=["date", "date_expiration", "date_payment"])
M = pd.read_csv(f"{o}/maestra.csv", index_col=0)
ok = True
def chk(nombre, a, b, tol):
    global ok
    bien = abs(a - b) <= tol
    ok = ok and bien
    print(f"{'OK ' if bien else 'MAL'} {nombre:55s} independiente={a:12.4f}  app={b:12.4f}")
# 1) kWh/mes por hogar (promedio diario * 30)
for h in ["H01", "H09", "H15", "H21"]:
    x = c[c.id_service == h]
    kwh_dia = x.groupby(x.date.dt.normalize()).cons.sum().mean()
    chk(f"{h} consumo kWh/mes", kwh_dia * 30, M.loc[h, "kwh_mes"], 0.01)
# 2) reactiva % de factura (conceptos deduplicados, sin canceladas)
def dedup(s):
    out = []
    for x in ast.literal_eval(s):
        if x not in out: out.append(x)
    return out
f2 = f[f.state != "Cancelada"].copy()
f2["L"] = f2.concepts.map(dedup)
f2["reac"] = f2.L.map(lambda L: sum(x["total"] for x in L if x["concept"].startswith("Energía reactiva")))
for h in ["H15", "H04"]:
    g = f2[f2.id_service == h]
    chk(f"{h} reactiva % factura", g.reac.mean() / g.payment_value.mean(), M.loc[h, "reactiva_pct_factura"], 1e-6)
# 3) Meta CREG H13 y recargo: mediana kWh/día de ciclos 25-35 días en 12 meses antes del 1-sep-2026
f2["kwh"] = f2.L.map(lambda L: sum(x["quantity"] for x in L if x["concept"] == "Energía activa"))
g = f2[f2.id_service == "H13"].sort_values("date").copy()
g["dias"] = g.date.diff().dt.days
v = g[(g.date < "2026-09-01") & (g.date >= "2025-09-01") & g.dias.between(25, 35)]
meta = max(np.median(v.kwh / v.dias), 130 / 30)
x = c[(c.id_service == "H13") & (c.date >= "2026-09-01")]
prog = x.cons.sum() / x.date.dt.normalize().nunique()
tarifa = g.L.iloc[-1]
tar = [y["unit_value"] for y in tarifa if y["concept"] == "Energía activa"][0]
recargo = max(0, prog * 30 - 1.1 * meta * 30) * tar * 0.30
chk("H13 meta CREG kWh/día", meta, M.loc["H13", "meta_kwh_dia"], 1e-6)
chk("H13 consumo en programa kWh/día", prog, M.loc["H13", "kwh_dia_programa"], 1e-6)
chk("H13 recargo CREG COP/mes", recargo, M.loc["H13", "recargo_cop_mes"], 0.5)
# 4) ICE = suma ponderada de subíndices
ice = 0.3 * M.S_eficiencia + 0.2 * M.S_punta + 0.2 * M.S_calidad + 0.3 * M.S_pago
chk("ICE máx. diferencia (todos los hogares)", float((ice - M.ICE).abs().max()), 0.0, 1e-9)
# 5) Subsidio = 15 % de min(kWh,130) * tarifa
f2["sub"] = f2.L.map(lambda L: -sum(x["total"] for x in L if x["concept"] == "Subsidios"))
f2["tar"] = f2.L.map(lambda L: next((x["unit_value"] for x in L if x["concept"] == "Energía activa"), np.nan))
r = (f2["sub"] / (np.minimum(f2["kwh"], 130) * f2["tar"])).median()
chk("Subsidio mediano (estrato 3 => 0,15)", r, 0.15, 0.005)
# 6) Mora abierta: 32 facturas en dias_mora
chk("Facturas en mora abierta", float(M.facturas_abiertas.sum()), 32.0, 0)
print("\nRESULTADO:", "TODO CUADRA" if ok else "HAY DIFERENCIAS")
sys.exit(0 if ok else 1)
