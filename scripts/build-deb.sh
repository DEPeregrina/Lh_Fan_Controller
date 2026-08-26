#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
project_dir="$(dirname -- "$script_dir")"
version="$(PYTHONPATH="$project_dir" python3 -c 'from fan_widget import __version__; print(__version__)')"
machine="$(uname -m)"
case "$machine" in
    x86_64) architecture="amd64" ;;
    aarch64) architecture="arm64" ;;
    *) printf 'Arquitectura no soportada: %s\n' "$machine" >&2; exit 1 ;;
esac

build_dir="$project_dir/build/deb"
stage_dir="$build_dir/root"
dist_dir="$project_dir/dist"
package_file="$dist_dir/lh-fan-controller_${version}_${architecture}.deb"

rm -rf "$build_dir" "$project_dir/build/pyinstaller"
mkdir -p "$stage_dir/DEBIAN" \
         "$stage_dir/opt/lh-fan-controller" \
         "$stage_dir/usr/bin" \
         "$stage_dir/usr/share/applications" \
         "$stage_dir/usr/share/icons/hicolor/scalable/apps" \
         "$stage_dir/usr/share/doc/lh-fan-controller" \
         "$dist_dir"

pyinstaller --noconfirm --clean \
    --distpath "$build_dir/pyinstaller-dist" \
    --workpath "$project_dir/build/pyinstaller" \
    "$project_dir/run.spec"

install -m 0755 "$build_dir/pyinstaller-dist/lh-fan-controller" \
    "$stage_dir/opt/lh-fan-controller/lh-fan-controller"
ln -s ../../opt/lh-fan-controller/lh-fan-controller \
    "$stage_dir/usr/bin/lh-fan-controller"
install -m 0644 "$project_dir/assets/lh-fan-controller.svg" \
    "$stage_dir/usr/share/icons/hicolor/scalable/apps/lh-fan-controller.svg"
sed 's|@EXEC@|/usr/bin/lh-fan-controller|g' \
    "$project_dir/assets/lh-fan-controller.desktop.in" \
    > "$stage_dir/usr/share/applications/lh-fan-controller.desktop"
chmod 0644 "$stage_dir/usr/share/applications/lh-fan-controller.desktop"
gzip -9 -c "$project_dir/README.md" \
    > "$stage_dir/usr/share/doc/lh-fan-controller/README.md.gz"
chmod 0644 "$stage_dir/usr/share/doc/lh-fan-controller/README.md.gz"
install -m 0644 "$project_dir/packaging/deb/copyright" \
    "$stage_dir/usr/share/doc/lh-fan-controller/copyright"
install -m 0644 "$project_dir/LICENSE" \
    "$stage_dir/usr/share/doc/lh-fan-controller/LICENSE"
find "$stage_dir" -type d -exec chmod 0755 {} +

installed_size="$(du -sk "$stage_dir" | cut -f1)"
sed -e "s|@VERSION@|$version|g" \
    -e "s|@ARCH@|$architecture|g" \
    -e "s|@INSTALLED_SIZE@|$installed_size|g" \
    "$project_dir/packaging/deb/control.in" > "$stage_dir/DEBIAN/control"

rm -f "$package_file"
dpkg-deb --root-owner-group --build "$stage_dir" "$package_file"
printf 'Paquete creado: %s\n' "$package_file"
