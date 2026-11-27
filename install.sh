#!/usr/bin/env bash
# Installs MD View for the current user (no root needed).
# Usage: ./install.sh [--default]   (--default makes it the default .md viewer)
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
APP_ID=io.github.mdview.MdView
BIN="$HOME/.local/bin"; SHARE="$HOME/.local/share"
mkdir -p "$BIN" "$SHARE/applications" "$SHARE/icons/hicolor/scalable/apps" "$SHARE/mdview"

install -m 755 "$SRC/mdview.py" "$SHARE/mdview/mdview.py"
ln -sf "$SHARE/mdview/mdview.py" "$BIN/mdview"
install -m 644 "$SRC/mdview.svg" "$SHARE/icons/hicolor/scalable/apps/$APP_ID.svg"

cat > "$SHARE/applications/$APP_ID.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=MD View
GenericName=Markdown Viewer
Comment=View Markdown documents
Exec=$BIN/mdview %F
Icon=$APP_ID
Terminal=false
Categories=Office;Viewer;
MimeType=text/markdown;text/x-markdown;
Keywords=markdown;md;readme;viewer;
StartupNotify=true
StartupWMClass=$APP_ID
DESK

update-desktop-database "$SHARE/applications" 2>/dev/null || true
gtk-update-icon-cache -f -t "$SHARE/icons/hicolor" 2>/dev/null || true

if [[ "${1:-}" == "--default" ]]; then
  xdg-mime default "$APP_ID.desktop" text/markdown text/x-markdown
  echo "MD View is now the default Markdown viewer."
fi
echo "Installed. Launch 'MD View' from the app grid or run: mdview FILE.md"
