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
import streamlit.components.v1 as componentes

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

from radiografia import config, marca, tablero, tema  # noqa: E402

GRIS = "#9a9a9a"
COLOR_ESTADO = {"Ahorro reconocido": "#0aac23", "Neutral": "#fbb315", "Recargo": "#dc3c3d"}
ICONO_ESTADO = {"Ahorro reconocido": "✔", "Neutral": "●", "Recargo": "▲",
                "Bajo": "✔", "Medio": "●", "Alto": "▲"}

st.set_page_config(page_title="Radiografía Energética del Hogar", page_icon="⚡", layout="wide")

MARCA = marca.cargar()
DATA_DIR = Path(os.environ.get("RADIOGRAFIA_DATA", str(RAIZ / "data" / "raw")))
OUT_DIR = Path(os.environ.get("RADIOGRAFIA_OUT", str(RAIZ / "outputs")))

# Tema de marca: colores validados como #RRGGBB en marca.py (no se inyecta texto libre)
st.markdown(f"<style>{tema.css_animaciones(MARCA)}{tema.css_streamlit(MARCA)}</style>", unsafe_allow_html=True)
AZUL = MARCA.oscuro   # serie única de los gráficos en el verde oscuro de la marca (contraste 5,9:1)
if MARCA.logo and MARCA.logo.is_file():
    st.logo(str(MARCA.logo))


@st.cache_data(show_spinner=False)
def cargar(out_dir: str, version: float) -> dict:  # version invalida la caché al recalcular
    del version
    return tablero.cargar_salidas(Path(out_dir))


def fila_hogar(r: dict, hogar: str) -> pd.Series:
    """Combina resultados del hogar y tolera un módulo tablero aún cacheado por Streamlit."""
    combinar = getattr(tablero, "fila_hogar", None)
    if callable(combinar):
        return combinar(r, hogar)
    fila = r["maestra"].loc[hogar]
    for nombre in ("tabla_ice", "diagnostico_electrico", "perfil_autogeneracion"):
        if nombre in r and hogar in r[nombre].index:
            fila = fila.combine_first(r[nombre].loc[hogar])
    return fila


BANDAS = ["Crítico", "Vulnerable", "En transición", "Ejemplar"]
COLOR_BANDA = {"Crítico": "#dc3c3d", "Vulnerable": "#fbb315", "En transición": MARCA.primario,
               "Ejemplar": MARCA.oscuro}
COLOR_RIESGO = {"Bajo": MARCA.oscuro, "Medio": "#fbb315", "Alto": "#dc3c3d"}
ESCALA_BANDA = alt.Scale(domain=BANDAS, range=[COLOR_BANDA[b] for b in BANDAS])


def pill(texto: str, color: str, icono: str = "") -> str:
    """Etiqueta de estado: color + ícono + texto (nunca solo color). Texto escapado."""
    return (f'<span style="display:inline-block;border:2px solid {color};border-radius:999px;'
            f'padding:3px 14px;margin:4px 10px 4px 0;font-weight:700;font-size:.9rem;background:#fff">'
            f'{icono} {html.escape(str(texto))}</span>')


def tabla_ice_config() -> dict:
    barra = st.column_config.ProgressColumn
    cfg = {c: barra(c.replace("S_", "").capitalize() if c != "ICE" else "ICE", min_value=0, max_value=100,
                    format="%.0f") for c in ("ICE", "S_eficiencia", "S_punta", "S_calidad", "S_pago")}
    cfg["prob_mora"] = barra("P(mora)", min_value=0, max_value=1, format="%.2f")
    cfg["consumo_kwh_mes"] = st.column_config.NumberColumn("kWh/mes", format="%.0f")
    cfg["carga_permanente_pct"] = st.column_config.NumberColumn("Carga perm. %", format="%.0f")
    cfg["consumo_vs_meta_creg"] = st.column_config.NumberColumn("Consumo / meta CREG", format="%.2f")
    cfg["kwh_ahorro_mes"] = st.column_config.NumberColumn("Ahorro kWh/mes", format="%.1f")
    cfg["cop_ahorro_cliente_mes"] = st.column_config.NumberColumn("Ahorro $/mes", format="$%.0f")
    cfg["cop_valor_epm_mes"] = st.column_config.NumberColumn("Valor EPM $/mes", format="$%.0f")
    cfg["kw_evitados_punta"] = st.column_config.NumberColumn("kW evitados en punta", format="%.3f")
    etiquetas = {"segmento_energetico": "Segmento", "banda_ICE": "Banda", "estrato_inferido": "Estrato",
                 "estado_creg_101120": "CREG 101 120", "alerta_calidad_datos": "Alerta de datos",
                 "diagnostico_calidad_electrica": "Diagnóstico eléctrico",
                 "alerta_tecnica_preventiva": "Alerta técnica",
                 "perfil_autogeneracion": "Perfil solar",
                 "paquete_recomendado_sin_redundancia": "Paquete compatible",
                 "fases_activas": "Fases activas",
                 "producto_1": "Producto 1", "producto_2": "Producto 2", "producto_3": "Producto 3",
                 "senal_1": "Señal producto 1", "senal_2": "Señal producto 2",
                 "senal_3": "Señal producto 3",
                 "riesgo_alza_tarifaria": "Riesgo tarifario"}
    for columna, titulo in {
        "reactive_ex_horas_pct": "Horas reactiva exceso %",
        "reactive_in_ex_horas_pct": "Horas reactiva inductiva exceso %",
        "factor_potencia_promedio": "Factor de potencia promedio",
        "factor_potencia_total": "Factor de potencia total",
        "factor_potencia_motores": "Factor de potencia motores",
        "horas_tension_fuera_pct": "Tensión fuera rango %",
        "corriente_asimetria_promedio_pct": "Asimetría corriente %",
        "horas_corriente_desbalance_pct": "Horas desbalance corriente %",
        "cop_reactiva_exceso_historico": "COP pagados por reactiva",
        "consumo_diurno_kwh_mes": "Consumo diurno kWh/mes",
        "consumo_punta_nocturna_kwh_mes": "Consumo punta kWh/mes",
        "inyeccion_solar_kwh_mes": "Inyección solar kWh/mes",
        "kwh_exc1_ultima_factura": "Excedente Exc1 última factura",
        "kwh_exc2_ultima_factura": "Excedente Exc2 última factura",
        "tarifa_unitaria_exc1": "Tarifa Exc1",
        "tarifa_unitaria_exc2": "Tarifa Exc2",
        "cop_comercializacion_excedentes": "Comercialización excedentes COP",
    }.items():
        cfg[columna] = st.column_config.NumberColumn(titulo, format="%.2f")
    cfg.update({k: st.column_config.Column(v) for k, v in etiquetas.items()})
    return cfg


NOMBRES_VARIABLES_MORA = {
    "atrasos_previos_pct": "% de facturas anteriores pagadas tarde",
    "reactiva_pct_factura": "Peso de la reactiva en la factura",
    "trae_intereses_mora": "La factura trae intereses de mora",
    "log_valor": "Valor de la factura (log)",
    "valor_vs_historia": "Valor vs. su promedio histórico",
    "pse_previo_pct": "% de pagos por PSE",
    "atraso_ultimo_conocido": "Pagó tarde la última factura vencida",
    "kwh_vs_historia": "Consumo vs. su promedio histórico",
    "sobre_subsistencia": "Consumo sobre la subsistencia",
}


def legible(df: pd.DataFrame, nombres: dict[str, str]) -> pd.DataFrame:
    return df.rename(columns=nombres)


def miles(x: float, nd: int = 0) -> str:
    return "—" if pd.isna(x) else f"{x:,.{nd}f}".replace(",", "X").replace(".", ",").replace("X", ".")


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
    elif all(estado.values()):
        st.info("Las salidas no existen o son de una versión anterior. Pulse **Ejecutar análisis** para actualizarlas.")

st.markdown(tema.barra_superior(MARCA, ("ICE", "NILM físico", "CREG 101 120", "El Niño")),
            unsafe_allow_html=True)
st.markdown(tema.hero(MARCA, MARCA.producto, f"{MARCA.eslogan} · ICE + NILM físico + gemelo CREG 101 120",
                      "Analítica del hogar para EPM"), unsafe_allow_html=True)
if os.environ.get("RADIOGRAFIA_DEMO_SINTETICA") == "1":
    st.warning("DEMO: estos datos son sintéticos y solo ilustran el funcionamiento; no son resultados del reto.")

if not tablero.salidas_listas(OUT_DIR):
    st.info("👈 Cargue los 5 CSV del reto o pulse **Ejecutar análisis** para crear/actualizar las salidas.")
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
_estr = META.get("estratos_inferidos", {})
_estr_txt = ", ".join(f"estrato {'5-6' if int(k) >= 5 else k}: {v} hogares" for k, v in sorted(_estr.items())) or "-"
st.caption(f"Corte de cartera inferido de los datos: {META.get('fecha_corte', '-')} · Estratos inferidos: {_estr_txt}")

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
    c[4].metric("Riesgo tarifario: alto · vigilancia",
                f"{int(AM['clientes_riesgo_alto'])} · {int(AM['clientes_riesgo_medio'])}",
                help="Alto: pagaría recargo CREG con El Niño y tiene pagos frágiles. Vigilancia: solo una de las dos.")

    izq, der = st.columns([3, 2])
    with izq:
        st.subheader("ICE por hogar")
        df = T.reset_index().rename(columns={"index": "id_service"})
        barras = alt.Chart(df).mark_bar(cornerRadiusEnd=4).encode(
            color=alt.Color("banda_ICE:N", scale=ESCALA_BANDA, title="Banda",
                            legend=alt.Legend(orient="top")),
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
        disp = alt.Chart(df).mark_circle(size=160, stroke="white", strokeWidth=2, opacity=.9).encode(
            color=alt.Color("banda_ICE:N", scale=ESCALA_BANDA, title="Banda", legend=None),
            x=alt.X("consumo_kwh_mes:Q", title="kWh/mes"),
            y=alt.Y("prob_mora:Q", title="Probabilidad de mora", axis=alt.Axis(format="%")),
            tooltip=["id_service", alt.Tooltip("consumo_kwh_mes:Q", format=".0f"),
                     alt.Tooltip("prob_mora:Q", format=".0%"), "estado_creg_101120", "producto_1"],
        ).properties(height=250)
        st.altair_chart(disp)
        st.subheader("Bandas del ICE")
        st.dataframe(T["banda_ICE"].value_counts().rename("hogares"))

    st.subheader("Tabla del ICE (entregable)")
    st.dataframe(T, hide_index=False, column_config=tabla_ice_config())
    st.download_button("Descargar tabla del ICE (CSV)", T.to_csv().encode("utf-8"), "tabla_ice.csv", "text/csv")

# ------------------------------------------------------------- Por hogar
with tab2:
    hogar = st.selectbox("Hogar", list(T.index), index=list(T.index).index("H15") if "H15" in T.index else 0)
    f, p = fila_hogar(R, hogar), PLAN.loc[hogar]
    c = st.columns(4)
    c[0].metric("ICE (0-100)", miles(f["ICE"], 0))
    c[1].metric("Consumo", f"{miles(f['kwh_mes'])} kWh/mes")
    c[2].metric("Carga permanente", f"{miles(100 * f['base_pct'])} %")
    c[3].metric("Probabilidad de mora", f"{miles(100 * f['p_mora'])} %")
    banda = str(f["banda_ICE"])
    st.markdown(
        pill(f"ICE {banda}", COLOR_BANDA.get(banda, GRIS), "▲" if banda == "Crítico" else "●")
        + pill(f"Segmento: {f['segmento_energetico']}", MARCA.primario, "⌂")
        + pill("Estrato " + ("5-6" if int(f.get("estrato_inferido", 3)) >= 5
                             else str(int(f.get("estrato_inferido", 3)))), GRIS, "≡")
        + pill(f"CREG: {f['estado_creg']}", COLOR_ESTADO.get(str(f["estado_creg"]), GRIS),
               ICONO_ESTADO.get(str(f["estado_creg"]), ""))
        + pill(f"Riesgo tarifario {p['riesgo_alza_tarifaria']}", COLOR_RIESGO.get(p["riesgo_alza_tarifaria"], GRIS),
               ICONO_ESTADO.get(p["riesgo_alza_tarifaria"], "")),
        unsafe_allow_html=True)
    if isinstance(f.get("alerta_calidad_datos"), str) and f["alerta_calidad_datos"]:
        st.warning(f["alerta_calidad_datos"])

    a, b = st.columns(2)
    with a:
        st.markdown("**¿Cómo y cuándo consume?** · curva horaria promedio")
        cl = tablero.curva_larga(R, hogar)
        linea = alt.Chart(cl).mark_line(color=AZUL, strokeWidth=2.5,
                                        point=alt.OverlayMarkDef(size=60, color=AZUL, filled=True)).encode(
            x=alt.X("hora:Q", scale=alt.Scale(domain=[0, 23]), title="Hora del día"),
            y=alt.Y("kWh por hora:Q", title="kWh por hora"),
            tooltip=["hora", alt.Tooltip("kWh por hora:Q", format=".3f"), "franja"])
        base = alt.Chart(cl).mark_rule(color=GRIS, strokeDash=[5, 4]).encode(
            y=alt.Y("mean(carga_permanente):Q", title="kWh por hora"), tooltip=[alt.Tooltip("mean(carga_permanente):Q",
                                                               title="Carga permanente", format=".3f")])
        punta = alt.Chart(pd.DataFrame({"a": [min(config.HORAS_PUNTA) - 0.5],
                                        "b": [max(config.HORAS_PUNTA) + 0.5]})).mark_rect(
            color="#F4F8EC").encode(x="a:Q", x2="b:Q")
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
            "Señal": ["Fases activas", "Acometida", "Tensión nominal", "Cargas de 240 V",
                      "Impedancia fase A", "Impedancia fase B", "Factor de potencia total",
                      "Factor de potencia motores", "Horas con motores",
                      "Horas con reactiva en exceso", "Horas con reactiva inductiva en exceso",
                      "Horas con tensión fuera de rango", "Asimetría media de corriente",
                      "COP pagados por reactiva en exceso"],
            "Valor": [f["fases_activas"], f["tipo_acometida"], f"{miles(f['tension_nominal_v'])} V",
                      "Sí" if f["firma_240v"] else "No detectadas",
                      f"{miles(f['z_fase_a_ohm'], 3)} Ω",
                      "-" if pd.isna(f["z_fase_b_ohm"]) else f"{miles(f['z_fase_b_ohm'], 3)} Ω",
                      miles(f["factor_potencia_total"], 3), miles(f["factor_potencia_motores"], 3),
                      str(int(f["horas_motor"])), f"{miles(f['reactive_ex_horas_pct'], 1)} %",
                      f"{miles(f['reactive_in_ex_horas_pct'], 1)} %",
                      f"{miles(f['horas_tension_fuera_pct'], 1)} %",
                      "-" if pd.isna(f["corriente_asimetria_promedio_pct"]) else
                      f"{miles(f['corriente_asimetria_promedio_pct'], 1)} %",
                      f"${miles(f['cop_reactiva_exceso_historico'])}"],
        }), hide_index=True)
        if f["alerta_tecnica_preventiva"]:
            st.warning(f["diagnostico_calidad_electrica"])
    with b:
        st.markdown(f"**Perfil solar:** {f['perfil_autogeneracion']}")
        st.caption(
            f"Diurno {miles(f['consumo_diurno_kwh_mes'], 1)} kWh/mes · "
            f"punta {miles(f['consumo_punta_nocturna_kwh_mes'], 1)} kWh/mes · "
            f"inyección solar {miles(f['inyeccion_solar_kwh_mes'], 1)} kWh/mes"
        )
        st.markdown(
            f"**Paquete sin redundancia:** {f['paquete_recomendado_sin_redundancia'] or 'Sin oferta elegible'}"
        )
        st.markdown("**Liquidación de excedentes en la última factura**")
        st.dataframe(pd.DataFrame({
            "Concepto": ["Excedentes Exc1", "Excedentes Exc2", "Comercialización"],
            "Cantidad (kWh)": [f["kwh_exc1_ultima_factura"], f["kwh_exc2_ultima_factura"],
                               f["cantidad_comercializacion_excedentes"]],
            "Tarifa unitaria": [f["tarifa_unitaria_exc1"], f["tarifa_unitaria_exc2"],
                                f["tarifa_comercializacion_excedentes"]],
            "COP": ["—", "—", f"${miles(f['cop_comercializacion_excedentes'])}"],
        }), hide_index=True)
        st.markdown("**Productos sugeridos · señal y ahorro neto estimado**")
        port = R["portafolio"][R["portafolio"]["id_service"] == hogar]
        for x in port.itertuples():
            st.success(f"**{x.prioridad}. {x.producto}**  \n{x.senal_origen}  \n"
                       f"{miles(x.kwh_ahorro_mes, 1)} kWh/mes · ${miles(x.cop_ahorro_cliente_mes)}/mes · "
                       f"{miles(1000 * x.kw_evitados_punta)} W menos en punta")
    with c3:
        st.markdown("**El Niño · CREG 101 120**")
        est = str(f["estado_creg"])
        st.metric("Consumo vs. meta individual", f"{miles(100 * f['ratio_meta'])} %")
        con_plan = str(p["estado_creg_con_plan"])
        st.markdown("<div style='line-height:2.4'>Hoy:&nbsp; "
                    + pill(est, COLOR_ESTADO.get(est, GRIS), ICONO_ESTADO.get(est, ""))
                    + "<br>Con el plan:&nbsp; " + pill(con_plan, COLOR_ESTADO.get(con_plan, GRIS),
                                                       ICONO_ESTADO.get(con_plan, "")) + "</div>",
                    unsafe_allow_html=True)
        st.write(f"Meta: **{miles(f['meta_kwh_dia'], 2)} kWh/día** · Plan: **{miles(p['kwh_ahorro_mes'], 1)} "
                 f"kWh/mes** y **{miles(1000 * p['kw_evitados_punta'])} W** menos en punta")

    # Ficha completa dentro de la app (iframe aislado del resto de la página)
    ficha = tablero.ficha_html(OUT_DIR, hogar)
    if ficha:
        with st.expander(f"📄 Ver la ficha completa de {hogar}", expanded=False):
            componentes.html(ficha, height=1250, scrolling=True)
        st.download_button(f"Descargar ficha de {hogar} (HTML)", ficha.encode("utf-8"),
                           f"ficha_{hogar}.html", "text/html")

# ------------------------------------------------------------- Simulador
with tab3:
    st.subheader("Simulador del aporte ante El Niño para EPM")
    a, b, c = st.columns(3)
    hogares = a.number_input("Hogares residenciales", 10_000, 5_000_000, config.HOGARES_EPM_ESCALA, 50_000)
    adop = b.slider("Adopción del plan (%)", 0, 100, 20, 5) / 100
    efect = c.slider("Efectividad real vs. estimada (%)", 50, 120, 100, 5) / 100
    s = tablero.simular_nino(PLAN, int(hogares), adop, efect)
    kwh_hogar = float(M["kwh_mes"].mean())
    equivalentes = s["GWh_ahorrados_6m"] * 1e6 / (kwh_hogar * config.MESES_NINO) if kwh_hogar else 0.0
    c = st.columns(3)
    c[0].metric("Hogares que adoptan el plan", miles(s["hogares_adoptantes"]))
    c[1].metric("MW evitados en la punta (6-10 p. m.)", miles(s["MW_evitados_punta"], 1))
    c[2].metric("GWh ahorrados en 6 meses", miles(s["GWh_ahorrados_6m"], 1),
                help="Solo acciones inmediatas; el potencial solar se reporta aparte por requerir obra.")
    c = st.columns(3)
    c[0].metric("Equivale a abastecer", f"{miles(equivalentes)} hogares",
                help="Hogares promedio de la muestra abastecidos durante los 6 meses con la energía ahorrada")
    c[1].metric("Clientes en riesgo tarifario ALTO", miles(s["clientes_riesgo_alto"]),
                help="Pagarían recargo CREG con El Niño y además tienen pagos frágiles (p(mora) ≥ 50 %)")
    c[2].metric("Clientes en vigilancia", miles(s["clientes_en_vigilancia"]),
                help="Cumplen solo una de las dos condiciones: priorizar comunicación preventiva")
    curva = pd.DataFrame({"Adopción (%)": range(0, 101, 5)})
    curva["MW evitados en punta"] = [tablero.simular_nino(PLAN, int(hogares), x / 100, efect)["MW_evitados_punta"]
                                     for x in curva["Adopción (%)"]]
    actual = curva[curva["Adopción (%)"] == round(adop * 100)]
    st.altair_chart((alt.Chart(curva).mark_area(color=MARCA.primario, opacity=.18, line=False).encode(
        x="Adopción (%):Q", y="MW evitados en punta:Q")
        + alt.Chart(curva).mark_line(color=AZUL, strokeWidth=2.5).encode(
        x="Adopción (%):Q", y="MW evitados en punta:Q",
        tooltip=["Adopción (%)", alt.Tooltip("MW evitados en punta:Q", format=".1f")])
        + alt.Chart(actual).mark_point(size=220, filled=True, color=MARCA.acento).encode(
        x="Adopción (%):Q", y="MW evitados en punta:Q",
        tooltip=["Adopción (%)", alt.Tooltip("MW evitados en punta:Q", format=".1f")])).properties(height=260))
    st.caption("El punto naranja es el escenario elegido. Extrapolación lineal del promedio por hogar de la muestra.")
    esc = R["aporte_escalado"].copy()
    tabla = pd.DataFrame({
        "Escenario": esc["escenario"],
        "Adopción": [f"{miles(x)} %" for x in esc["adopcion_pct"]],
        "Hogares": [miles(x) for x in esc["hogares_adoptantes"]],
        "MW en punta": [miles(x, 1) for x in esc["MW_evitados_punta"]],
        "GWh en 6 meses": [miles(x, 1) for x in esc["GWh_ahorrados_6m"]],
    })
    st.dataframe(tabla, hide_index=True)

# ------------------------------------------------------------- Método
with tab4:
    a, b = st.columns(2)
    with a:
        st.markdown("**Modelo de mora** (panel factura-mes, sin fuga temporal)")
        st.dataframe(legible(R["validacion_mora"], {"modelo": "Modelo", "validacion": "Validación",
                                                    "roc_auc": "ROC-AUC ↑", "pr_auc": "PR-AUC ↑",
                                                    "brier": "Brier ↓"}), hide_index=True)
        st.caption("↑ más alto es mejor · ↓ más bajo es mejor. La referencia es predecir siempre la tasa promedio.")
        st.markdown("**Variables con más peso** (logística estandarizada)")
        coef = R["coeficientes_mora"].assign(variable=lambda d: d["variable"].map(NOMBRES_VARIABLES_MORA)
                                             .fillna(d["variable"]))
        st.dataframe(legible(coef, {"variable": "Variable", "coef_estandarizado": "Peso (estandarizado)",
                                    "odds_ratio_por_1_desv": "Multiplica el riesgo por"}), hide_index=True)
    with b:
        st.markdown("**Validación de los pesos del ICE**")
        st.dataframe(legible(R["validacion_pesos_ice"], {
            "metodo": "Método", "S_eficiencia": "Eficiencia", "S_punta": "Punta", "S_calidad": "Calidad",
            "S_pago": "Pago", "spearman_vs_estrategico": "Coincidencia del ranking (Spearman)"}),
            hide_index=True)
        meta = R["metadatos"]
        st.write(f"Sensibilidad ±5 % por peso (2.000 simulaciones): Spearman mínimo "
                 f"**{meta['spearman_min_sensibilidad_ice']}**, medio **{meta['spearman_medio_sensibilidad_ice']}**.")
        st.markdown("**Segmentación (silueta por k)**")
        st.dataframe(legible(R["siluetas_clustering"], {"k": "Número de grupos", "silueta": "Silueta"}),
                     hide_index=True)
        st.caption("Silueta baja (≈0,18): los hábitos forman un continuo; los segmentos se usan como arquetipos.")
    st.markdown("**Auditoría de datos por hogar**")
    st.dataframe(R["auditoria"])
    st.caption(f"Pipeline: {meta['lecturas']:,} lecturas en {meta['segundos']} s · semilla {meta['semilla']}.")
