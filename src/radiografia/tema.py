"""Tema visual: barra superior, héroe animado (SVG original) y estilos de la app.

La ilustración es 100 % original (formas geométricas dibujadas en código): no
usa fotos, logos ni marcas de terceros. Los colores vienen de marca.toml.
Las animaciones se desactivan si el usuario pide "reducir movimiento".
"""

from __future__ import annotations

import html

from .marca import Marca


def _compacto(s: str) -> str:
    """Una sola línea sin sangrías: Streamlit/Markdown trataría la sangría como código."""
    return "".join(linea.strip() for linea in s.splitlines())


def css_animaciones(m: Marca) -> str:
    return _compacto(f"""
    .rx-top {{background:{m.primario};color:#fff;display:flex;align-items:center;justify-content:space-between;
      padding:10px 22px;border-radius:14px 14px 0 0;font-weight:700;gap:12px;flex-wrap:wrap}}
    .rx-top .rx-chips {{display:flex;gap:8px;flex-wrap:wrap}}
    .rx-top .rx-chip {{background:#fff;color:{m.oscuro};border-radius:999px;padding:4px 14px;font-size:.85rem}}
    .rx-top .rx-ico {{width:38px;height:38px;border-radius:50%;background:#fff;color:{m.primario};
      display:flex;align-items:center;justify-content:center;font-size:20px}}
    .rx-hero {{position:relative;overflow:hidden;border-radius:0 0 18px 18px;margin-bottom:18px;
      background:linear-gradient(120deg,{m.oscuro} 0%,{m.primario} 100%)}}
    .rx-hero svg {{display:block;width:100%;height:auto}}
    .rx-hero .rx-txt {{position:absolute;left:4%;top:14%;max-width:56%;color:#fff;
      animation:rx-sube 1s ease-out both}}
    .rx-hero h1 {{color:#fff !important;font-size:clamp(1.4rem,3.2vw,2.6rem);line-height:1.1;margin:0;
      text-shadow:0 2px 12px rgba(0,0,0,.25)}}
    .rx-hero p {{margin:.5rem 0 0;font-size:clamp(.85rem,1.4vw,1.1rem);opacity:.95}}
    .rx-hero .rx-cta {{display:inline-block;margin-top:.9rem;background:{m.acento};color:#fff;
      border-radius:999px;padding:.45rem 1.2rem;font-weight:700;font-size:.95rem;
      box-shadow:0 4px 14px rgba(0,0,0,.2);animation:rx-latido 2.6s ease-in-out infinite}}
    @keyframes rx-sube {{from{{opacity:0;transform:translateY(18px)}}to{{opacity:1;transform:none}}}}
    @keyframes rx-latido {{0%,100%{{transform:scale(1)}}50%{{transform:scale(1.04)}}}}
    @keyframes rx-gira {{to{{transform:rotate(360deg)}}}}
    @keyframes rx-flujo {{to{{stroke-dashoffset:-60}}}}
    @keyframes rx-brillo {{0%,100%{{opacity:.55}}50%{{opacity:1}}}}
    @keyframes rx-sol {{0%,100%{{transform:scale(1);opacity:.9}}50%{{transform:scale(1.08);opacity:1}}}}
    @keyframes rx-flota {{0%{{transform:translateY(0);opacity:0}}20%{{opacity:.8}}
      100%{{transform:translateY(-140px);opacity:0}}}}
    @keyframes rx-ola {{0%,100%{{transform:translateX(0)}}50%{{transform:translateX(-30px)}}}}
    .rx-aspa {{transform-box:fill-box;transform-origin:50% 50%;animation:rx-gira 6s linear infinite}}
    .rx-aspa.lenta {{animation-duration:9s}}
    .rx-cable {{stroke-dasharray:10 20;animation:rx-flujo 1.4s linear infinite}}
    .rx-panel {{animation:rx-brillo 3s ease-in-out infinite}}
    .rx-luz {{animation:rx-brillo 2.2s ease-in-out infinite}}
    .rx-solc {{transform-box:fill-box;transform-origin:50% 50%;animation:rx-sol 5s ease-in-out infinite}}
    .rx-part {{animation:rx-flota 7s linear infinite}}
    .rx-ola {{animation:rx-ola 9s ease-in-out infinite}}
    @media (prefers-reduced-motion: reduce) {{
      .rx-hero *, .rx-hero .rx-cta {{animation:none !important}}
    }}
    """)


def _torre(x: float, y: float, h: float, color: str) -> str:
    """Torre de transmisión estilizada (celosía)."""
    w = h * 0.28
    return (f'<g stroke="{color}" stroke-width="2" fill="none" opacity=".9">'
            f'<path d="M{x - w / 2},{y} L{x},{y - h} L{x + w / 2},{y} M{x - w / 3},{y - h * .35} '
            f'L{x + w / 3},{y - h * .35} M{x - w / 2.4},{y - h * .15} L{x + w / 4},{y - h * .55} '
            f'M{x + w / 2.4},{y - h * .15} L{x - w / 4},{y - h * .55}"/>'
            f'<path d="M{x - w * .9},{y - h * .78} L{x + w * .9},{y - h * .78} '
            f'M{x - w * .6},{y - h * .9} L{x + w * .6},{y - h * .9}"/></g>')


def _aerogenerador(x: float, y: float, h: float, lenta: bool = False) -> str:
    hub_y = y - h
    aspa = h * 0.42
    clase = "rx-aspa lenta" if lenta else "rx-aspa"
    aspas = "".join(
        f'<path d="M{x},{hub_y} L{x - 4},{hub_y - aspa * 0.2} L{x},{hub_y - aspa} L{x + 4},{hub_y - aspa * 0.2}Z" '
        f'transform="rotate({a} {x} {hub_y})"/>' for a in (0, 120, 240))
    return (f'<g><path d="M{x - 3},{y} L{x - 1.5},{hub_y} L{x + 1.5},{hub_y} L{x + 3},{y}Z" fill="#fff" opacity=".9"/>'
            f'<g class="{clase}" fill="#fff" opacity=".95">'
            f'<rect x="{x - aspa}" y="{hub_y - aspa}" width="{2 * aspa}" height="{2 * aspa}" fill="none"/>'
            f'{aspas}</g><circle cx="{x}" cy="{hub_y}" r="4" fill="#fff"/></g>')


def hero_svg(m: Marca) -> str:
    """Paisaje energético original y animado (1600x440)."""
    claro = "#ffffff"
    particulas = "".join(
        f'<circle class="rx-part" cx="{x}" cy="{y}" r="{r}" fill="{claro}" '
        f'style="animation-delay:{d}s"/>'
        for x, y, r, d in ((180, 380, 3, 0), (420, 360, 2, 1.5), (760, 390, 3, 3), (980, 350, 2, .8),
                           (1180, 380, 3, 2.2), (1380, 360, 2, 4), (1520, 395, 3, 5.1), (620, 400, 2, 6)))
    paneles = "".join(
        f'<g class="rx-panel" style="animation-delay:{i * .4}s">'
        f'<path d="M{x},{y} l46,-14 l18,22 l-46,14z" fill="{m.oscuro}" stroke="#fff" stroke-width="1.5"/>'
        f'<path d="M{x + 15},{y - 4.5} l18,22 M{x + 31},{y - 9.5} l18,22" stroke="#fff" stroke-width=".8" '
        f'opacity=".7"/></g>'
        for i, (x, y) in enumerate(((1040, 330), (1110, 318), (1180, 306), (1075, 360), (1145, 348))))
    return _compacto(f"""
    <svg viewBox="0 0 1600 440" preserveAspectRatio="xMidYMid slice" role="img"
         aria-label="Ilustración: paisaje con energía solar, eólica y redes eléctricas">
      <defs>
        <linearGradient id="rxCielo" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stop-color="{m.oscuro}"/><stop offset="1" stop-color="{m.primario}"/>
        </linearGradient>
        <radialGradient id="rxSol"><stop offset="0" stop-color="#fff6d5"/>
          <stop offset=".6" stop-color="#ffd166" stop-opacity=".9"/>
          <stop offset="1" stop-color="#ffd166" stop-opacity="0"/></radialGradient>
      </defs>
      <rect width="1600" height="440" fill="url(#rxCielo)"/>
      <circle class="rx-solc" cx="1420" cy="95" r="70" fill="url(#rxSol)"/>
      <circle cx="1420" cy="95" r="26" fill="#fff3c4"/>
      <path d="M0,300 C220,230 420,250 640,285 C860,320 1060,240 1290,255 C1440,265 1530,285 1600,300 L1600,440 L0,440Z"
            fill="#ffffff" opacity=".10"/>
      <path d="M0,340 C260,280 520,300 760,330 C1000,360 1240,290 1600,320 L1600,440 L0,440Z"
            fill="#ffffff" opacity=".16"/>
      {_aerogenerador(860, 300, 150)}{_aerogenerador(940, 310, 120, lenta=True)}
      {_aerogenerador(1010, 318, 95)}
      {_torre(1260, 330, 150, "#ffffff")}{_torre(1500, 335, 130, "#ffffff")}
      <path d="M1220,213 Q1360,250 1465,233" stroke="#fff" stroke-width="1.5" fill="none" opacity=".6"/>
      <path class="rx-cable" d="M1220,213 Q1360,250 1465,233" stroke="#ffd166" stroke-width="3" fill="none"/>
      <path d="M1220,197 Q1360,232 1465,219" stroke="#fff" stroke-width="1.5" fill="none" opacity=".6"/>
      <path class="rx-cable" d="M1220,197 Q1360,232 1465,219" stroke="#ffd166" stroke-width="3" fill="none"
            style="animation-delay:.5s"/>
      <path class="rx-cable" d="M1465,233 Q1540,250 1600,245" stroke="#ffd166" stroke-width="3" fill="none"/>
      {paneles}
      <g transform="translate(1330,300)">
        <path d="M0,40 L0,0 L40,-30 L80,0 L80,40Z" fill="#fff"/>
        <path d="M-8,4 L40,-36 L88,4" stroke="{m.acento}" stroke-width="7" fill="none" stroke-linejoin="round"/>
        <rect class="rx-luz" x="12" y="10" width="18" height="16" rx="2" fill="#ffd166"/>
        <rect class="rx-luz" x="50" y="10" width="18" height="16" rx="2" fill="#ffd166" style="animation-delay:1.1s"/>
        <rect x="84" y="12" width="14" height="20" rx="3" fill="#fff" stroke="{m.oscuro}" stroke-width="2"/>
        <circle class="rx-luz" cx="91" cy="19" r="3" fill="{m.acento}"/>
      </g>
      {particulas}
      <path class="rx-ola" d="M-40,440 L-40,372 C300,450 700,470 1000,430 C1250,398 1450,360 1640,330 L1640,440Z"
            fill="#ffffff"/>
    </svg>
    """)


def barra_superior(m: Marca, chips: tuple[str, ...]) -> str:
    c = "".join(f'<span class="rx-chip">{html.escape(x)}</span>' for x in chips)
    return _compacto(f"""
    <div class="rx-top"><span>{html.escape(m.nombre)}</span>
      <div class="rx-chips">{c}</div><span class="rx-ico" aria-hidden="true">⚡</span></div>
    """)


def hero(m: Marca, titulo: str, subtitulo: str, cta: str | None = None) -> str:
    boton = f'<span class="rx-cta">{html.escape(cta)}</span>' if cta else ""
    return _compacto(f"""
    <div class="rx-hero">{hero_svg(m)}
      <div class="rx-txt"><h1>{html.escape(titulo)}</h1><p>{html.escape(subtitulo)}</p>{boton}</div>
    </div>
    """)


def css_streamlit(m: Marca) -> str:
    """Ajustes de la interfaz de Streamlit a la marca (selectores data-testid estables)."""
    return _compacto(f"""
    h1, h2, h3 {{color:{m.oscuro}}}
    [data-testid="stSidebar"] {{background:#F4F8EC;border-right:4px solid {m.primario}}}
    [data-testid="stMetric"] {{background:#fff;border:1px solid #e3e8d6;border-left:6px solid {m.primario};
      border-radius:14px;padding:12px 14px;box-shadow:0 2px 10px rgba(0,0,0,.04);
      transition:transform .2s ease, box-shadow .2s ease}}
    [data-testid="stMetric"]:hover {{transform:translateY(-3px);box-shadow:0 8px 20px rgba(0,0,0,.08)}}
    [data-testid="stMetricValue"] {{color:{m.oscuro}}}
    .stTabs [data-baseweb="tab"] {{font-weight:700;border-radius:999px 999px 0 0}}
    .stTabs [aria-selected="true"] {{color:{m.oscuro} !important}}
    .stTabs [data-baseweb="tab-highlight"] {{background-color:{m.primario} !important;height:4px}}
    div.stButton > button[kind="primary"], div.stDownloadButton > button {{background:{m.acento};
      border:none;color:#fff;border-radius:999px;font-weight:700;transition:filter .2s ease}}
    div.stButton > button[kind="primary"]:hover, div.stDownloadButton > button:hover {{filter:brightness(1.1)}}
    div.stButton > button {{border-radius:999px}}
    [data-testid="stAlert"] {{border-radius:14px}}
    h3 {{border-left:6px solid {m.primario};padding-left:.9rem !important;margin-top:.6rem}}
    [data-testid="stSidebar"] h3 {{font-size:1.15rem}}
    /* Fondo sobrio: degradado muy suave + trama de puntos casi imperceptible */
    .stApp {{background:
      radial-gradient(circle at 100% 0%, #EEF5DF 0, transparent 38%),
      radial-gradient(circle at 0% 100%, #E9F3EC 0, transparent 35%),
      radial-gradient(rgba(0,121,52,.045) 1px, transparent 1px) 0 0/22px 22px, #FFFFFF}}
    [data-testid="stHeader"] {{background:transparent}}
    /* Transición al cambiar de pestaña y entrada escalonada de tarjetas */
    @keyframes rx-entra {{from{{opacity:0;transform:translateY(14px)}}to{{opacity:1;transform:none}}}}
    .stTabs [data-baseweb="tab-panel"] {{animation:rx-entra .45s ease-out both}}
    [data-testid="stMetric"] {{animation:rx-entra .5s ease-out both}}
    [data-testid="column"]:nth-child(2) [data-testid="stMetric"] {{animation-delay:.06s}}
    [data-testid="column"]:nth-child(3) [data-testid="stMetric"] {{animation-delay:.12s}}
    [data-testid="column"]:nth-child(4) [data-testid="stMetric"] {{animation-delay:.18s}}
    [data-testid="column"]:nth-child(5) [data-testid="stMetric"] {{animation-delay:.24s}}
    .stTabs [data-baseweb="tab"] {{transition:background .25s ease, color .25s ease}}
    .stTabs [data-baseweb="tab"]:hover {{background:#E6EFD2}}
    [data-testid="stVegaLiteChart"], [data-testid="stArrowVegaLiteChart"] {{animation:rx-entra .6s ease-out both}}
    /* Aire entre elementos (texto que quedaba pegado) */
    [data-testid="stMarkdownContainer"] p {{line-height:1.65}}
    [data-testid="stVerticalBlock"] {{gap:1.1rem}}
    [data-testid="stCaptionContainer"] {{margin-bottom:.4rem}}
    @media (prefers-reduced-motion: reduce) {{
      .stTabs [data-baseweb="tab-panel"], [data-testid="stMetric"], [data-testid="stVegaLiteChart"],
      [data-testid="stArrowVegaLiteChart"] {{animation:none !important}}
    }}
    [data-testid="stMarkdownContainer"] strong {{color:{m.oscuro}}}
    [data-testid="stDataFrame"] {{border:1px solid #e3e8d6;border-radius:12px;overflow:hidden}}
    [data-testid="stExpander"] details {{border:2px solid {m.primario};border-radius:14px}}
    [data-testid="stExpander"] summary {{font-weight:700;color:{m.oscuro}}}
    .stTabs [data-baseweb="tab-list"] {{gap:6px}}
    .stTabs [data-baseweb="tab"] {{background:#F4F8EC;padding:6px 16px}}
    .stTabs [aria-selected="true"] {{background:#E6EFD2}}
    [data-testid="stSidebar"] h4 {{color:{m.oscuro}}}
    """)
