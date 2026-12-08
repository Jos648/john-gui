#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

echo "=========================================="
echo "  John the Ripper - Local GUI baslayir"
echo "=========================================="
echo

if command -v python3 &>/dev/null; then
    PYTHON=python3
elif command -v python &>/dev/null; then
    PYTHON=python
else
    echo "[XETA] python tapilmadi. Qurun: sudo apt install python3 python3-venv"
    exit 1
fi

if [ ! -d venv ]; then
    echo "[1/3] Virtual environment yaradilir..."
    "$PYTHON" -m venv venv
fi

# Find venv's own python/pip regardless of OS layout
if [ -f "venv/bin/python" ]; then
    VENV_PY="venv/bin/python"
elif [ -f "venv/Scripts/python.exe" ]; then
    VENV_PY="venv/Scripts/python.exe"
else
    echo "[XETA] venv duzgun yaranmayib (python tapilmadi). venv qovlugunu silib yeniden cehd edin:"
    echo "        rm -rf venv && bash start.sh"
    exit 1
fi

echo "[2/3] Kitabxanalar qurulur..."
"$VENV_PY" -m pip install -q --upgrade pip
"$VENV_PY" -m pip install -q -r requirements.txt

echo "[3/3] Server baslayir: http://127.0.0.1:5000"
( sleep 2 && ( xdg-open http://127.0.0.1:5000 2>/dev/null || open http://127.0.0.1:5000 2>/dev/null || start http://127.0.0.1:5000 2>/dev/null || true ) ) &
"$VENV_PY" app.py
