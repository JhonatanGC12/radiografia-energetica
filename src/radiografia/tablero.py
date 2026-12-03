"""Lógica del dashboard, separada de Streamlit para poder probarla.

El tablero solo lee las SALIDAS agregadas del pipeline (outputs/), nunca los
datos crudos de EPM.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from . import config, nilm

TABLAS = {
    "tabla_ice": True, "maestra": True, "portafolio": False, "plan_nino": True,
    "aporte_muestra": False, "aporte_escalado": False, "validacion_mora": False,
    "coeficientes_mora": False, "validacion_pesos_ice": False, "siluetas_clustering": False,
    "curvas_24h": True, "auditoria": True, "diagnostico_electrico": True,
    "perfil_autogeneracion": True,
}
VERSION_ESQUEMA_SALIDAS = config.VERSION_ESQUEMA_SALIDAS
COLUMNAS_REQUERIDAS = {
    "maestra": {
        "fases_activas", "tipo_acometida", "factor_potencia_total", "factor_potencia_motores",
        "horas_motor", "diagnostico_calidad_electrica", "alerta_tecnica_preventiva",
        "perfil_autogeneracion", "consumo_diurno_kwh_mes", "consumo_punta_nocturna_kwh_mes",
        "inyeccion_solar_kwh_mes", "cantidad_comercializacion_excedentes",
        "tarifa_comercializacion_excedentes", "paquete_recomendado_sin_redundancia",
        "senal_1", "senal_2", "senal_3", "cop_valor_epm_mes",
    },
    "tabla_ice": {
        "diagnostico_calidad_electrica", "fases_activas", "tipo_acometida",
        "perfil_autogeneracion", "paquete_recomendado_sin_redundancia",
        "senal_1", "senal_2", "senal_3", "cop_valor_epm_mes",
    },
}


def _salidas_actuales(out_dir: Path) -> bool:
    out_dir = Path(out_dir)
    if not all((out_dir / f"{n}.csv").is_file() for n in TABLAS):
        return False
    ruta_meta = out_dir / "metadatos.json"
    if not ruta_meta.is_file():
        return False
    try:
        meta = json.loads(ruta_meta.read_text(encoding="utf-8"))
        if meta.get("version_esquema_salidas") != VERSION_ESQUEMA_SALIDAS:
            return False
        columnas_por_tabla = {
            nombre: set(pd.read_csv(out_dir / f"{nombre}.csv", nrows=0).columns)
            for nombre in ("maestra", "tabla_ice", "diagnostico_electrico", "perfil_autogeneracion")
        }
        for nombre, esperadas in COLUMNAS_REQUERIDAS.items():
            columnas = set().union(*columnas_por_tabla.values())
            if not esperadas <= columnas:
                return False
    except (OSError, ValueError, json.JSONDecodeError, pd.errors.ParserError):
        return False
    return True


def cargar_salidas(out_dir: Path) -> dict:
    out_dir = Path(out_dir).resolve()
    faltan = [n for n in TABLAS if not (out_dir / f"{n}.csv").is_file()]
    if faltan:
        raise FileNotFoundError(
            f"Faltan salidas en {out_dir}: {faltan}. Ejecute primero: "
            "python -m radiografia.pipeline --data-dir data/raw --out outputs")
    if not _salidas_actuales(out_dir):
        raise ValueError(
            "Las salidas existentes están desactualizadas o incompletas. "
            "Pulse «Ejecutar análisis» para regenerarlas con la versión actual.")
    r: dict = {}
    for nombre, con_indice in TABLAS.items():
        r[nombre] = pd.read_csv(out_dir / f"{nombre}.csv", index_col=0 if con_indice else None)
    fuentes_comunes = (
        r["diagnostico_electrico"], r["perfil_autogeneracion"], r["tabla_ice"], r["maestra"],
    )
    for destino_nombre in ("maestra", "tabla_ice"):
        destino = r[destino_nombre]
        columnas_nuevas: dict[str, pd.Series] = {}
        for fuente in fuentes_comunes:
            for columna in fuente.columns:
                if columna not in destino.columns and columna not in columnas_nuevas:
                    columnas_nuevas[columna] = fuente[columna].reindex(destino.index)
        if columnas_nuevas:
            destino = pd.concat([destino, pd.DataFrame(columnas_nuevas, index=destino.index)], axis=1)
        r[destino_nombre] = destino
    r["curvas_24h"].columns = r["curvas_24h"].columns.astype(int)
    r["metadatos"] = json.loads((out_dir / "metadatos.json").read_text(encoding="utf-8"))
    return r


def fila_hogar(r: dict, hogar: str) -> pd.Series:
    """Combina los campos por hogar aunque maestra.csv provenga de una salida parcial antigua."""
    fuentes = ("maestra", "tabla_ice", "diagnostico_electrico", "perfil_autogeneracion")
    disponible = [r[nombre].loc[hogar] for nombre in fuentes if nombre in r and hogar in r[nombre].index]
    if not disponible:
        raise KeyError(f"No hay resultados para el hogar {hogar!r}")
    fila = disponible[0]
    for adicional in disponible[1:]:
        fila = fila.combine_first(adicional)
    return fila


def curva_larga(r: dict, hogar: str) -> pd.DataFrame:
    c = r["curvas_24h"].loc[hogar]
    base = float(r["maestra"].loc[hogar, "base_kwh_h"])
    return pd.DataFrame({"hora": c.index.astype(int), "kWh por hora": c.values, "carga_permanente": base,
                         "franja": ["Punta" if h in config.HORAS_PUNTA else "Fuera de punta" for h in c.index]})


USOS_CORTOS = {
    "uso_permanente_kwh_mes": "Permanente (nevera, espera)",
    "uso_resistivo_kwh_mes": "Ducha, plancha, estufa",
    "uso_motores_kwh_mes": "Motores (lavadora, bomba)",
    "uso_iluminacion_tv_kwh_mes": "Iluminación y TV",
    "uso_otros_kwh_mes": "Otros",
}


def ficha_html(out_dir: Path, hogar: str) -> str | None:
    """HTML de la ficha de un hogar para verla dentro de la app (iframe aislado)."""
    if not str(hogar).replace("_", "").replace("-", "").isalnum():
        return None
    ruta = Path(out_dir) / "fichas" / f"ficha_{hogar}.html"
    if not ruta.is_file():
        return None
    # Dentro de la app no hay índice al que volver: se quita ese enlace
    return ruta.read_text(encoding="utf-8").replace(
        '<p class="nota"><a href="index.html">← Volver al resumen</a></p>', "")


def usos_hogar(r: dict, hogar: str) -> pd.DataFrame:
    fila = r["maestra"].loc[hogar]
    return pd.DataFrame({"uso": list(USOS_CORTOS.values()),
                         "kWh/mes": [float(fila[c]) for c in nilm.NOMBRES_USOS]}).sort_values(
        "kWh/mes", ascending=False)


def simular_nino(plan: pd.DataFrame, hogares: int, adopcion: float, factor_efectividad: float = 1.0
                 ) -> dict[str, float]:
    """Simulador en vivo: escala el promedio por hogar de la muestra."""
    if not 0 <= adopcion <= 1:
        raise ValueError("adopcion debe estar entre 0 y 1")
    if hogares < 0:
        raise ValueError("hogares debe ser >= 0")
    n = hogares * adopcion
    kw = plan["kw_evitados_punta"].mean() * factor_efectividad
    kwh = plan["kwh_ahorro_mes"].mean() * factor_efectividad
    alto = (plan["riesgo_alza_tarifaria"] == "Alto").mean()
    medio = (plan["riesgo_alza_tarifaria"] == "Medio").mean()
    return {
        "hogares_adoptantes": n,
        "MW_evitados_punta": n * kw / 1000,
        "GWh_ahorrados_6m": n * kwh * config.MESES_NINO / 1e6,
        "clientes_riesgo_alto": hogares * alto,
        "clientes_en_vigilancia": hogares * medio,
    }


# ------------------------------------------------- Modo aplicación (sin comandos)
TAMANO_MAX_MB = 50
COLUMNAS_CLAVE = {
    "consumos.csv": {"id_service", "date", "cons"},
    "facturas.csv": {"id_service", "date", "concepts", "payment_value"},
    "dias_mora.csv": {"id_bill", "due_date", "days"},
    "fecha_pago.csv": {"id_bill", "id_service"},
    "cuentas.csv": {"id_account", "id_service"},
}


def estado_datos(data_dir: Path) -> dict[str, bool]:
    """Qué archivos del reto ya están en la carpeta de datos."""
    data_dir = Path(data_dir)
    return {nombre: (data_dir / nombre).is_file() for nombre in COLUMNAS_CLAVE}


def guardar_archivos(archivos: list[tuple[str, bytes]], data_dir: Path) -> list[str]:
    """Guarda los CSV subidos desde la app, validando nombre, tamaño y encabezado.

    El nombre del archivo en disco siempre sale de la lista blanca (nunca del
    nombre que envía el navegador), así que no hay rutas maliciosas posibles.
    """
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    guardados = []
    for nombre_original, contenido in archivos:
        nombre = Path(str(nombre_original)).name.lower()
        if nombre not in COLUMNAS_CLAVE:
            raise ValueError(f"Archivo no esperado: {nombre_original!r}. "
                             f"Se esperan: {', '.join(COLUMNAS_CLAVE)}")
        if len(contenido) > TAMANO_MAX_MB * 1024 * 1024:
            raise ValueError(f"{nombre} supera {TAMANO_MAX_MB} MB")
        primera = contenido.split(b"\n", 1)[0].decode("utf-8-sig", errors="replace")
        columnas = {c.strip().strip('"') for c in primera.split(",")}
        faltan = COLUMNAS_CLAVE[nombre] - columnas
        if faltan:
            raise ValueError(f"{nombre}: el encabezado no tiene las columnas {sorted(faltan)}")
        (data_dir / nombre).write_bytes(contenido)
        guardados.append(nombre)
    return guardados


def ejecutar_analisis(data_dir: Path, out_dir: Path) -> dict:
    """Corre el pipeline completo y devuelve los metadatos de la corrida."""
    from . import pipeline

    pipeline.ejecutar(Path(data_dir), Path(out_dir))
    return json.loads((Path(out_dir) / "metadatos.json").read_text(encoding="utf-8"))


def salidas_listas(out_dir: Path) -> bool:
    out_dir = Path(out_dir)
    return _salidas_actuales(out_dir)


def zip_fichas(out_dir: Path) -> bytes:
    """Empaqueta solo las fichas vigentes para los hogares de la tabla ICE."""
    import io
    import zipfile

    out_dir = Path(out_dir)
    carpeta = out_dir / "fichas"
    tabla = pd.read_csv(out_dir / "tabla_ice.csv", index_col=0)
    ids = {str(h) for h in tabla.index}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        nombres = {f"ficha_{hogar}.html" for hogar in ids}
        for f in sorted(carpeta.glob("*.html")):
            if f.name != "index.html" and f.name not in nombres:
                continue
            z.write(f, arcname=f"fichas/{f.name}")
    return buf.getvalue()
