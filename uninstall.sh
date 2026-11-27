#!/usr/bin/env bash
set -euo pipefail
APP_ID=io.github.mdview.MdView
rm -f "$HOME/.local/bin/mdview" "$HOME/.local/share/applications/$APP_ID.desktop" \
      "$HOME/.local/share/icons/hicolor/scalable/apps/$APP_ID.svg"
rm -rf "$HOME/.local/share/mdview"
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
echo "Uninstalled MD View."
