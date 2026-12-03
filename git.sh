#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"

python3 -B scripts/publish.py
git add .
if ! git diff --cached --quiet; then
    git commit -m "sync $(date '+%Y-%m-%d %H:%M:%S')"
fi
git push -u origin main
