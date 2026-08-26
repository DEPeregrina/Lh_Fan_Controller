#!/usr/bin/env bash
set -euo pipefail

data_dir="${XDG_DATA_HOME:-$HOME/.local/share}"
install_root="$data_dir/lh-fan-controller"
rm -rf "$install_root"
rm -f "$data_dir/applications/lh-fan-controller.desktop"
rm -f "$data_dir/icons/hicolor/scalable/apps/lh-fan-controller.svg"
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$data_dir/applications" || true
