"""Aplicación local - Radiografía Energética del Hogar.

Doble clic en Iniciar_Windows.bat (o ./iniciar.sh). Equivale a:
    streamlit run app/dashboard.py
(.streamlit/config.toml fija 127.0.0.1 y desactiva la telemetría).
Desde la app se cargan los CSV, se ejecuta el análisis y se descargan las fichas.
"""

from __future__ import annotations

import html
import os
import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

from radiografia import config, marca, tablero  # noqa: E402

AZUL, GRIS = "#257de0", "#9a9a9a"
COLOR_ESTADO = {"Ahorro reconocido": "#0aac23", "Neutral": "#fbb315", "Recargo": "#dc3c3d"}
ICONO_ESTADO = {"Ahorro reconocido": "✔", "Neutral": "●", "Recargo": "▲",
                "Bajo": "✔", "Medio": "●", "Alto": "▲"}

st.set_page_config(page_title="Radiografía Energética del Hogar", page_icon="⚡", layout="wide")

MARCA = marca.cargar()
DATA_DIR = Path(os.environ.get("RADIOGRAFIA_DATA", str(RAIZ / "data" / "raw")))
OUT_DIR = Path(os.environ.get("RADIOGRAFIA_OUT", str(RAIZ / "outputs")))

# Colores de marca (validados como #RRGGBB en marca.py, no se inyecta texto libre)
st.markdown(f"""<style>
.banner {{background: linear-gradient(90deg, {MARCA.primario}, {MARCA.secundario}); color: #fff;
  padding: 18px 26px; border-radius: 14px; margin-bottom: 14px;}}
.banner h1 {{color: #fff; margin: 0; font-size: 1.9rem;}}
.banner p {{margin: 4px 0 0; opacity: .92;}}
div.stButton > button[kind="primary"] {{background: {MARCA.primario}; border-color: {MARCA.primario};}}
</style>""", unsafe_allow_html=True)
if MARCA.logo and MARCA.logo.is_file():
    st.logo(str(MARCA.logo))


@st.cache_data(show_spinner=False)
def cargar(out_dir: str, version: float) -> dict:  # version invalida la caché al recalcular
    del version
    return tablero.cargar_salidas(Path(out_dir))


def miles(x: float, nd: int = 0) -> str:
    return f"{x:,.{nd}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def version_salidas() -> float:
    m = OUT_DIR / "metadatos.json"
    return m.stat().st_mtime if m.is_file() else 0.0


# ------------------------------------------------ Panel lateral: datos y cálculo
with st.sidebar:
    st.markdown(f"### {html.escape(MARCA.nombre)}")
    st.caption("Todo se procesa en este equipo. Nada se envía a internet.")
    st.markdown("#### 1. Datos del reto")
    estado = tablero.estado_datos(DATA_DIR)
    for nombre, ok in estado.items():
        st.write(("✅ " if ok else "⬜ ") + nombre)
    subidos = st.file_uploader("Cargar o reemplazar los CSV", type=["csv"], accept_multiple_files=True)
    if subidos and st.button("Guardar archivos"):
        try:
            g = tablero.guardar_archivos([(f.name, f.getvalue()) for f in subidos], DATA_DIR)
            st.success(f"Guardados: {', '.join(g)}")
            st.rerun()
        except ValueError as err:
            st.error(str(err))
    st.markdown("#### 2. Análisis")
    listo_datos = all(estado.values())
    if st.button("▶ Ejecutar análisis", type="primary", disabled=not listo_datos,
                 help="ETL, NILM físico, mora, CREG 101 120, ICE, portafolio, El Niño y fichas"):
        with st.spinner("Calculando ICE, portafolio y plan El Niño..."):
            try:
                meta = tablero.ejecutar_analisis(DATA_DIR, OUT_DIR)
                st.cache_data.clear()
                st.success(f"Listo en {meta['segundos']} s · {meta['hogares']} hogares")
            except Exception as err:  # noqa: BLE001 - se muestra al usuario sin detener la app
                st.error(f"No se pudo completar el análisis: {err}")
    if not listo_datos:
        st.info("Cargue los 5 archivos para habilitar el análisis.")
    if tablero.salidas_listas(OUT_DIR):
        st.markdown("#### 3. Descargas")
        st.download_button("Fichas de los hogares (ZIP)", tablero.zip_fichas(OUT_DIR),
                           "fichas_hogares.zip", "application/zip")

st.markdown(f"""<div class="banner"><h1>⚡ {html.escape(MARCA.producto)}</h1>
<p>{html.escape(MARCA.nombre)} · {html.escape(MARCA.eslogan)} · ICE + NILM físico + gemelo CREG 101 120</p>
</div>""", unsafe_allow_html=True)

if not tablero.salidas_listas(OUT_DIR):
    st.info("👈 Para empezar: cargue los 5 CSV del reto en el panel izquierdo y pulse **Ejecutar análisis**.")
    st.stop()

try:
    R = cargar(str(OUT_DIR), version_salidas())
except (FileNotFoundError, ValueError, KeyError) as err:
    st.error(f"Las salidas están incompletas o son de otra versión. Pulse **Ejecutar análisis**. ({err})")
    st.stop()

T, M, PLAN = R["tabla_ice"], R["maestra"], R["plan_nino"]
AM = R["aporte_muestra"].iloc[0]
META = R["metadatos"]
if META.get("creg_simulado"):
    st.warning(f"Los datos no cubren el programa CREG 101 120 (desde {config.CREG_INICIO}): el gemelo "
               f"simula «si el programa aplicara hoy» con los últimos 30 días (desde {META['inicio_programa_creg']}).")
st.caption(f"Corte de cartera inferido: {META.get('fecha_corte', '-')} · "
           f"Estratos inferidos: {META.get('estratos_inferidos', {})}")

tab1, tab2, tab3, tab4 = st.tabs(["📊 Resumen ICE", "🏠 Radiografía por hogar", "🌵 Simulador El Niño",
                                  "🔬 Método y validación"])

# --------------------------------------------------------------------- Resumen
with tab1:
    c = st.columns(5)
    c[0].metric("Hogares analizados", f"{len(T)}")
    c[1].metric("ICE promedio", miles(T["ICE"].mean(), 1))
    c[2].metric("Reactiva en la factura", f"{miles(100 * M['reactiva_pct_factura'].mean(), 1)} %",
                help="Promedio del peso de la energía reactiva cobrada sobre la factura")
    c[3].metric("En recargo CREG hoy → con plan", f"{int(AM['en_recargo_hoy'])} → {int(AM['en_recargo_con_plan'])}")
    c[4].metric("Clientes en riesgo tarifario",
                f"{int(AM['clientes_riesgo_alto'] + AM['clientes_riesgo_medio'])}")

    izq, der = st.columns([3, 2])
    with izq:
        st.subheader("ICE por hogar")
        df = T.reset_index().rename(columns={"index": "id_service"})
        barras = alt.Chart(df).mark_bar(color=AZUL, cornerRadiusEnd=4).encode(
            x=alt.X("ICE:Q", scale=alt.Scale(domain=[0, 100]), title="ICE (0-100)"),
            y=alt.Y("id_service:N", sort="-x", title=None),
            tooltip=["id_service", alt.Tooltip("ICE:Q", format=".1f"), "banda_ICE", "segmento_energetico",
                     alt.Tooltip("S_eficiencia:Q", format=".0f"), alt.Tooltip("S_punta:Q", format=".0f"),
                     alt.Tooltip("S_calidad:Q", format=".0f"), alt.Tooltip("S_pago:Q", format=".0f")],
        ).properties(height=520)
        reglas = alt.Chart(pd.DataFrame({"x": [40, 60, 80]})).mark_rule(color=GRIS, strokeDash=[4, 4]).encode(x="x:Q")
        st.altair_chart(barras + reglas)
    with der:
        st.subheader("Consumo vs. probabilidad de mora")
        disp = alt.Chart(df).mark_circle(size=140, color=AZUL, stroke="white", strokeWidth=2).encode(
            x=alt.X("consumo_kwh_mes:Q", title="kWh/mes"),
            y=alt.Y("prob_mora:Q", title="Probabilidad de mora", axis=alt.Axis(format="%")),
            tooltip=["id_service", alt.Tooltip("consumo_kwh_mes:Q", format=".0f"),
                     alt.Tooltip("prob_mora:Q", format=".0%"), "estado_creg_101120", "producto_1"],
        ).properties(height=250)
        st.altair_chart(disp)
        st.subheader("Bandas del ICE")
        st.dataframe(T["banda_ICE"].value_counts().rename("hogares"))

    st.subheader("Tabla del ICE (entregable)")
    st.dataframe(T, hide_index=False)
    st.download_button("Descargar tabla del ICE (CSV)", T.to_csv().encode("utf-8"), "tabla_ice.csv", "text/csv")

# ------------------------------------------------------------- Por hogar
with tab2:
    hogar = st.selectbox("Hogar", list(T.index), index=list(T.index).index("H15") if "H15" in T.index else 0)
    f, p = M.loc[hogar], PLAN.loc[hogar]
    c = st.columns(5)
    c[0].metric("ICE", miles(f["ICE"], 0), f["banda_ICE"], delta_color="off")
    c[1].metric("Consumo", f"{miles(f['kwh_mes'])} kWh/mes")
    c[2].metric("Carga permanente", f"{miles(100 * f['base_pct'])} %")
    c[3].metric("Probabilidad de mora", f"{miles(100 * f['p_mora'])} %")
    c[4].metric("Segmento", str(f["segmento_energetico"]))
    if isinstance(f.get("alerta_calidad_datos"), str) and f["alerta_calidad_datos"]:
        st.warning(f["alerta_calidad_datos"])

    a, b = st.columns(2)
    with a:
        st.markdown("**¿Cómo y cuándo consume?** · curva horaria promedio")
        cl = tablero.curva_larga(R, hogar)
        linea = alt.Chart(cl).mark_line(color=AZUL, strokeWidth=2, point=alt.OverlayMarkDef(size=60)).encode(
            x=alt.X("hora:Q", scale=alt.Scale(domain=[0, 23]), title="Hora del día"),
            y=alt.Y("kWh por hora:Q"),
            tooltip=["hora", alt.Tooltip("kWh por hora:Q", format=".3f"), "franja"])
        base = alt.Chart(cl).mark_rule(color=GRIS, strokeDash=[5, 4]).encode(
            y="mean(carga_permanente):Q", tooltip=[alt.Tooltip("mean(carga_permanente):Q",
                                                               title="Carga permanente", format=".3f")])
        punta = alt.Chart(pd.DataFrame({"a": [min(config.HORAS_PUNTA) - 0.5],
                                        "b": [max(config.HORAS_PUNTA) + 0.5]})).mark_rect(
            color="#f1f1f1").encode(x="a:Q", x2="b:Q")
        st.altair_chart((punta + linea + base).properties(height=280))
    with b:
        st.markdown("**¿En qué la usa?** · usos finales estimados (NILM físico)")
        u = tablero.usos_hogar(R, hogar)
        st.altair_chart(alt.Chart(u).mark_bar(color=AZUL, cornerRadiusEnd=4).encode(
            x=alt.X("kWh/mes:Q"), y=alt.Y("uso:N", sort="-x", title=None),
            tooltip=["uso", alt.Tooltip("kWh/mes:Q", format=".1f")]).properties(height=280))

    a, b, c3 = st.columns(3)
    with a:
        st.markdown("**Rayos X eléctricos**")
        st.dataframe(pd.DataFrame({
            "Señal": ["Tensión nominal", "Cargas de 240 V", "Impedancia fase A", "Impedancia fase B",
                      "Factor de potencia", "Reactiva cobrada", "Reactiva / factura"],
            "Valor": [f"{miles(f['tension_nominal_v'])} V", "Sí" if f["firma_240v"] else "No detectadas",
                      f"{miles(f['z_fase_a_ohm'], 3)} Ω",
                      "-" if pd.isna(f["z_fase_b_ohm"]) else f"{miles(f['z_fase_b_ohm'], 3)} Ω",
                      miles(f["fp_inductivo"], 3), f"${miles(f['reactiva_mes_cop'])}/mes",
                      f"{miles(100 * f['reactiva_pct_factura'], 1)} %"],
        }), hide_index=True)
    with b:
        st.markdown("**Portafolio sugerido**")
        port = R["portafolio"][R["portafolio"]["id_service"] == hogar]
        for x in port.itertuples():
            st.success(f"**{x.prioridad}. {x.producto}**  \n{x.senal_origen}  \n"
                       f"{miles(x.kwh_ahorro_mes, 1)} kWh/mes · ${miles(x.cop_ahorro_cliente_mes)}/mes · "
                       f"{miles(1000 * x.kw_evitados_punta)} W menos en punta")
    with c3:
        st.markdown("**El Niño · CREG 101 120**")
        est = str(f["estado_creg"])
        st.metric("Consumo vs. meta", f"{miles(100 * f['ratio_meta'])} %",
                  f"{ICONO_ESTADO.get(est, '')} {est}", delta_color="off")
        st.write(f"Meta: **{miles(f['meta_kwh_dia'], 2)} kWh/día** · Con el plan: "
                 f"**{ICONO_ESTADO.get(p['estado_creg_con_plan'], '')} {p['estado_creg_con_plan']}**")
        st.write(f"Riesgo por alza tarifaria: **{ICONO_ESTADO.get(p['riesgo_alza_tarifaria'], '')} "
                 f"{p['riesgo_alza_tarifaria']}**")
        st.write(f"Plan: **{miles(p['kwh_ahorro_mes'], 1)} kWh/mes** y "
                 f"**{miles(1000 * p['kw_evitados_punta'])} W** menos en punta")

# ------------------------------------------------------------- Simulador
with tab3:
    st.subheader("Simulador del aporte ante El Niño para EPM")
    a, b, c = st.columns(3)
    hogares = a.number_input("Hogares residenciales", 10_000, 5_000_000, config.HOGARES_EPM_ESCALA, 50_000)
    adop = b.slider("Adopción del plan", 0, 100, 20, 5) / 100
    efect = c.slider("Efectividad real vs. estimada", 50, 120, 100, 5) / 100
    s = tablero.simular_nino(PLAN, int(hogares), adop, efect)
    c = st.columns(4)
    c[0].metric("Hogares adoptantes", miles(s["hogares_adoptantes"]))
    c[1].metric("MW evitados en punta", miles(s["MW_evitados_punta"], 1))
    c[2].metric("GWh ahorrados en 6 meses", miles(s["GWh_ahorrados_6m"], 1))
    c[3].metric("Clientes en riesgo por alza tarifaria", miles(s["clientes_en_riesgo"]))
    curva = pd.DataFrame({"Adopción (%)": range(0, 101, 5)})
    curva["MW evitados en punta"] = [tablero.simular_nino(PLAN, int(hogares), x / 100, efect)["MW_evitados_punta"]
                                     for x in curva["Adopción (%)"]]
    st.altair_chart(alt.Chart(curva).mark_line(color=AZUL, strokeWidth=2, point=True).encode(
        x="Adopción (%):Q", y="MW evitados en punta:Q",
        tooltip=["Adopción (%)", alt.Tooltip("MW evitados en punta:Q", format=".1f")]).properties(height=260))
    st.caption("Solo acciones inmediatas (eficiencia, revisión técnica, VPP y hábitos). "
               "El potencial solar se reporta aparte por requerir obra.")
    st.dataframe(R["aporte_escalado"], hide_index=True)

# ------------------------------------------------------------- Método
with tab4:
    a, b = st.columns(2)
    with a:
        st.markdown("**Modelo de mora** (panel factura-mes, sin fuga temporal)")
        st.dataframe(R["validacion_mora"], hide_index=True)
        st.markdown("**Variables con más peso** (logística estandarizada)")
        st.dataframe(R["coeficientes_mora"], hide_index=True)
    with b:
        st.markdown("**Validación de los pesos del ICE**")
        st.dataframe(R["validacion_pesos_ice"], hide_index=True)
        meta = R["metadatos"]
        st.write(f"Sensibilidad ±5 % por peso (2.000 simulaciones): Spearman mínimo "
                 f"**{meta['spearman_min_sensibilidad_ice']}**, medio **{meta['spearman_medio_sensibilidad_ice']}**.")
        st.markdown("**Segmentación (silueta por k)**")
        st.dataframe(R["siluetas_clustering"], hide_index=True)
    st.markdown("**Auditoría de datos por hogar**")
    st.dataframe(R["auditoria"])
    st.caption(f"Pipeline: {meta['lecturas']:,} lecturas en {meta['segundos']} s · semilla {meta['semilla']}.")
