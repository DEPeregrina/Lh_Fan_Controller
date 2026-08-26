#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
project_dir="$(dirname -- "$script_dir")"
data_dir="${XDG_DATA_HOME:-$HOME/.local/share}"
desktop_dir="$data_dir/applications"
launcher="$desktop_dir/lh-fan-controller.desktop"
icon_dir="$data_dir/icons/hicolor/scalable/apps"
install_root="$data_dir/lh-fan-controller"
runtime_dir="$install_root/runtime"
executable="$runtime_dir/bin/lh-fan-controller"

python3 -m venv --system-site-packages "$runtime_dir"
"$runtime_dir/bin/python" -m pip install --no-deps --no-build-isolation --upgrade "$project_dir"
mkdir -p "$desktop_dir"
mkdir -p "$icon_dir"
sed "s|@EXEC@|$executable|g" "$project_dir/assets/lh-fan-controller.desktop.in" > "$launcher"
install -m 0644 "$project_dir/assets/lh-fan-controller.svg" "$icon_dir/lh-fan-controller.svg"
chmod 0644 "$launcher"
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$desktop_dir" || true
rm -rf "$project_dir/build" "$project_dir/dist" "$project_dir/lh_fan_controller.egg-info"
printf 'Instalado: %s\n' "$executable"
