#!/usr/bin/env bash
# Remove Pixa Desktop. Your logs are kept unless you pass --purge.
set -euo pipefail

DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
BIN="$HOME/.local/bin/pixa-desktop"

[ -x "$BIN" ] && "$BIN" --quit >/dev/null 2>&1 || true
rm -rf "$DATA/pixa_desktop/app"
rm -f "$BIN" \
      "$DATA/applications/io.github.wgoldthwaite.PixaDesktop.desktop" \
      "$DATA/icons/hicolor/scalable/apps/pixa-desktop.svg" \
      "${XDG_CONFIG_HOME:-$HOME/.config}/autostart/pixa-desktop.desktop"
update-desktop-database -q "$DATA/applications" 2>/dev/null || true

if [ "${1:-}" = "--purge" ]; then
  rm -rf "$DATA/pixa_desktop"
  echo "Pixa Desktop and all of its data were removed."
else
  echo "Pixa Desktop was removed. Your logs are still in $DATA/pixa_desktop (use --purge to delete them)."
fi
