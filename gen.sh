#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ ! -x _venv/bin/python ]; then
    python3 -m venv _venv
fi
if ! _venv/bin/python -c 'from PIL import Image, ImageOps' 2>/dev/null; then
    _venv/bin/python -m pip install --no-input Pillow
fi
exec _venv/bin/python scripts/publish.py "${1:-_site}"
