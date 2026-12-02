"""Perfiles de consumo y segmentación no supervisada (pilar 1)."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler

from . import config


def carga_base_horaria(consumos: pd.DataFrame) -> pd.Series:
    """kWh/h permanentes por hogar: mediana mensual del P10 de la madrugada.

    El P10 evita noches atípicas; la mediana entre meses evita que un mes
    raro (viaje, corte) defina la carga base.
    """
    mad = consumos[consumos["hora"].isin(config.HORAS_MADRUGADA)]
    p10 = mad.groupby(["id_service", "mes"])["cons"].quantile(0.10)
    return p10.groupby("id_service").median().rename("base_kwh_h")


def curva_24h(consumos: pd.DataFrame) -> pd.DataFrame:
    """Curva horaria promedio (kWh/h) por hogar, 24 columnas."""
    return consumos.pivot_table(index="id_service", columns="hora", values="cons", aggfunc="mean")


def indicadores(consumos: pd.DataFrame) -> pd.DataFrame:
    g = consumos.groupby("id_service")
    diario = consumos.groupby(["id_service", "dia"])["cons"].sum()
    kwh_dia = diario.groupby("id_service").mean()
    base = carga_base_horaria(consumos)
    total = g["cons"].sum()

    def participacion(horas: tuple[int, ...]) -> pd.Series:
        return consumos[consumos["hora"].isin(horas)].groupby("id_service")["cons"].sum() / total

    curva = curva_24h(consumos)
    ultimo = consumos["date"].max()
    reciente = consumos[consumos["date"] > ultimo - pd.Timedelta(days=90)]
    previo = consumos[
        (consumos["date"] <= ultimo - pd.Timedelta(days=90))
        & (consumos["date"] > ultimo - pd.Timedelta(days=365))
    ]
    kwh_rec = reciente.groupby("id_service")["cons"].mean() * 24
    kwh_prev = previo.groupby("id_service")["cons"].mean() * 24

    df = pd.DataFrame({
        "kwh_dia": kwh_dia,
        "kwh_mes": kwh_dia * 30,
        "base_kwh_h": base,
        "base_kwh_mes": base * 24 * 30,
        "base_pct": (base * 24 / kwh_dia).clip(upper=1),
        "punta_pct": participacion(config.HORAS_PUNTA),
        "solar_pct": participacion(config.HORAS_SOLARES),
        "factor_carga": curva.mean(axis=1) / curva.max(axis=1),
        "hora_pico": curva.idxmax(axis=1),
        "kw_punta": curva[list(config.HORAS_PUNTA)].mean(axis=1),
        "tendencia_pct": (kwh_rec / kwh_prev - 1).fillna(0),
        "finde_vs_semana": (
            consumos[consumos["finde"]].groupby("id_service")["cons"].mean()
            / consumos[~consumos["finde"]].groupby("id_service")["cons"].mean()
        ),
        "kwh_inyectado_mes": g["injec"].sum() / (g["dia"].nunique() / 30),
    })
    return df


def segmentar(consumos: pd.DataFrame, ind: pd.DataFrame, seed: int = config.SEED,
              k_rango: tuple[int, int] = (3, 5)) -> tuple[pd.Series, pd.DataFrame]:
    """K-Means sobre la forma de la curva (normalizada) + rasgos de hábito.

    Se elige k por silueta dentro de un rango corto (N = 22 hogares no admite
    más arquetipos sin fragmentar). Devuelve etiqueta por hogar y la tabla de
    siluetas para reportar la elección.
    """
    curva = curva_24h(consumos)
    forma = curva.div(curva.sum(axis=1), axis=0)          # forma, no magnitud
    X = pd.concat([forma, ind[["base_pct", "punta_pct", "solar_pct", "factor_carga"]]], axis=1)
    Xs = StandardScaler().fit_transform(X.to_numpy())

    resultados = []
    n = len(X)
    if n < 4:   # muy pocos hogares para segmentar: un solo grupo, nombrado por su rasgo
        etiquetas = pd.Series(0, index=X.index, name="cluster")
        return _nombrar(etiquetas, ind), pd.DataFrame([{"k": 1, "silueta": np.nan}])
    mejor: tuple[float, int, np.ndarray] | None = None
    for k in range(k_rango[0], min(k_rango[1], n - 1) + 1):
        km = KMeans(n_clusters=k, n_init=50, random_state=seed).fit(Xs)
        s = silhouette_score(Xs, km.labels_)
        resultados.append({"k": k, "silueta": round(float(s), 3)})
        if mejor is None or s > mejor[0]:
            mejor = (s, k, km.labels_)
    assert mejor is not None
    etiquetas = pd.Series(mejor[2], index=X.index, name="cluster")
    return _nombrar(etiquetas, ind), pd.DataFrame(resultados)


def _nombrar(etiquetas: pd.Series, ind: pd.DataFrame) -> pd.Series:
    """Asigna un nombre legible a cada clúster según su rasgo dominante."""
    perfil = ind.groupby(etiquetas).mean(numeric_only=True)
    z = ((perfil - ind.mean(numeric_only=True)) / ind.std(numeric_only=True).replace(0, np.nan)).fillna(0)
    nombres: dict[int, str] = {}
    usados: set[str] = set()
    reglas = [
        ("kwh_inyectado_mes", "Prosumidor solar"),
        ("base_pct", "Consumo permanente alto"),
        ("punta_pct", "Nocturno de punta"),
        ("solar_pct", "Diurno (en casa de día)"),
        ("kwh_dia", "Alto consumo"),
    ]
    for c in z.sort_values("kwh_dia").index:
        candidatos = sorted(
            ((z.loc[c, col], nombre) for col, nombre in reglas if nombre not in usados),
            reverse=True,
        )
        nombre = candidatos[0][1] if candidatos and candidatos[0][0] > 0.3 else "Equilibrado"
        if nombre in usados:
            nombre = "Moderado" if "Moderado" not in usados else f"Moderado {len(usados)}"
        usados.add(nombre)
        nombres[int(c)] = nombre
    return etiquetas.map(nombres).rename("segmento_energetico")
