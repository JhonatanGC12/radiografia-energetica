"""Orquestador reproducible: ETL -> señales -> modelos -> ICE -> portafolio -> El Niño.

Uso:
    python -m radiografia.pipeline --data-dir data/raw --out outputs

Escalabilidad: las señales por hogar (perfiles, NILM, impedancia) son
independientes entre hogares, así que se calculan por lotes de hogares
(`--lote`). En producción cada lote puede ir a un proceso o nodo distinto
(multiprocessing, Spark, Dask) sin cambiar la lógica.
"""

from __future__ import annotations

import argparse
import json
import logging
import time
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pandas as pd

from . import config, creg, diagnosticos, etl, fichas, ice, mora, nilm, nino, perfiles, portafolio, tarifa

log = logging.getLogger("radiografia")


def lotes_de_hogares(consumos: pd.DataFrame, tamano: int) -> Iterator[pd.DataFrame]:
    hogares = consumos["id_service"].unique()
    for i in range(0, len(hogares), tamano):
        yield consumos[consumos["id_service"].isin(hogares[i:i + tamano])]


def senales_por_hogar(consumos: pd.DataFrame, tamano_lote: int = 5000) -> pd.DataFrame:
    partes = []
    for lote in lotes_de_hogares(consumos, tamano_lote):
        ind = perfiles.indicadores(lote)
        fis = nilm.senales_fisicas(lote)
        usos = nilm.usos_finales(lote, ind["base_kwh_h"])
        partes.append(ind.join(fis).join(usos))
    return pd.concat(partes).sort_index()


def alertas_calidad(t: pd.DataFrame) -> pd.Series:
    """Alertas operativas: vivienda desocupada, falla de medida o posible pérdida no técnica."""
    mensajes = []
    for h in t.index:
        m = []
        if t.at[h, "ratio_meta"] < 0.30:
            m.append("Consumo casi nulo en el periodo del programa CREG: "
                     "posible vivienda desocupada o falla de medición")
        desv = t.at[h, "ciclos_desviados_pct"] if "ciclos_desviados_pct" in t else np.nan
        if pd.notna(desv) and desv >= 0.25:
            m.append(f"{100 * desv:.0f} % de los ciclos con diferencia >20 % entre medidor y factura: "
                     "revisar lectura/facturación (posible pérdida no técnica)")
        mensajes.append(" | ".join(m))
    return pd.Series(mensajes, index=t.index)


def ejecutar(data_dir: Path, out_dir: Path, tamano_lote: int = 5000,
             cfg: config.Config | None = None) -> dict[str, pd.DataFrame]:
    cfg = cfg or config.Config()
    t0 = time.perf_counter()
    datos = etl.cargar_todo(data_dir)
    consumos, facturas, corte = datos["consumos"], datos["facturas"], datos["fecha_corte"]
    log.info("ETL: %d lecturas, %d facturas", len(consumos), len(facturas))

    diagnostico = diagnosticos.calidad_electrica(consumos, facturas)
    perfil_solar = diagnosticos.perfil_autogeneracion(consumos, facturas)
    senales = senales_por_hogar(consumos, tamano_lote)
    senales = senales.drop(columns=["horas_tension_fuera_pct"], errors="ignore")
    segmento, siluetas = perfiles.segmentar(consumos, senales, seed=cfg.seed)

    tarifas = tarifa.completar(tarifa.inferir(facturas), senales.index)
    panel = mora.construir_panel(facturas, corte, tarifas["subsistencia_kwh"])
    validacion_mora = mora.evaluar(panel, seed=cfg.seed)
    scores, coef = mora.entrenar_y_puntuar(panel, seed=cfg.seed)

    inicio, creg_simulado = creg.inicio_programa(consumos)
    if creg_simulado:
        log.warning("Los datos no cubren el programa CREG (desde %s): se simula con los últimos 30 días.",
                    config.CREG_INICIO)
    piso = tarifas["subsistencia_kwh"].where(tarifas["estrato_inferido"] <= 3, 0.0)   # piso solo E1-3
    metas = creg.meta_individual(facturas, inicio, piso)
    sim = creg.simular(consumos, metas, scores["tarifa_kwh"], inicio, factor=tarifas["factor_creg"])
    sim_nino = creg.simular(consumos, metas, scores["tarifa_kwh"], inicio, nino.ESTRES_CONSUMO_NINO,
                            factor=tarifas["factor_creg"])

    reactiva_pct = (scores["reactiva_mes_cop"] / scores["factura_media_cop"]).rename("reactiva_pct_factura")
    t = (senales.join(segmento).join(scores).join(reactiva_pct).join(tarifas)
         .join(sim[["meta_kwh_dia", "kwh_dia_programa", "ratio_meta", "estado_creg",
                    "recargo_cop_mes", "kwh_gravados_mes"]])
         .join(diagnostico).join(perfil_solar))
    t = t.join(datos["auditoria"][["ratio_ami_factura", "ciclos_desviados_pct"]])
    t["alerta_calidad_datos"] = alertas_calidad(t)

    # Un consumo casi nulo no es eficiencia: se neutraliza (ratio 1) para el ICE.
    t_ice = t.assign(ratio_meta=t["ratio_meta"].where(t["ratio_meta"] >= 0.30, 1.0))
    sub = ice.subindices(t_ice)
    pesos = cfg.pesos.como_dict()
    t = t.join(sub)
    t["ICE"] = ice.calcular_ice(sub, pesos)
    t["banda_ICE"] = t["ICE"].map(ice.banda)
    validacion_ice = ice.validar_pesos(sub, pesos, seed=cfg.seed)
    t["estabilidad_banda_pct"] = validacion_ice["estabilidad_banda_pct"]

    top_largo, top_ancho = portafolio.recomendar(t)
    t = t.join(top_ancho)
    plan = nino.plan_por_hogar(t, top_largo, sim_nino)
    aporte = nino.aporte(plan, t["kwh_mes"])

    tabla_ice = _tabla_entregable(t, top_ancho, plan)
    resultados = {
        "tabla_ice": tabla_ice,
        "maestra": t,
        "portafolio": top_largo,
        "plan_nino": plan,
        "aporte_muestra": aporte["muestra"],
        "aporte_escalado": aporte["escalado"],
        "validacion_mora": validacion_mora,
        "coeficientes_mora": coef,
        "validacion_pesos_ice": validacion_ice["comparacion"],
        "siluetas_clustering": siluetas,
        "auditoria": datos["auditoria"],
        "curvas_24h": perfiles.curva_24h(consumos),
        "diagnostico_electrico": diagnostico,
        "perfil_autogeneracion": perfil_solar,
    }
    meta = {
        "version_esquema_salidas": config.VERSION_ESQUEMA_SALIDAS,
        "segundos": round(time.perf_counter() - t0, 2),
        "hogares": int(len(t)),
        "lecturas": int(len(consumos)),
        "spearman_min_sensibilidad_ice": validacion_ice["spearman_min_sensibilidad"],
        "spearman_medio_sensibilidad_ice": validacion_ice["spearman_medio_sensibilidad"],
        "pesos_ice": pesos,
        "semilla": cfg.seed,
        "fecha_corte": str(corte.date()),
        "inicio_programa_creg": str(inicio.date()),
        "creg_simulado": bool(creg_simulado),
        "estratos_inferidos": {int(k): int(v) for k, v in tarifas["estrato_inferido"].value_counts().items()},
    }
    _exportar(resultados, meta, out_dir)
    fichas.generar(resultados, out_dir)
    log.info("Pipeline completo en %.1f s", meta["segundos"])
    return resultados


def _tabla_entregable(t: pd.DataFrame, top: pd.DataFrame, plan: pd.DataFrame) -> pd.DataFrame:
    cols = {
        "segmento_energetico": "segmento_energetico",
        "ICE": "ICE",
        "banda_ICE": "banda_ICE",
        "S_eficiencia": "S_eficiencia",
        "S_punta": "S_punta",
        "S_calidad": "S_calidad",
        "S_pago": "S_pago",
        "kwh_mes": "consumo_kwh_mes",
        "base_pct": "carga_permanente_pct",
        "estrato_inferido": "estrato_inferido",
        "p_mora": "prob_mora",
        "estado_creg": "estado_creg_101120",
        "ratio_meta": "consumo_vs_meta_creg",
        "alerta_calidad_datos": "alerta_calidad_datos",
        "diagnostico_calidad_electrica": "diagnostico_calidad_electrica",
        "alerta_tecnica_preventiva": "alerta_tecnica_preventiva",
        "fases_activas": "fases_activas",
        "tipo_acometida": "tipo_acometida",
        "reactive_ex_horas_pct": "reactive_ex_horas_pct",
        "reactive_in_ex_horas_pct": "reactive_in_ex_horas_pct",
        "factor_potencia_promedio": "factor_potencia_promedio",
        "factor_potencia_total": "factor_potencia_total",
        "factor_potencia_motores": "factor_potencia_motores",
        "horas_motor": "horas_motor",
        "horas_tension_fuera_pct": "horas_tension_fuera_pct",
        "corriente_asimetria_promedio_pct": "corriente_asimetria_promedio_pct",
        "horas_corriente_desbalance_pct": "horas_corriente_desbalance_pct",
        "cop_reactiva_exceso_historico": "cop_reactiva_exceso_historico",
        "perfil_autogeneracion": "perfil_autogeneracion",
        "consumo_diurno_kwh_mes": "consumo_diurno_kwh_mes",
        "consumo_punta_nocturna_kwh_mes": "consumo_punta_nocturna_kwh_mes",
        "inyeccion_solar_kwh_mes": "inyeccion_solar_kwh_mes",
        "kwh_exc1_ultima_factura": "kwh_exc1_ultima_factura",
        "kwh_exc2_ultima_factura": "kwh_exc2_ultima_factura",
        "tarifa_unitaria_exc1": "tarifa_unitaria_exc1",
        "tarifa_unitaria_exc2": "tarifa_unitaria_exc2",
        "cantidad_comercializacion_excedentes": "cantidad_comercializacion_excedentes",
        "tarifa_comercializacion_excedentes": "tarifa_comercializacion_excedentes",
        "cop_comercializacion_excedentes": "cop_comercializacion_excedentes",
    }
    out = t[list(cols)].rename(columns=cols)
    out["carga_permanente_pct"] *= 100
    out = out.join(top[["producto_1", "producto_2", "producto_3",
                        "senal_1", "senal_2", "senal_3",
                        "paquete_recomendado_sin_redundancia", "kwh_ahorro_mes",
                        "cop_ahorro_cliente_mes", "cop_valor_epm_mes"]])
    out = out.join(plan[["kw_evitados_punta", "riesgo_alza_tarifaria"]])
    num = out.select_dtypes("number").columns
    out[num] = out[num].round(3)
    return out.sort_values("ICE", ascending=False)


def _exportar(res: dict[str, pd.DataFrame], meta: dict, out_dir: Path) -> None:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for nombre, df in res.items():
        df.to_csv(out_dir / f"{nombre}.csv", index=not isinstance(df.index, pd.RangeIndex),
                  encoding="utf-8")
    (out_dir / "metadatos.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2, default=_json_default), encoding="utf-8")


def _json_default(o: object) -> object:
    if isinstance(o, (np.integer, np.floating)):
        return o.item()
    raise TypeError(type(o))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Radiografía Energética del Hogar - pipeline ICE")
    ap.add_argument("--data-dir", type=Path, default=Path("data/raw"))
    ap.add_argument("--out", type=Path, default=Path("outputs"))
    ap.add_argument("--lote", type=int, default=5000, help="hogares por lote")
    args = ap.parse_args(argv)
    if args.lote < 1:
        ap.error("--lote debe ser >= 1")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    ejecutar(args.data_dir, args.out, args.lote)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
