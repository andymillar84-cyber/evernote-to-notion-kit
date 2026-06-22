#!/usr/bin/env bash
# Convert ENEX → Markdown with Yarle (StandardMD, Notion-friendly).
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

# Pin Yarle so a future release can't silently change the output format the
# post-processors below depend on. Bump deliberately + re-test (see scripts/tests/).
YARLE_VERSION="6.17.0"

WORK="${1:-$HOME/evernote-export}"
OUT="$WORK/markdown"
CFG="$WORK/yarle-config.json"
rm -rf "$OUT"; mkdir -p "$OUT"   # start clean on re-runs

# Build the Yarle config. StandardMD = Notion-friendly markdown.
# templateFile is intentionally OMITTED — leaving it set makes Yarle crash on a missing template path.
# resourcesDir is set explicitly to "_resources" because fix_attachment_names.py globs that exact
# folder name — the two MUST stay in sync.
python3 - "$WORK" "$OUT" "$CFG" <<'PY'
import json, os, sys, glob
work, out, cfgpath = sys.argv[1], sys.argv[2], sys.argv[3]
enex_dir = os.path.join(work, "enex")
enex = sorted(glob.glob(os.path.join(enex_dir, "*.enex")))
if not enex:
    sys.exit("No ENEX files found in {} — run 3-extract.sh first.".format(enex_dir))
# Yarle accepts EITHER a single .enex file OR a directory to scan — NOT a list of files
# (a multi-file list makes it readdirSync the first entry -> ENOTDIR crash). Pass the dir,
# which handles both the single-notebook and multi-notebook cases.
cfg = {
    "enexSources": [enex_dir],
    "outputDir": out,
    "resourcesDir": "_resources",
    "isMetadataNeeded": True,
    "isNotebookNameNeeded": True,
    "skipWebClips": False,
    "skipTags": False,
    "useHashTags": True,
    "outputFormat": "StandardMD",
    "taskOutputFormat": "StandardMD",
    "skipEnexFileNameFromOutputPath": False,
    "urlEncodeFileNamesAndLinks": False,
    "nestedTags": {"separatorInEN": "_", "replaceSeparatorWith": "/", "replaceSpaceWith": "-"},
    "dateFormat": "YYYY-MM-DD",
}
with open(cfgpath, "w") as f:
    f.write(json.dumps(cfg, indent=2))
print("Yarle config: {} ENEX file(s) -> {}".format(len(enex), out))
PY

echo "→ Converting ENEX → Markdown with Yarle@$YARLE_VERSION…"
npx -y "yarle-evernote-to-md@$YARLE_VERSION" --configFile "$CFG"

# Yarle writes attachments as unknown_filename.N — restore their real names from the source ENEX.
echo "→ Restoring real attachment filenames…"
python3 "$SCRIPT_DIR/fix_attachment_names.py" "$WORK"

# Tidy Yarle's cosmetic quirks (indented metadata code-block, run-together links).
echo "→ Tidying Markdown for Notion…"
python3 "$SCRIPT_DIR/clean_markdown.py" "$WORK"

echo "✅ Markdown in $OUT/ — review it with the user before importing to Notion."
