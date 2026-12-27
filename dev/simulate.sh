#!/usr/bin/env bash
# Run Pixa Desktop straight from this checkout with throwaway demo data, without installing.
# On Hyprland it also adds runtime-only window rules so widgets float and stay pinned like
# they do on Cinnamon (nothing is written to your Hyprland config).
#
#   dev/simulate.sh           # demo data in $TMPDIR/pixa_desktop_sim
#   dev/simulate.sh --fresh   # wipe the demo data first
#   dev/simulate.sh --quit    # stop the simulation
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export PIXA_DATA_DIR="${PIXA_DATA_DIR:-${TMPDIR:-/tmp}/pixa_desktop_sim}"
export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"
[ -n "${WAYLAND_DISPLAY:-}" ] && export GDK_BACKEND=x11

if [ "${1:-}" = "--quit" ]; then
  exec python3 -m pixa_desktop --quit
fi
if [ "${1:-}" = "--fresh" ]; then
  python3 -m pixa_desktop --quit >/dev/null 2>&1 || true
  rm -rf "$PIXA_DATA_DIR"
fi

if command -v hyprctl >/dev/null && [ -n "${HYPRLAND_INSTANCE_SIGNATURE:-}" ]; then
  hyprctl eval 'hl.window_rule({ name = "pixa-widget-sim", match = { class = "^pixa-desktop-widget$" }, float = true, pin = true, border_size = 0, no_shadow = true, no_blur = true, rounding = 0 })' >/dev/null
  hyprctl eval 'hl.window_rule({ name = "pixa-popup-sim", match = { class = "^pixa-desktop-popup$" }, float = true, pin = true, border_size = 0, no_shadow = true })' >/dev/null
  hyprctl eval 'hl.window_rule({ name = "pixa-main-sim", match = { class = "^pixa-desktop$" }, float = true, size = "760 900", center = true })' >/dev/null
fi

echo "Data: $PIXA_DATA_DIR"
setsid nohup python3 -m pixa_desktop --demo >"$PIXA_DATA_DIR.log" 2>&1 &
echo "Started (log: $PIXA_DATA_DIR.log). Stop with: dev/simulate.sh --quit"
