"""Lee marca.toml (colores, nombre y logo) con valores por defecto seguros."""

from __future__ import annotations

import base64
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


@dataclass(frozen=True)
class Marca:
    nombre: str = "CHEC · Grupo EPM"
    producto: str = "Radiografía Energética del Hogar"
    eslogan: str = "Del medidor a la acción ante El Niño"
    primario: str = "#80A022"
    secundario: str = "#007934"
    oscuro: str = "#007934"
    acento: str = "#BC5900"
    texto: str = "#191919"
    fondo: str = "#FAFAFA"
    logo: Path | None = None

    def logo_data_uri(self) -> str | None:
        """Logo como data URI (para HTML sin recursos externos)."""
        if not self.logo or not self.logo.is_file():
            return None
        tipo = {".png": "image/png", ".svg": "image/svg+xml", ".jpg": "image/jpeg",
                ".jpeg": "image/jpeg"}.get(self.logo.suffix.lower())
        if tipo is None or self.logo.stat().st_size > 2_000_000:
            return None
        return f"data:{tipo};base64," + base64.b64encode(self.logo.read_bytes()).decode("ascii")


def cargar(ruta: Path | None = None) -> Marca:
    ruta = Path(ruta) if ruta else RAIZ / "marca.toml"
    if not ruta.is_file():
        return Marca()
    try:
        cfg = tomllib.loads(ruta.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, OSError):
        return Marca()
    emp, col, logo = cfg.get("empresa", {}), cfg.get("colores", {}), cfg.get("logo", {})

    def color(clave: str, defecto: str) -> str:
        v = str(col.get(clave, defecto))
        return v if HEX.match(v) else defecto          # evita inyectar CSS arbitrario

    base = Marca()
    archivo = logo.get("archivo")
    ruta_logo = (RAIZ / archivo).resolve() if archivo else None
    if ruta_logo is not None and RAIZ not in ruta_logo.parents:
        ruta_logo = None                                   # no se sale del proyecto
    return Marca(
        nombre=str(emp.get("nombre", base.nombre))[:80],
        producto=str(emp.get("producto", base.producto))[:80],
        eslogan=str(emp.get("eslogan", base.eslogan))[:120],
        primario=color("primario", base.primario),
        secundario=color("secundario", base.secundario),
        oscuro=color("oscuro", base.oscuro),
        acento=color("acento", base.acento),
        texto=color("texto", base.texto),
        fondo=color("fondo", base.fondo),
        logo=ruta_logo,
    )
