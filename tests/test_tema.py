from __future__ import annotations

import re

from radiografia import marca, tema


def test_nombre_de_marca_es_grupo_epm():
    assert marca.Marca().nombre == "Grupo EPM"
    assert marca.cargar().nombre == "Grupo EPM"


def test_hero_es_original_y_offline():
    h = tema.hero(marca.Marca(), "Título <b>", "Sub", "CTA")
    assert "<svg" in h and "aria-label" in h
    assert not re.search(r"(src|href)\s*=\s*\"https?://", h), "no debe cargar recursos externos"
    assert "&lt;b&gt;" in h, "el texto se escapa"
    assert "\n" not in h, "una sola línea: Markdown no lo convierte en bloque de código"


def test_respeta_reducir_movimiento():
    css = tema.css_animaciones(marca.Marca())
    assert "prefers-reduced-motion" in css and "@keyframes" in css


def test_colores_invalidos_no_se_inyectan(tmp_path):
    p = tmp_path / "marca.toml"
    p.write_text('[colores]\nprimario = "red;}body{display:none"\n', encoding="utf-8")
    m = marca.cargar(p)
    assert m.primario == marca.Marca().primario
