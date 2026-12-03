"""Fichas por cliente + reporte índice en HTML autocontenido.

Sin dependencias externas en el navegador (ni CDN ni fuentes remotas): los
gráficos van incrustados como PNG base64 y todo texto se escapa. El reporte
se abre con doble clic, funciona sin internet y sirve de respaldo del
dashboard durante el pitch.
"""

from __future__ import annotations

import base64
import html
import io
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from . import config, marca, nilm, tema  # noqa: E402

# Paleta (skill dataviz, instancia de referencia validada) + tintas de texto
AZUL = marca.cargar().oscuro   # serie única: verde oscuro de la marca
GRIS = "#9a9a9a"
TEXTO = "#191919"
TEXTO_2 = "#666666"
ESTADO = {"good": "#0aac23", "warning": "#fbb315", "critical": "#dc3c3d"}
ESTADO_CREG = {"Ahorro reconocido": ("good", "✔"), "Neutral": ("warning", "●"), "Recargo": ("critical", "▲")}
RIESGO = {"Bajo": ("good", "✔"), "Medio": ("warning", "●"), "Alto": ("critical", "▲")}

plt.rcParams.update({
    "font.size": 11, "axes.edgecolor": "#cfcfcf", "axes.labelcolor": TEXTO_2,
    "xtick.color": TEXTO_2, "ytick.color": TEXTO_2, "axes.spines.top": False,
    "axes.spines.right": False, "axes.grid": True, "grid.color": "#ececec", "grid.linewidth": 0.8,
})

e = html.escape

USOS_CORTOS = {
    "uso_permanente_kwh_mes": "Permanente (nevera, espera)",
    "uso_resistivo_kwh_mes": "Ducha, plancha, estufa",
    "uso_motores_kwh_mes": "Motores (lavadora, bomba)",
    "uso_iluminacion_tv_kwh_mes": "Iluminación y TV",
    "uso_otros_kwh_mes": "Otros",
}


def _png(fig) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def _cop(x: float) -> str:
    return "—" if pd.isna(x) else "$" + f"{x:,.0f}".replace(",", ".")


def _num(x: float, nd: int = 1) -> str:
    return "—" if pd.isna(x) else f"{x:,.{nd}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def grafico_curva(curva: pd.Series, base_kw: float) -> str:
    fig, ax = plt.subplots(figsize=(5.2, 2.4))
    ax.axvspan(min(config.HORAS_PUNTA) - 0.5, max(config.HORAS_PUNTA) + 0.5, color="#f3f3f3", lw=0)
    ax.text(np.mean(config.HORAS_PUNTA), curva.max() * 1.02, "punta", ha="center", color=TEXTO_2, fontsize=8)
    ax.plot(curva.index, curva.values, color=AZUL, lw=2, marker="o", ms=3)
    ax.axhline(base_kw, color=GRIS, lw=1.5, ls="--")
    ax.text(23, base_kw, "carga permanente", va="bottom", ha="right", color=TEXTO_2, fontsize=8)
    ax.set_xticks([0, 6, 12, 18, 23], ["12 a. m.", "6 a. m.", "12 m.", "6 p. m.", "11 p. m."])
    ax.set_ylabel("kWh por hora")
    ax.set_ylim(0, curva.max() * 1.15)
    return _png(fig)


def grafico_barras(valores: pd.Series, xlabel: str, xmax: float | None = None, fmt: str = "{:.0f}") -> str:
    v = valores.sort_values()
    fig, ax = plt.subplots(figsize=(5.2, 0.5 * len(v) + 0.8))
    ax.barh(v.index, v.values, color=AZUL, height=0.55)
    for y, x in enumerate(v.values):
        ax.text(x, y, " " + fmt.format(x).replace(".", ","), va="center", color=TEXTO, fontsize=10)
    ax.set_xlabel(xlabel)
    ax.grid(axis="y", visible=False)
    ax.set_xlim(0, xmax or v.max() * 1.25)
    return _png(fig)


def grafico_meta_creg(ratio: float) -> str:
    fig, ax = plt.subplots(figsize=(5.2, 0.9))
    lim = max(1.6, ratio * 1.1)
    for lo, hi, est in ((0, 0.9, "good"), (0.9, 1.1, "warning"), (1.1, lim, "critical")):
        ax.barh(0, hi - lo, left=lo, color=ESTADO[est], alpha=0.35, height=0.5, lw=0)
    ax.plot([ratio], [0], marker="v", ms=11, color=TEXTO, mec="white", mew=2)
    ax.text(ratio, 0.38, f"{_num(100 * ratio, 0)} % de la meta", ha="center", fontsize=8, color=TEXTO)
    ax.set_yticks([])
    ax.set_xlim(0, lim)
    ax.set_xticks([0, 0.9, 1.1], ["0", "90 %", "110 %"])
    ax.grid(False)
    ax.spines["left"].set_visible(False)
    return _png(fig)


CSS = """
:root{--txt:#191919;--txt2:#666;--borde:#e6e6e6;--verde:__PRIM__;--azul:__SEC__}
*{box-sizing:border-box}body{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;
color:var(--txt);margin:0;background:#fafafa}
header{background:linear-gradient(90deg,__PRIM__,__SEC__);color:#fff;padding:22px 32px;
display:flex;align-items:center;gap:20px}
header img{height:56px;background:#fff;border-radius:10px;padding:6px}
header h1{margin:0;font-size:22px}header p{margin:4px 0 0;opacity:.9}
main{max-width:1180px;margin:0 auto;padding:20px 24px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:16px}
.card{background:#fff;border:1px solid var(--borde);border-radius:12px;padding:16px}
.card h2{font-size:15px;margin:0 0 10px}.card img{width:100%;height:auto}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-bottom:16px}
.kpi{background:#fff;border:1px solid var(--borde);border-radius:12px;padding:12px 14px}
.kpi b{display:block;font-size:24px}.kpi span{color:var(--txt2);font-size:12px}
table{border-collapse:collapse;width:100%;font-size:13px}
th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--borde)}
th{color:var(--txt2);font-weight:600}th.n{text-align:right}td.n{text-align:right;font-variant-numeric:tabular-nums}
.badge{display:inline-block;white-space:nowrap;padding:2px 8px;border-radius:999px;font-size:12px;border:1px solid}
.good{border-color:#0aac23}.warning{border-color:#fbb315}.critical{border-color:#dc3c3d}
.prod{border-left:4px solid var(--verde);padding:8px 12px;margin:8px 0;background:#f7faf7;border-radius:6px}
.prod small{color:var(--txt2)}.nota{color:var(--txt2);font-size:12px}
a{color:var(--azul)}
@media print{body{background:#fff}.card{break-inside:avoid}}
"""


def _badge(texto: str, mapa: dict) -> str:
    clase, icono = mapa.get(texto, ("warning", "●"))
    return f'<span class="badge {clase}">{icono} {e(texto)}</span>'


def _pagina(titulo: str, subtitulo: str, cuerpo: str, con_hero: bool = False) -> str:
    m = marca.cargar()
    css = CSS.replace("__PRIM__", m.primario).replace("__SEC__", m.secundario) + tema.css_animaciones(m)
    logo = m.logo_data_uri()
    img = f'<img src="{logo}" alt="{e(m.nombre)}">' if logo else ""
    return (f'<!DOCTYPE html><html lang="es"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
            f'img-src data:; style-src \'unsafe-inline\'">'
            f"<title>{e(titulo)}</title><style>{css}</style></head><body>"
            + (f"{tema.barra_superior(m, ('ICE', 'NILM físico', 'CREG 101 120', 'El Niño'))}"
               f"{tema.hero(m, titulo, subtitulo, 'Analítica del hogar para EPM')}" if con_hero else
               f"<header>{img}<div><h1>{e(titulo)}</h1><p>{e(m.nombre)} · {e(subtitulo)}</p></div></header>")
            + f"<main>{cuerpo}</main></body></html>")


def ficha_hogar(h: str, r: dict[str, pd.DataFrame]) -> str:
    t = r["maestra"].loc[h]
    plan = r["plan_nino"].loc[h]
    port = r["portafolio"][r["portafolio"]["id_service"] == h]
    curva = r["curvas_24h"].loc[h]
    usos = t[list(nilm.NOMBRES_USOS)].rename(USOS_CORTOS).astype(float)
    sub = t[["S_eficiencia", "S_punta", "S_calidad", "S_pago"]].astype(float).rename(
        {"S_eficiencia": "Eficiencia", "S_punta": "Punta", "S_calidad": "Calidad eléctrica", "S_pago": "Pago"})

    kpis = (
        f'<div class="kpis"><div class="kpi"><b>{_num(t.ICE, 0)}</b><span>ICE · {e(t.banda_ICE)}</span></div>'
        f'<div class="kpi"><b>{_num(t.kwh_mes, 0)} kWh</b><span>consumo mensual</span></div>'
        f'<div class="kpi"><b>{_num(100 * t.base_pct, 0)} %</b><span>carga permanente</span></div>'
        f'<div class="kpi"><b>{_num(100 * t.p_mora, 0)} %</b><span>probabilidad de mora</span></div>'
        f'<div class="kpi"><b>{e(str(t.segmento_energetico))}</b><span>segmento energético</span></div></div>'
    )
    alerta = (f'<p class="card"><b>⚠ Alerta de calidad de datos:</b> {e(t.alerta_calidad_datos)}</p>'
              if isinstance(t.alerta_calidad_datos, str) and t.alerta_calidad_datos else "")
    alerta_tecnica = (
        f'<p class="card"><b>⚠ Inspección preventiva:</b> {e(t.diagnostico_calidad_electrica)}</p>'
        if bool(t.alerta_tecnica_preventiva) else
        f'<p class="card"><b>Calidad eléctrica:</b> {e(t.diagnostico_calidad_electrica)}</p>'
    )

    prods = "".join(
        f'<div class="prod"><b>{int(p.prioridad)}. {e(p.producto)}</b><br>'
        f"<small>Señal que la origina: {e(p.senal_origen)}</small><br>"
        f"{_num(p.kwh_ahorro_mes)} kWh/mes · {_cop(p.cop_ahorro_cliente_mes)}/mes para el cliente"
        f" · {_num(1000 * p.kw_evitados_punta, 0)} W menos en punta</div>"
        for p in port.itertuples()) or "<p>Sin productos elegibles.</p>"

    z_b = "-" if pd.isna(t.z_fase_b_ohm) else _num(t.z_fase_b_ohm, 2) + " Ω"
    rayos = (
        "<table>"
        f"<tr><th>Fases activas</th><td>{e(str(t.fases_activas))} · {e(str(t.tipo_acometida))}</td></tr>"
        f"<tr><th>Acometida</th><td>{_num(t.tension_nominal_v, 0)} V · "
        f"{'dos fases' if t.dos_fases else 'una fase'}</td></tr>"
        f"<tr><th>Cargas de 240 V (ducha/calentador)</th><td>{'Sí' if t.firma_240v else 'No detectadas'}"
        f"{'' if pd.isna(t.corr_fases_ab) else ' (correlación A-B ' + _num(t.corr_fases_ab, 2) + ')'}</td></tr>"
        f"<tr><th>Impedancia red interna</th><td>Fase A {_num(t.z_fase_a_ohm, 2)} Ω · Fase B {z_b}</td></tr>"
        f"<tr><th>Factor de potencia inductivo</th><td>{_num(t.fp_inductivo, 3)}</td></tr>"
        f"<tr><th>Factor de potencia total / motores</th><td>{_num(t.factor_potencia_total, 3)} / "
        f"{_num(t.factor_potencia_motores, 3)} · {int(t.horas_motor)} horas-motor</td></tr>"
        f"<tr><th>Reactiva cobrada</th><td>{_cop(t.reactiva_mes_cop)}/mes "
        f"({_num(100 * t.reactiva_pct_factura, 1)} % de la factura)</td></tr>"
        f"<tr><th>Horas reactive_ex / reactive_in_ex</th><td>{_num(t.reactive_ex_horas_pct, 1)} % / "
        f"{_num(t.reactive_in_ex_horas_pct, 1)} %</td></tr>"
        f"<tr><th>Horas con tensión fuera de ±10 %</th><td>{_num(t.horas_tension_fuera_pct, 1)} %</td></tr>"
        f"<tr><th>Asimetría media de corriente</th><td>{_num(t.corriente_asimetria_promedio_pct, 1)} % · "
        f"{_num(t.horas_corriente_desbalance_pct, 1)} % de horas comparables con desbalance</td></tr>"
        f"<tr><th>COP pagados por reactiva en exceso</th><td>{_cop(t.cop_reactiva_exceso_historico)}</td></tr>"
        "</table><p class='nota'>Señales inferidas del medidor general (no certezas por aparato).</p>"
    )
    perfil_solar = (
        f"<p><b>Perfil:</b> {e(str(t.perfil_autogeneracion))}</p>"
        f"<p>Consumo diurno (08:00–16:00): <b>{_num(t.consumo_diurno_kwh_mes)} kWh/mes</b> · "
        f"consumo punta nocturna: <b>{_num(t.consumo_punta_nocturna_kwh_mes)} kWh/mes</b> · "
        f"inyección solar: <b>{_num(t.inyeccion_solar_kwh_mes)} kWh/mes</b>.</p>"
        "<table><tr><th>Liquidación última factura</th><th>Cantidad</th><th>Tarifa unitaria</th></tr>"
        f"<tr><td>Excedentes autogeneración Exc1</td><td>{_num(t.kwh_exc1_ultima_factura)} kWh</td>"
        f"<td>{_num(t.tarifa_unitaria_exc1, 2)}</td></tr>"
        f"<tr><td>Excedentes autogeneración Exc2</td><td>{_num(t.kwh_exc2_ultima_factura)} kWh</td>"
        f"<td>{_num(t.tarifa_unitaria_exc2, 2)}</td></tr>"
        f"<tr><td>Comercialización excedentes</td>"
        f"<td>{_num(t.cantidad_comercializacion_excedentes)} kWh</td>"
        f"<td>{_num(t.tarifa_comercializacion_excedentes, 2)} · {_cop(t.cop_comercializacion_excedentes)}</td></tr>"
        "</table>"
    )
    creg_txt = (
        f"<p>Meta individual: <b>{_num(t.meta_kwh_dia)} kWh/día</b> · "
        f"Consumo en el programa: <b>{_num(t.kwh_dia_programa)} kWh/día</b> · "
        f"Estado: {_badge(t.estado_creg, ESTADO_CREG)}</p>"
        f"<p>Con el plan: {_badge(plan.estado_creg_con_plan, ESTADO_CREG)} · "
        f"Riesgo por alza tarifaria: {_badge(plan.riesgo_alza_tarifaria, RIESGO)}</p>"
        f"<p>Plan El Niño: <b>{_num(plan.kwh_ahorro_mes)} kWh/mes</b> y "
        f"<b>{_num(1000 * plan.kw_evitados_punta, 0)} W</b> menos en punta "
        f"(incluye mover {_num(1000 * plan.kw_habito_punta, 0)} W de ducha/plancha fuera de 6-10 p. m.).</p>"
    )
    cuerpo = (
        kpis + alerta + alerta_tecnica + '<div class="grid">'
        f'<div class="card"><h2>¿Cómo y cuándo consume?</h2><img alt="Curva horaria promedio" '
        f'src="{grafico_curva(curva, t.base_kwh_h)}"></div>'
        f'<div class="card"><h2>¿En qué la usa? (NILM)</h2><img alt="Usos finales estimados" '
        f'src="{grafico_barras(usos, "kWh/mes estimados", fmt="{:.0f}")}"></div>'
        f'<div class="card"><h2>Índice de Comportamiento Energético</h2><img alt="Subíndices del ICE" '
        f'src="{grafico_barras(sub, "puntaje (0-100)", xmax=115)}"></div>'
        f'<div class="card"><h2>Rayos X eléctricos</h2>{rayos}</div>'
        f'<div class="card"><h2>Perfil de autogeneración y excedentes</h2>{perfil_solar}</div>'
        f'<div class="card"><h2>Paquete sin redundancia · {e(str(t.paquete_recomendado_sin_redundancia) or "Sin oferta")}</h2>'
        f'{prods}<p class="nota">Ahorros mostrados netos de solapamientos del paquete.</p></div>'
        f'<div class="card"><h2>El Niño · CREG 101 120</h2><img alt="Consumo frente a la meta" '
        f'src="{grafico_meta_creg(float(t.ratio_meta))}">{creg_txt}</div>'
        '</div><p class="nota"><a href="index.html">← Volver al resumen</a></p>'
    )
    return _pagina(f"Ficha {h} · Radiografía Energética", "ICE, señales del medidor y portafolio sugerido", cuerpo)


def indice(r: dict[str, pd.DataFrame]) -> str:
    t = r["tabla_ice"]
    am = r["aporte_muestra"].iloc[0]
    filas = "".join(
        f'<tr><td><a href="ficha_{e(h)}.html">{e(h)}</a></td><td class="n">{_num(x.ICE, 0)}</td>'
        f"<td>{e(x.banda_ICE)}</td><td>{e(x.segmento_energetico)}</td>"
        f'<td class="n">{_num(x.consumo_kwh_mes, 0)}</td><td class="n">{_num(100 * x.prob_mora, 0)} %</td>'
        f"<td>{_badge(x.estado_creg_101120, ESTADO_CREG)}</td>"
        f"<td>{e(' · '.join(p for p in (x.producto_1, x.producto_2, x.producto_3) if isinstance(p, str) and p))}"
        f"</td><td>{_badge(x.riesgo_alza_tarifaria, RIESGO)}</td></tr>"
        for h, x in t.iterrows())
    esc = "".join(
        f"<tr><td>{e(x.escenario)}</td><td class='n'>{_num(x.adopcion_pct, 0)} %</td>"
        f"<td class='n'>{_num(x.hogares_adoptantes, 0)}</td><td class='n'>{_num(x.MW_evitados_punta)}</td>"
        f"<td class='n'>{_num(x.GWh_ahorrados_6m)}</td></tr>"
        for x in r["aporte_escalado"].itertuples())
    kpis = (
        f'<div class="kpis"><div class="kpi"><b>{_num(am.kW_evitados_punta, 2)} kW</b>'
        f'<span>evitados en punta (22 hogares)</span></div>'
        f'<div class="kpi"><b>{_num(am.MWh_ahorrados_6m, 2)} MWh</b><span>ahorro en 6 meses</span></div>'
        f'<div class="kpi"><b>{_num(am.ahorro_pct_consumo, 1)} %</b><span>del consumo, acciones inmediatas</span></div>'
        f'<div class="kpi"><b>{int(am.en_recargo_hoy)} → {int(am.en_recargo_con_plan)}</b>'
        f'<span>hogares en recargo CREG (hoy → con plan)</span></div>'
        f'<div class="kpi"><b>{int(am.clientes_riesgo_alto + am.clientes_riesgo_medio)}</b>'
        f'<span>clientes en riesgo por alza tarifaria</span></div></div>'
    )
    cuerpo = (
        kpis
        + '<div class="card"><h2>Tabla del ICE por hogar</h2><table><tr><th>Hogar</th>'
        '<th class="n">ICE</th><th>Banda</th><th>Segmento</th><th class="n">kWh/mes</th>'
        '<th class="n">P(mora)</th><th>CREG 101 120</th><th>Portafolio (top 3)</th>'
        f"<th>Riesgo tarifario</th></tr>{filas}</table></div><br>"
        '<div class="card"><h2>Aporte ante El Niño escalado a EPM</h2><table><tr><th>Escenario</th>'
        "<th class='n'>Adopción</th><th class='n'>Hogares</th><th class='n'>MW evitados en punta</th>"
        "<th class='n'>GWh ahorrados (6 meses)</th></tr>"
        f"{esc}</table><p class='nota'>Extrapolación lineal del promedio por hogar de la muestra a "
        f"{_num(config.HOGARES_EPM_ESCALA, 0)} hogares residenciales (parámetro editable). Solo acciones "
        "inmediatas; el potencial solar se reporta aparte.</p></div>"
    )
    return _pagina("Radiografía Energética del Hogar",
                   "Hackatón Innóvate Grupo EPM 2026 · ICE, NILM físico y gemelo CREG 101 120", cuerpo,
                   con_hero=True)


def _id_seguro(h: object) -> str:
    """Evita rutas maliciosas: el id del hogar solo puede tener [A-Za-z0-9_-]."""
    h = str(h)
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", h):
        raise ValueError(f"Identificador de hogar no válido para nombre de archivo: {h!r}")
    return h


def generar(r: dict[str, pd.DataFrame], out_dir: Path) -> Path:
    destino = Path(out_dir) / "fichas"
    destino.mkdir(parents=True, exist_ok=True)
    hogares = [_id_seguro(h) for h in r["maestra"].index]
    esperadas = {f"ficha_{h}.html" for h in hogares}
    for h in hogares:
        (destino / f"ficha_{h}.html").write_text(ficha_hogar(h, r), encoding="utf-8")
    (destino / "index.html").write_text(indice(r), encoding="utf-8")
    for ruta in destino.glob("ficha_*.html"):
        if re.fullmatch(r"ficha_[A-Za-z0-9_-]{1,32}\.html", ruta.name) and ruta.name not in esperadas:
            ruta.unlink()
    return destino
