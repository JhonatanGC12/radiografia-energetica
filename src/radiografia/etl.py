"""ETL y auditoría de los 5 archivos del reto.

Hallazgos que este módulo corrige (ver docs/auditoria_datos.md):
  1. Cada lista `concepts` de facturas.csv trae sus conceptos repetidos 3 veces.
     Sin deduplicar, kWh y pesos salen triplicados. Tras deduplicar, la suma
     de conceptos cuadra con `payment_value`.
  2. `fecha_pago.csv` no tiene fechas: es el puente id_bill -> hogar.
     `dias_mora.csv` se une a facturas por (hogar, fecha de vencimiento).
  3. La fase C (ic, vc) siempre es 0: no hay hogares trifásicos.
"""

from __future__ import annotations

import ast
from pathlib import Path

import numpy as np
import pandas as pd

from . import config

ARCHIVOS = ("consumos.csv", "facturas.csv", "dias_mora.csv", "fecha_pago.csv", "cuentas.csv")

COLS_CONSUMOS = [
    "id_service", "date", "cons", "injec", "reactive_in", "reactive_in_ex",
    "reactive_cap", "reactive_ex", "ia", "ib", "ic", "va", "vb", "vc",
]
COLS_FACTURAS = [
    "id_service", "id_account", "date", "date_expiration", "date_payment",
    "state", "payment_value", "concepts", "platform_payments",
]
CLAVES_CONCEPTO = {"concept", "quantity", "unit_value", "total"}
MAX_LEN_LISTA = 20_000  # caracteres; defensa ante entradas anómalas
ESTADOS_VALIDOS = {"Pagada", "Pendiente", "Cancelada"}


class DatosInvalidos(ValueError):
    """Los archivos no cumplen el esquema esperado del diccionario de datos."""


def _exigir_columnas(df: pd.DataFrame, columnas: list[str], nombre: str) -> None:
    faltan = [c for c in columnas if c not in df.columns]
    if faltan:
        raise DatosInvalidos(f"{nombre}: faltan columnas {faltan}")


def verificar_directorio(data_dir: Path) -> Path:
    data_dir = Path(data_dir).resolve()
    if not data_dir.is_dir():
        raise FileNotFoundError(f"No existe el directorio de datos: {data_dir}")
    faltan = [a for a in ARCHIVOS if not (data_dir / a).is_file()]
    if faltan:
        raise FileNotFoundError(f"Faltan archivos en {data_dir}: {faltan}")
    return data_dir


# --------------------------------------------------------------------------- AMI
def cargar_consumos(ruta: Path) -> pd.DataFrame:
    df = pd.read_csv(ruta)
    _exigir_columnas(df, COLS_CONSUMOS, "consumos.csv")
    df = df[COLS_CONSUMOS].copy()
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    num = [c for c in COLS_CONSUMOS if c not in ("id_service", "date")]
    df[num] = df[num].apply(pd.to_numeric, errors="coerce")
    df = df.dropna(subset=["id_service", "date", "cons"])
    # Lecturas negativas no tienen sentido físico en energía activa/corriente.
    for c in ("cons", "injec", "ia", "ib", "ic"):
        df[c] = df[c].clip(lower=0)
    df = (
        df.sort_values(["id_service", "date"])
        .drop_duplicates(["id_service", "date"], keep="last")
        .reset_index(drop=True)
    )
    df["hora"] = df["date"].dt.hour.astype("int8")
    df["dia"] = df["date"].dt.normalize()
    df["finde"] = df["date"].dt.dayofweek >= 5
    df["mes"] = df["date"].dt.to_period("M")
    return df


# ---------------------------------------------------------------------- Facturas
def _parsear_lista(texto: object) -> list[dict]:
    """Convierte el texto tipo lista de Python en objetos, de forma segura.

    `ast.literal_eval` solo acepta literales (nunca ejecuta código) y además
    se limita el tamaño y se valida la estructura.
    """
    if not isinstance(texto, str) or not texto.strip():
        return []
    if len(texto) > MAX_LEN_LISTA:
        raise DatosInvalidos("Lista de conceptos excede el tamaño permitido")
    valor = ast.literal_eval(texto)
    if not isinstance(valor, list) or not all(isinstance(x, dict) for x in valor):
        raise DatosInvalidos("El campo no es una lista de diccionarios")
    return valor


def deduplicar_conceptos(conceptos: list[dict]) -> list[dict]:
    """Quita repeticiones exactas preservando el orden."""
    vistos: list[dict] = []
    for c in conceptos:
        if c not in vistos:
            vistos.append(c)
    return vistos


def _suma(conceptos: list[dict], prefijos: tuple[str, ...], campo: str = "total") -> float:
    return float(sum(
        float(c.get(campo) or 0) for c in conceptos
        if str(c.get("concept", "")).startswith(prefijos)
    ))


def _suma_contiene(conceptos: list[dict], texto: str, campo: str = "total") -> float:
    return float(sum(
        float(c.get(campo) or 0) for c in conceptos
        if texto.casefold() in str(c.get("concept", "")).casefold()
    ))


def _primer_valor(conceptos: list[dict], nombre: str, campo: str) -> float:
    for c in conceptos:
        if c.get("concept") == nombre and c.get(campo):
            return float(c[campo])
    return np.nan


def cargar_facturas(ruta: Path) -> pd.DataFrame:
    df = pd.read_csv(ruta)
    _exigir_columnas(df, COLS_FACTURAS, "facturas.csv")
    df = df[COLS_FACTURAS].copy()
    estados = set(df["state"].dropna().unique())
    if not estados <= ESTADOS_VALIDOS:
        raise DatosInvalidos(f"Estados de factura inesperados: {estados - ESTADOS_VALIDOS}")
    for c in ("date", "date_expiration", "date_payment"):
        df[c] = pd.to_datetime(df[c], errors="coerce")
    df["payment_value"] = pd.to_numeric(df["payment_value"], errors="coerce")

    crudos = df["concepts"].map(_parsear_lista)
    for lista in crudos:
        for c in lista:
            if not CLAVES_CONCEPTO <= set(c):
                raise DatosInvalidos(f"Concepto sin claves obligatorias: {c}")
    conceptos = crudos.map(deduplicar_conceptos)
    df["factor_duplicacion"] = [
        len(a) / max(1, len(b)) for a, b in zip(crudos, conceptos, strict=True)
    ]
    df["conceptos"] = conceptos

    df["kwh_facturado"] = conceptos.map(lambda L: _suma(L, ("Energía activa",), "quantity"))
    df["tarifa_kwh"] = conceptos.map(lambda L: _primer_valor(L, "Energía activa", "unit_value"))
    df["cop_energia"] = conceptos.map(lambda L: _suma(L, ("Energía activa",)))
    df["cop_subsidio"] = conceptos.map(lambda L: _suma(L, ("Subsidios",)))
    df["cop_contribucion"] = conceptos.map(lambda L: _suma(L, ("Contribución",)))
    df["cop_reactiva"] = conceptos.map(lambda L: _suma(L, ("Energía reactiva",)))
    df["cop_reactiva_exceso"] = conceptos.map(
        lambda L: _suma_contiene(L, "Energía reactiva en exceso"))
    df["kvarh_reactiva_cobrada"] = conceptos.map(
        lambda L: _suma(L, ("Energía reactiva",), "quantity"))
    df["cop_intereses_mora"] = conceptos.map(lambda L: _suma(L, ("Intereses mora",)))
    df["cop_ajustes"] = conceptos.map(lambda L: _suma(L, ("Ajuste",)))
    df["kwh_exc1"] = conceptos.map(lambda L: _suma(L, ("Excedentes autogeneración Exc1",), "quantity"))
    df["kwh_exc2"] = conceptos.map(lambda L: _suma(L, ("Excedentes autogeneración Exc2",), "quantity"))
    df["tarifa_unitaria_exc1"] = conceptos.map(
        lambda L: _primer_valor(L, "Excedentes autogeneración Exc1", "unit_value"))
    df["tarifa_unitaria_exc2"] = conceptos.map(
        lambda L: _primer_valor(L, "Excedentes autogeneración Exc2", "unit_value"))
    df["precio_exc2"] = conceptos.map(
        lambda L: -_primer_valor(L, "Excedentes autogeneración Exc2", "unit_value"))
    df["cop_comercializacion_excedentes"] = conceptos.map(
        lambda L: _suma(L, ("Comercialización excedentes autogeneración",)))
    df["cantidad_comercializacion_excedentes"] = conceptos.map(
        lambda L: _suma(L, ("Comercialización excedentes autogeneración",), "quantity"))
    df["tarifa_comercializacion_excedentes"] = conceptos.map(
        lambda L: _primer_valor(L, "Comercialización excedentes autogeneración", "unit_value"))
    df["total_conceptos"] = conceptos.map(lambda L: float(sum(float(c["total"] or 0) for c in L)))
    df["descuadre"] = df["payment_value"] - df["total_conceptos"]

    pagos = df["platform_payments"].map(_parsear_lista)
    df["pago_digital"] = pagos.map(lambda L: any(p.get("method") == "pse" for p in L))

    df["dias_atraso"] = (df["date_payment"] - df["date_expiration"]).dt.days
    df = df.drop(columns=["concepts", "platform_payments"])
    return df.sort_values(["id_service", "date"]).reset_index(drop=True)


def unir_mora(facturas: pd.DataFrame, dias_mora: Path, fecha_pago: Path) -> pd.DataFrame:
    """Agrega días de mora abierta a cada factura (hogar + fecha de vencimiento)."""
    dm = pd.read_csv(dias_mora)
    fp = pd.read_csv(fecha_pago)
    _exigir_columnas(dm, ["id_bill", "due_date", "days"], "dias_mora.csv")
    _exigir_columnas(fp, ["id_bill", "id_service"], "fecha_pago.csv")
    dm["due_date"] = pd.to_datetime(dm["due_date"], errors="coerce")
    abierta = dm.merge(fp, on="id_bill", how="left", validate="one_to_one")
    if abierta["id_service"].isna().any():
        raise DatosInvalidos("Hay facturas en mora sin hogar en fecha_pago.csv")
    abierta = abierta.rename(columns={"due_date": "date_expiration", "days": "dias_mora_abierta"})
    out = facturas.merge(
        abierta[["id_service", "date_expiration", "id_bill", "dias_mora_abierta"]],
        on=["id_service", "date_expiration"], how="left", validate="many_to_one",
    )
    return out


def inferir_fecha_corte(dias_mora: Path, facturas: pd.DataFrame) -> pd.Timestamp:
    """Fecha de extracción de cartera: vencimiento + días de mora (es la misma en todas
    las filas). Si no hay mora abierta, se usa la última emisión de factura."""
    dm = pd.read_csv(dias_mora)
    if len(dm):
        fechas = pd.to_datetime(dm["due_date"], errors="coerce") + pd.to_timedelta(dm["days"], unit="D")
        if fechas.notna().any():
            return pd.Timestamp(fechas.mode().iloc[0])
    ultima = facturas["date"].max()
    return pd.Timestamp(ultima) if pd.notna(ultima) else pd.Timestamp(config.FECHA_CORTE)


def cargar_cuentas(ruta: Path) -> pd.DataFrame:
    df = pd.read_csv(ruta)
    _exigir_columnas(df, ["id_account", "account_category", "id_service"], "cuentas.csv")
    return df


# --------------------------------------------------------------- Conciliación
REZAGO_LECTURA_DIAS = 8   # calibrado: maximiza la concordancia AMI vs. factura en los datos del reto


def conciliar_ami_factura(consumos: pd.DataFrame, facturas: pd.DataFrame,
                          rezago: int = REZAGO_LECTURA_DIAS) -> pd.DataFrame:
    """Compara la energía medida por el AMI en cada ciclo con la facturada.

    Ciclo = (emisión anterior - rezago, emisión actual - rezago]. Solo se usan
    ciclos con >= 95 % de días medidos. Una relación lejos de 1 sugiere
    consumo estimado, falla de medida o posible pérdida no técnica.
    """
    f = facturas[facturas["state"] != "Cancelada"].sort_values(["id_service", "date"])
    diario = consumos.groupby(["id_service", "dia"])["cons"].sum().reset_index()
    filas = []
    for h, g in f.groupby("id_service"):
        d = diario[diario["id_service"] == h]
        if d.empty or len(g) < 2:
            continue
        dias = d["dia"].to_numpy()
        acum = np.concatenate([[0.0], d["cons"].cumsum().to_numpy()])
        ini = (g["date"].shift(1) - pd.Timedelta(days=rezago)).to_numpy()[1:]
        fin = (g["date"] - pd.Timedelta(days=rezago)).to_numpy()[1:]
        i0 = np.searchsorted(dias, ini, side="right")
        i1 = np.searchsorted(dias, fin, side="right")
        largo = (fin - ini) / np.timedelta64(1, "D")
        ok = (i1 - i0) >= 0.95 * largo
        ami = acum[i1] - acum[i0]
        fact = g["kwh_facturado"].to_numpy()[1:]
        valido = ok & (fact > 0)
        if valido.any():
            r = ami[valido] / fact[valido]
            filas.append({"id_service": h, "ciclos_conciliados": int(valido.sum()),
                          "ratio_ami_factura": float(np.median(r)),
                          "ciclos_desviados_pct": float(np.mean(np.abs(r - 1) > 0.20))})
    return pd.DataFrame(filas).set_index("id_service") if filas else pd.DataFrame(
        columns=["ciclos_conciliados", "ratio_ami_factura", "ciclos_desviados_pct"])


# --------------------------------------------------------------------- Auditoría
def auditar(consumos: pd.DataFrame, facturas: pd.DataFrame) -> pd.DataFrame:
    """Una fila por hogar con la calidad de sus datos."""
    g = consumos.groupby("id_service")
    inicio, fin = g["date"].min(), g["date"].max()
    horas_teoricas = ((fin - inicio).dt.total_seconds() / 3600 + 1).round()
    aud = pd.DataFrame({
        "lecturas": g.size(),
        "inicio_ami": inicio.dt.date,
        "fin_ami": fin.dt.date,
        "cobertura_pct": (100 * g.size() / horas_teoricas).round(1),
        "fases_activas": g.apply(
            lambda x: int((x["ia"] > 0).mean() > 0.05) + int((x["ib"] > 0).mean() > 0.05)
            + int((x["ic"] > 0).mean() > 0.05), include_groups=False),
        "v_media_fase_a": g["va"].mean().round(1),
        "kwh_inyectados": g["injec"].sum().round(1),
    })
    fg = facturas.groupby("id_service")
    aud["facturas"] = fg.size()
    aud["facturas_canceladas"] = fg["state"].apply(lambda s: int((s == "Cancelada").sum()))
    aud["factor_duplicacion_conceptos"] = fg["factor_duplicacion"].mean().round(2)
    aud["descuadre_max_cop"] = fg["descuadre"].apply(lambda s: float(s.abs().max())).round(0)
    aud = aud.join(conciliar_ami_factura(consumos, facturas))
    aud["acometida"] = np.select(
        [aud["v_media_fase_a"] > 180, aud["fases_activas"] >= 2],
        ["Monofásica 240 V", "Bifásica 120/240 V"],
        default="Monofásica 120 V",
    )
    return aud


def cargar_todo(data_dir: Path) -> dict[str, pd.DataFrame]:
    data_dir = verificar_directorio(data_dir)
    consumos = cargar_consumos(data_dir / "consumos.csv")
    facturas = cargar_facturas(data_dir / "facturas.csv")
    facturas = unir_mora(facturas, data_dir / "dias_mora.csv", data_dir / "fecha_pago.csv")
    cuentas = cargar_cuentas(data_dir / "cuentas.csv")
    corte = inferir_fecha_corte(data_dir / "dias_mora.csv", facturas)
    limite_exclusivo = pd.Timestamp(corte).normalize() + pd.Timedelta(days=1)
    consumos = consumos[consumos["date"] < limite_exclusivo].copy()
    facturas = facturas[facturas["date"] < limite_exclusivo].copy()
    if consumos.empty or facturas.empty:
        raise DatosInvalidos(f"No hay lecturas AMI y facturas válidas hasta la fecha de corte {corte.date()}")
    hogares = sorted(set(consumos["id_service"]) & set(facturas["id_service"]))
    if not hogares:
        raise DatosInvalidos("No hay hogares comunes entre consumos y facturas")
    consumos = consumos[consumos["id_service"].isin(hogares)].copy()
    facturas = facturas[facturas["id_service"].isin(hogares)].copy()
    return {
        "consumos": consumos,
        "facturas": facturas,
        "cuentas": cuentas,
        "auditoria": auditar(consumos, facturas),
        "fecha_corte": corte,
    }
