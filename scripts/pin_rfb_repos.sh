#!/usr/bin/env bash
# Pin Receita Federal MIT-licensed Tax Reform calculators (Portaria Cotec nº 342)
# Run outside the offline sandbox to record exact commit SHAs and SQLite hashes.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
DEST="${1:-${REPO_ROOT}/external/rfb-calculators}"
MANIFEST="${REPO_ROOT}/data/manifests/rfb_repos_manifest.json"
mkdir -p "$DEST" "$(dirname "$MANIFEST")"

REPOS=(
  "calculadora-rtc-regime-regular"
  "calculadora-rtc-simples-nacional"
  "calculadora-rtc-gerador-danfse"
)

echo "{" > "$MANIFEST"
echo "  \"pinned_at\": \"$(date -u +%Y-%m-%dT%H:%M:%SZ)\"," >> "$MANIFEST"
echo "  \"repos\": {" >> "$MANIFEST"

for i in "${!REPOS[@]}"; do
  repo="${REPOS[$i]}"
  url="https://github.com/ReceitaFederal/${repo}.git"
  dir="${DEST}/${repo}"
  if [ -d "$dir/.git" ]; then
    git -C "$dir" fetch --depth 1 origin
  else
    git clone --depth 1 "$url" "$dir"
  fi
  sha="$(git -C "$dir" rev-parse HEAD)"
  comma=","
  if [ "$i" -eq "$((${#REPOS[@]} - 1))" ]; then comma=""; fi
  echo "    \"${repo}\": {\"url\": \"${url}\", \"commit_sha\": \"${sha}\"}${comma}" >> "$MANIFEST"
done

echo "  }" >> "$MANIFEST"
echo "}" >> "$MANIFEST"
cat "$MANIFEST"
