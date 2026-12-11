#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if ! command -v python3 >/dev/null 2>&1; then
  echo "No se encontró Python 3. Instala Python 3.11 o 3.12 y vuelve a intentarlo."
  exit 1
fi

if ! command -v java >/dev/null 2>&1; then
  echo "No se encontró Java. Instala Java 17 o 21 y vuelve a intentarlo."
  exit 1
fi

if [ ! -x ".venv/bin/python" ]; then
  python3 -m venv .venv
fi

.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -c "import nltk; nltk.download('stopwords', quiet=True)"
.venv/bin/python -m streamlit run app.py
