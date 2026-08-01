#!/bin/bash
# A script for preparing Hyprcursor binaries of Notwaita Cursors.
# Spec: https://standards.hyprland.org/hyprcursor

version="v1.0.0-alpha1"

error() (
  set -o pipefail
  "$@" 2> >(sed $'s,.*,\e[31m&\e[m,' >&2)
)

if ! type -p hyprcursor-util >/dev/null; then
  error hyprcursor-util
  exit 127 # exit program with "command not found" error code
fi

if ! type -p python3 >/dev/null; then
  error python3
  exit 127
fi

themes=("Notwaita-Black" "Notwaita-Gray" "Notwaita-White")

# Cleanup old builds
rm -rf hyprcursors
for key in "${themes[@]}"; do
  rm -rf "themes/${key}-Hyprcursor"
done

# Generating working themes (recolored SVGs + meta.hl) from the SVG sources
python3 scripts/gen-hyprcursor.py -o hyprcursors -v "$version" || exit 1

mkdir -p themes bin

# Compiling working themes into .hlc packages
for key in "${themes[@]}"; do
  hyprcursor-util --create "hyprcursors/$key" --output themes &
  PID=$!
  wait $PID

  # hyprcursor-util writes to '<output>/theme_<name>'
  rm -rf "themes/${key}-Hyprcursor"
  mv "themes/theme_${key}" "themes/${key}-Hyprcursor"
  cp COPYING* "themes/${key}-Hyprcursor/"
done

# Compressing Binaries
cd themes || exit

for key in "${themes[@]}"; do
  tar -cJvf "../bin/${key}-Hyprcursor.tar.xz" "${key}-Hyprcursor" &
  PID=$!
  wait $PID
done

cd ..
