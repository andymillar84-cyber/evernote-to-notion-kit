#!/usr/bin/env bash
# Sync the account locally, then export to ENEX.
#
# Usage:
#   bash scripts/3-extract.sh                                  # whole account
#   bash scripts/3-extract.sh ~/evernote-export "Projects" "Resources"
#                                                              # only those notebooks
# Arg 1 = work dir (default ~/evernote-export). Args 2+ = notebook names to scope to.
#   --list-only (as the FIRST arg) syncs + lists the notebooks, then STOPS before exporting —
#   use it to show the user the notebooks and agree the scope before committing to an export.
set -euo pipefail

LIST_ONLY=0
if [ "${1:-}" = "--list-only" ]; then LIST_ONLY=1; shift; fi
WORK="${1:-$HOME/evernote-export}"
if [ $# -gt 0 ]; then shift; fi   # remaining args (if any) are notebook names
DB="$WORK/en_backup.db"
EB="$HOME/.local/bin/eb"

echo "→ Syncing all notes from Evernote (one-time download)…"
# Resumable: if interrupted, just re-run — sync continues from where it left off.
"$EB" sync --database "$DB"

echo "→ Notebooks in your account:"
"$EB" manage list --database "$DB" 2>&1 | sed -n 's/.*| INFO | //p' \
  | grep -vE '^(Reading database|Listing notebooks|---)' || true

if [ "$LIST_ONLY" -eq 1 ]; then
  echo "→ (--list-only) Stopping before export. Re-run with the notebook names to migrate, e.g.:"
  echo "    bash scripts/3-extract.sh \"$WORK\" \"Projects\" \"Resources\""
  exit 0
fi

# Build -n flags from any notebook names passed as arguments (bash 3.2-safe).
NB_ARGS=()
for nb in "$@"; do
  NB_ARGS+=(-n "$nb")
done

echo "→ Exporting to ENEX…"
rm -rf "$WORK/enex"; mkdir -p "$WORK/enex"   # start clean — stale runs would pile up "Notebook (1).enex" and break the converter
if [ ${#NB_ARGS[@]} -gt 0 ]; then
  echo "   (scoped to: $*)"
  "$EB" export --database "$DB" "${NB_ARGS[@]}" "$WORK/enex/"
else
  echo "   (whole account — pass notebook names as args to scope)"
  "$EB" export --database "$DB" "$WORK/enex/"
fi

echo "✅ ENEX files in $WORK/enex/:"
ls -la "$WORK/enex/"
