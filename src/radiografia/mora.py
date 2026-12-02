"""Salud de pago: probabilidad de mora (pilar 2, supervisado).

Con 22 hogares, un modelo por hogar memorizaría. Se modela el panel
factura-mes (~300 facturas) y cada variable usa solo información conocida en
la fecha de emisión de la factura (sin fuga temporal):

  * El atraso de una factura anterior solo se usa si su vencimiento ya pasó
    al emitir la factura actual (en ese momento ya se sabe si se pagó a tiempo).
  * El uso de PSE solo se cuenta en facturas pagadas antes de la emisión actual.

Validación: GroupKFold por hogar (generaliza a hogares no vistos) y corte
temporal (entrena con el pasado, evalúa los últimos meses).
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from . import config

VARIABLES = [
    "log_valor",
    "valor_vs_historia",
    "kwh_vs_historia",
    "reactiva_pct_factura",
    "trae_intereses_mora",
    "atrasos_previos_pct",
    "atraso_ultimo_conocido",
    "pse_previo_pct",
    "sobre_subsistencia",
]


def construir_panel(facturas: pd.DataFrame, fecha_corte: pd.Timestamp,
                    subsistencia_kwh: pd.Series | None = None) -> pd.DataFrame:
    f = facturas[facturas["state"] != "Cancelada"].copy()
    f = f.sort_values(["id_service", "date"]).reset_index(drop=True)

    vencida = f["date_expiration"] < fecha_corte
    pagada_tarde = f["date_payment"] > f["date_expiration"]
    sin_pagar_vencida = f["date_payment"].isna() & vencida
    f["mora"] = (pagada_tarde | sin_pagar_vencida).astype(int)
    f["etiqueta_conocida"] = f["date_payment"].notna() | vencida

    f = pd.concat([f, _historia_sin_fuga(f)], axis=1)
    f["log_valor"] = np.log1p(f["payment_value"].clip(lower=0))
    f["reactiva_pct_factura"] = f["cop_reactiva"] / f["payment_value"].where(f["payment_value"] > 0)
    f["trae_intereses_mora"] = (f["cop_intereses_mora"] > 0).astype(float)
    limite = (f["id_service"].map(subsistencia_kwh).fillna(config.SUBSISTENCIA_KWH_MES)
              if subsistencia_kwh is not None else config.SUBSISTENCIA_KWH_MES)
    f["sobre_subsistencia"] = (f["kwh_facturado"] > limite).astype(float)
    return f


def _historia_sin_fuga(f: pd.DataFrame) -> pd.DataFrame:
    """Variables históricas de cada factura usando solo lo conocido a su emisión.

    Vectorizado: une cada factura con las facturas previas de su mismo hogar
    (k facturas por hogar -> k^2 pares, con k ~ 12-24 acotado por la ventana),
    de modo que el costo crece linealmente con el número de hogares.
    """
    cur = f[["id_service", "date", "payment_value", "kwh_facturado"]].reset_index(names="fila")
    prev = f[["id_service", "date", "date_expiration", "date_payment", "pago_digital",
              "payment_value", "kwh_facturado"]].add_suffix("_p").rename(
        columns={"id_service_p": "id_service"})
    pares = cur.merge(prev, on="id_service")
    pares = pares[pares["date_p"] < pares["date"]]

    conocida = pares["date_expiration_p"] < pares["date"]
    atraso = pares["date_payment_p"].isna() | (pares["date_payment_p"] > pares["date_expiration_p"])
    pagada_antes = pares["date_payment_p"] < pares["date"]

    g = pares.groupby("fila")
    hist = pd.DataFrame({
        "valor_hist": g["payment_value_p"].mean(),
        "kwh_hist": g["kwh_facturado_p"].mean(),
    })
    con = pares[conocida].assign(atraso=atraso[conocida].astype(float))
    hist["atrasos_previos_pct"] = con.groupby("fila")["atraso"].mean()
    hist["atraso_ultimo_conocido"] = con.sort_values("date_p").groupby("fila")["atraso"].last()
    hist["pse_previo_pct"] = (
        pares[pagada_antes].groupby("fila")["pago_digital_p"].mean().astype(float))

    hist = hist.reindex(cur["fila"])
    out = pd.DataFrame(index=f.index)
    out["atrasos_previos_pct"] = hist["atrasos_previos_pct"].to_numpy()
    out["atraso_ultimo_conocido"] = hist["atraso_ultimo_conocido"].to_numpy()
    out["pse_previo_pct"] = hist["pse_previo_pct"].to_numpy()
    out["valor_vs_historia"] = (cur["payment_value"] / hist["valor_hist"].to_numpy()).fillna(1.0).to_numpy()
    out["kwh_vs_historia"] = (cur["kwh_facturado"] / hist["kwh_hist"].to_numpy()).fillna(1.0).to_numpy()
    return out.replace([np.inf, -np.inf], np.nan)


def _imputar(X: pd.DataFrame, medianas: pd.Series) -> pd.DataFrame:
    return X.fillna(medianas).fillna(0.0)


def _modelos(seed: int) -> dict:
    return {
        "logistica": make_pipeline(StandardScaler(), LogisticRegression(C=0.5, max_iter=2000)),
        "gradient_boosting": HistGradientBoostingClassifier(
            max_depth=3, learning_rate=0.05, max_iter=150, min_samples_leaf=15, random_state=seed),
    }


def _metricas(y: np.ndarray, p: np.ndarray) -> dict[str, float]:
    if len(np.unique(y)) < 2:
        return {"roc_auc": np.nan, "pr_auc": np.nan, "brier": brier_score_loss(y, p)}
    return {
        "roc_auc": roc_auc_score(y, p),
        "pr_auc": average_precision_score(y, p),
        "brier": brier_score_loss(y, p),
    }


def _entrenable(y: np.ndarray, minimo_por_clase: int = 5) -> bool:
    """Un clasificador necesita ejemplos de las dos clases (a tiempo y en mora)."""
    return len(y) > 0 and min(int((y == 0).sum()), int((y == 1).sum())) >= minimo_por_clase


def evaluar(panel: pd.DataFrame, seed: int = config.SEED) -> pd.DataFrame:
    d = panel[panel["etiqueta_conocida"]].reset_index(drop=True)
    y = d["mora"].to_numpy()
    grupos = d["id_service"].to_numpy()
    resultados = []
    n_grupos = len(np.unique(grupos))
    if not _entrenable(y) or n_grupos < 3:
        base = float(y.mean()) if len(y) else np.nan
        return pd.DataFrame([{"modelo": "referencia (tasa base)",
                              "validacion": "Datos insuficientes para entrenar: se usa la tasa histórica",
                              "roc_auc": np.nan, "pr_auc": base, "brier": np.nan}])

    for nombre, _ in _modelos(seed).items():
        # 1) GroupKFold por hogar
        oof = np.full(len(d), y.mean())
        for tr, te in GroupKFold(n_splits=min(5, n_grupos)).split(d, y, grupos):
            if not _entrenable(y[tr], 1):
                continue
            med = d.iloc[tr][VARIABLES].median()
            m = _modelos(seed)[nombre]
            m.fit(_imputar(d.iloc[tr][VARIABLES], med), y[tr])
            oof[te] = m.predict_proba(_imputar(d.iloc[te][VARIABLES], med))[:, 1]
        resultados.append({"modelo": nombre, "validacion": "GroupKFold por hogar", **_metricas(y, oof)})

        # 2) Corte temporal: últimos 4 meses como prueba
        corte = d["date"].max() - pd.DateOffset(months=4)
        tr, te = d["date"] <= corte, d["date"] > corte
        if not _entrenable(y[tr.to_numpy()], 1) or te.sum() == 0:
            continue
        med = d.loc[tr, VARIABLES].median()
        m = _modelos(seed)[nombre]
        m.fit(_imputar(d.loc[tr, VARIABLES], med), y[tr.to_numpy()])
        p = m.predict_proba(_imputar(d.loc[te, VARIABLES], med))[:, 1]
        resultados.append({"modelo": nombre, "validacion": "Temporal (últimos 4 meses)",
                           **_metricas(y[te.to_numpy()], p)})

    base = float(y.mean())
    resultados.append({"modelo": "referencia (tasa base)", "validacion": "-",
                       "roc_auc": 0.5, "pr_auc": base,
                       "brier": brier_score_loss(y, np.full_like(y, base, dtype=float))})
    return pd.DataFrame(resultados).round(3)


def entrenar_y_puntuar(panel: pd.DataFrame, seed: int = config.SEED
                       ) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Entrena la logística (interpretable) con todo el histórico y puntúa
    la factura más reciente de cada hogar. Devuelve (scores, coeficientes)."""
    d = panel[panel["etiqueta_conocida"]]
    med = d[VARIABLES].median()
    ultima = panel.sort_values("date").groupby("id_service").tail(1).set_index("id_service")
    modelo = None
    if _entrenable(d["mora"].to_numpy()):
        modelo = _modelos(seed)["logistica"]
        modelo.fit(_imputar(d[VARIABLES], med), d["mora"])
        p = modelo.predict_proba(_imputar(ultima[VARIABLES], med))[:, 1]
    else:
        # Sin ejemplos de ambas clases: tasa histórica suavizada de cada hogar (Laplace)
        hist = d.groupby("id_service")["mora"].agg(["sum", "count"])
        p = ((hist["sum"] + 1) / (hist["count"] + 2)).reindex(ultima.index).fillna(0.5).to_numpy()

    historial = panel.groupby("id_service").agg(
        facturas_en_mora_hist=("mora", "sum"),
        tasa_mora_hist=("mora", "mean"),
        dias_mora_abierta_max=("dias_mora_abierta", "max"),
        facturas_abiertas=("dias_mora_abierta", "count"),
        intereses_mora_mes_cop=("cop_intereses_mora", "mean"),
        reactiva_mes_cop=("cop_reactiva", "mean"),
        factura_media_cop=("payment_value", "mean"),
        tarifa_kwh=("tarifa_kwh", "last"),
        kwh_facturado_mes=("kwh_facturado", "median"),
        pse_pct=("pago_digital", "mean"),
        kwh_exc2_mes=("kwh_exc2", "mean"),
        precio_exc2=("precio_exc2", "mean"),
    )
    scores = historial.assign(p_mora=pd.Series(p, index=ultima.index))
    scores["dias_mora_abierta_max"] = scores["dias_mora_abierta_max"].fillna(0)

    if modelo is None:
        scores["motivo_principal_mora"] = ""
        return scores, pd.DataFrame({"variable": VARIABLES, "coef_estandarizado": np.nan,
                                     "odds_ratio_por_1_desv": np.nan})
    lr = modelo.named_steps["logisticregression"]
    coef = pd.DataFrame({"variable": VARIABLES, "coef_estandarizado": lr.coef_[0]})
    coef["odds_ratio_por_1_desv"] = np.exp(coef["coef_estandarizado"])
    coef = coef.sort_values("coef_estandarizado", key=np.abs, ascending=False).reset_index(drop=True)

    # Contribución de cada variable al score de cada hogar (explicación local)
    Xs = modelo.named_steps["standardscaler"].transform(_imputar(ultima[VARIABLES], med))
    contrib = pd.DataFrame(Xs * lr.coef_[0], index=ultima.index, columns=VARIABLES)
    scores["motivo_principal_mora"] = contrib.idxmax(axis=1).where(scores["p_mora"] >= 0.3, "")
    return scores, coef.round(3)
