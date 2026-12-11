#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"

git add .
if ! git diff --cached --quiet; then
    git commit -m "sync $(date '+%Y-%m-%d %H:%M:%S')"
fi
git push -u origin main

revision=$(git rev-parse refs/heads/main)
for ((tentative=0; tentative<30; tentative++)); do
    run=$(gh run list --workflow pages.yml --branch main --event push --commit "$revision" \
        --limit 1 --json databaseId --jq '.[0].databaseId // empty')
    if [[ -n "$run" ]]; then
        gh run view "$run" --json url --jq .url
        exec gh run watch "$run" --exit-status
    fi
    sleep 2
done
echo "Push reçu, mais aucune exécution GitHub Pages trouvée pour $revision." >&2
exit 1
