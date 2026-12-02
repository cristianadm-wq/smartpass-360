@echo off
title SmartPass 360
echo.
echo ========================================
echo   SmartPass 360 - Inicio para Windows
echo ========================================
echo.

if not exist .env (
  copy .env.example .env >nul
  echo Se creo el archivo .env.
  echo Abre .env, pega tu MONGO_URI y vuelve a ejecutar este archivo.
  pause
  exit /b 1
)

if not exist .venv (
  echo Creando entorno virtual...
  py -m venv .venv
)

echo Instalando o verificando dependencias...
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 (
  echo No fue posible instalar las dependencias.
  pause
  exit /b 1
)

echo.
echo Abre en el navegador: http://127.0.0.1:5000
echo Para detener la aplicacion usa Ctrl + C.
echo.
.venv\Scripts\python.exe app.py
pause
