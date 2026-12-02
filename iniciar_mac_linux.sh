#!/usr/bin/env bash
set -e

echo ""
echo "========================================"
echo "  SmartPass 360 - Inicio para Mac/Linux"
echo "========================================"
echo ""

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Se creo el archivo .env."
  echo "Abre .env, pega tu MONGO_URI y ejecuta nuevamente este archivo."
  exit 1
fi

if [ ! -d .venv ]; then
  echo "Creando entorno virtual..."
  python3 -m venv .venv
fi

echo "Instalando o verificando dependencias..."
.venv/bin/python -m pip install -r requirements.txt

echo ""
echo "Abre en el navegador: http://127.0.0.1:5000"
echo "Para detener la aplicacion usa Ctrl + C."
echo ""
.venv/bin/python app.py
