#!/usr/bin/env bash
# Install evernote-backup into an isolated venv + a cert-safe `eb` wrapper.
set -euo pipefail

VENV="$HOME/.local/evernote-backup-venv"

echo "→ Creating isolated Python venv at $VENV"
python3 -m venv "$VENV"

echo "→ Installing evernote-backup (+certifi)"
# --isolated + PIP_USER=0 defeat a globally-forced pip --user (which errors inside a venv).
# evernote-backup is pinned (like Yarle in 4-convert.sh) so a future release can't change its
# CLI/log output, which 3-extract.sh parses to list notebooks. Bump deliberately + re-test.
PIP_USER=0 "$VENV/bin/pip" install --isolated -q --upgrade pip certifi "evernote-backup==1.13.1"

echo "→ Writing cert-safe wrapper at ~/.local/bin/eb"
mkdir -p "$HOME/.local/bin"
cat > "$HOME/.local/bin/eb" <<'SH'
#!/usr/bin/env bash
# evernote-backup wrapper: point SSL at certifi's CA bundle.
# (python.org Python otherwise fails HTTPS with CERTIFICATE_VERIFY_FAILED.)
VENV="$HOME/.local/evernote-backup-venv"
CERTS="$("$VENV/bin/python" -m certifi)"
exec env SSL_CERT_FILE="$CERTS" REQUESTS_CA_BUNDLE="$CERTS" "$VENV/bin/evernote-backup" "$@"
SH
chmod +x "$HOME/.local/bin/eb"

echo "✅ Installed: $("$HOME/.local/bin/eb" --version)"
echo "   If 'eb' isn't on PATH later, call it as: ~/.local/bin/eb"
