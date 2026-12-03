#!/usr/bin/env bash
# Radiografia Energetica del Hogar - macOS / Linux
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  echo "[1/3] Creando entorno de Python..."
  python3 -m venv .venv
fi
if [ ! -f .venv/instalado.ok ]; then
  echo "[2/3] Instalando librerias (solo la primera vez)..."
  .venv/bin/python -m pip install --disable-pip-version-check -q -r requirements.txt
  .venv/bin/python -m pip install --disable-pip-version-check -q -e .
  touch .venv/instalado.ok
fi
echo "[3/3] Abriendo http://localhost:8501 ..."
( sleep 6; (xdg-open http://localhost:8501 || open http://localhost:8501) >/dev/null 2>&1 || true ) &
exec .venv/bin/python -m streamlit run app/dashboard.py
