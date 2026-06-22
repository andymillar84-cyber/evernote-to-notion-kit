#!/usr/bin/env bash
# Authenticate to Evernote via OAuth. RUN THIS IN THE BACKGROUND (it waits for the browser).
set -euo pipefail

WORK="${1:-$HOME/evernote-export}"
mkdir -p "$WORK"
DB="$WORK/en_backup.db"
LOG="$WORK/login.log"
EB="$HOME/.local/bin/eb"

# Already authenticated? The DB holds a ~1-year token — never clobber it silently.
if [ -f "$DB" ]; then
  echo "✅ Already initialized — using the existing login at $DB"
  echo "   (The saved token lasts ~1 year. To force a fresh login: rm \"$DB\" then re-run.)"
  exit 0
fi

echo "→ Opening Evernote authorization in your browser…"
echo "  Sign in and click AUTHORIZE. No API key needed."

# evernote-backup's OAuth aborts with "OAuth requires user input!" if stdout isn't a terminal —
# exactly the case when an agent launches it. `script` allocates a pseudo-terminal so the guard
# passes. The OAuth needs no keyboard input: it opens the browser and waits on a localhost callback.
#
# IMPORTANT: on macOS `script` exits 0 even when the child command fails, so its exit code is
# meaningless here. Verify success explicitly from the log + DB below instead of trusting $?.
set +e
script -q "$LOG" "$EB" init-db --database "$DB"
set -e

if [ -f "$DB" ] && grep -qi "successfully authenticated" "$LOG"; then
  echo "✅ Authenticated. Local database: $DB"
  exit 0
fi

echo "❌ Evernote login did not complete." >&2
echo "   database created: $([ -f "$DB" ] && echo yes || echo no) | log shows success: $(grep -qi 'successfully authenticated' "$LOG" 2>/dev/null && echo yes || echo no)" >&2
echo "   --- last lines of $LOG ---" >&2
tail -n 15 "$LOG" 2>/dev/null >&2 || true
echo "   ---------------------------" >&2
echo "   Likely causes & fixes:" >&2
echo "     • Browser closed / Authorize not clicked  → just re-run this script." >&2
echo "     • Port 10500 busy (a previous attempt still running) → close it, then re-run." >&2
echo "     • Half-made database blocking a retry → it has been removed; re-run this script." >&2
rm -f "$DB"   # drop any half-initialised DB so the next attempt starts clean
exit 1
