#!/usr/bin/env bash
# Install Pixa Desktop for the current user (Linux Mint / Ubuntu / Debian; works on any GTK desktop).
# Re-run it any time to update. No root needed unless system packages are missing.
set -euo pipefail

APP_ID="io.github.wgoldthwaite.PixaDesktop"
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LIB="${XDG_DATA_HOME:-$HOME/.local/share}/pixa_desktop/app"
BIN="$HOME/.local/bin"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
ICONS="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/scalable/apps"
AUTOSTART="${XDG_CONFIG_HOME:-$HOME/.config}/autostart"
LAUNCH=1
for arg in "$@"; do
  case "$arg" in
    --no-launch) LAUNCH=0 ;;
    -h|--help) echo "usage: ./install.sh [--no-launch]"; exit 0 ;;
  esac
done

say() { printf '\033[1;32m==>\033[0m %s\n' "$*"; }

# 1. Dependencies: all of these ship with Linux Mint, so this is normally a no-op.
if ! python3 -c 'import gi; gi.require_version("Gtk","3.0"); gi.require_version("PangoCairo","1.0"); from gi.repository import Gtk, PangoCairo; import cairo' 2>/dev/null; then
  say "Installing GTK Python bindings (needs your password)"
  if command -v apt-get >/dev/null; then
    sudo apt-get update
    sudo apt-get install -y python3-gi python3-gi-cairo python3-cairo gir1.2-gtk-3.0 gir1.2-pango-1.0 libnotify-bin
  elif command -v dnf >/dev/null; then
    sudo dnf install -y python3-gobject python3-cairo gtk3 libnotify
  elif command -v pacman >/dev/null; then
    sudo pacman -S --needed --noconfirm python-gobject python-cairo gtk3 libnotify
  else
    echo "Please install PyGObject, pycairo and GTK 3 with your package manager, then re-run." >&2
    exit 1
  fi
fi

# 2. Stop a running copy so the update takes effect.
if [ -x "$BIN/pixa-desktop" ]; then
  "$BIN/pixa-desktop" --quit >/dev/null 2>&1 || true
  sleep 1
fi

# 3. Program files.
say "Installing to $LIB"
rm -rf "$LIB"
mkdir -p "$LIB" "$BIN" "$APPS" "$ICONS" "$AUTOSTART"
cp -r "$SRC/pixa_desktop" "$LIB/"
find "$LIB" -name '__pycache__' -prune -exec rm -rf {} +

cat > "$BIN/pixa-desktop" <<EOF
#!/bin/sh
# Pixa Desktop launcher. On Wayland sessions we use XWayland so widgets can be placed freely.
if [ -n "\$WAYLAND_DISPLAY" ] && [ -z "\$PIXA_NATIVE_WAYLAND" ]; then export GDK_BACKEND=x11; fi
PYTHONPATH="$LIB\${PYTHONPATH:+:\$PYTHONPATH}" exec python3 -m pixa_desktop "\$@"
EOF
chmod +x "$BIN/pixa-desktop"

cp "$SRC/data/pixa-desktop.svg" "$ICONS/pixa-desktop.svg"
gtk-update-icon-cache -q -t "${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor" 2>/dev/null || true

# 4. Menu entry (named after the app id so desktop notifications are attributed to Pixa).
cat > "$APPS/$APP_ID.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Pixa
GenericName=Year in Pixels
Comment=Habit tracker & mood journal: every day is one colored pixel
Exec=$BIN/pixa-desktop
Icon=pixa-desktop
Terminal=false
Categories=Utility;Office;
Keywords=habit;tracker;mood;journal;pixels;year;
StartupWMClass=pixa-desktop
Actions=widgets;

[Desktop Action widgets]
Name=Show desktop widgets only
Exec=$BIN/pixa-desktop --hidden
EOF
update-desktop-database -q "$APPS" 2>/dev/null || true

# 5. Start with the session so the widgets are always on the desktop.
cat > "$AUTOSTART/pixa-desktop.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Pixa Desktop widgets
Exec=$BIN/pixa-desktop --hidden
Icon=pixa-desktop
X-GNOME-Autostart-enabled=true
X-GNOME-Autostart-Delay=5
NoDisplay=false
EOF

say "Installed. Find “Pixa” in the menu; the widget starts with your session."
if [ "$LAUNCH" = 1 ] && { [ -n "${DISPLAY:-}" ] || [ -n "${WAYLAND_DISPLAY:-}" ]; }; then
  say "Starting Pixa — your widget will appear on the desktop."
  nohup "$BIN/pixa-desktop" >/dev/null 2>&1 &
fi
