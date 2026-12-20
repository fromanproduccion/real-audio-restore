#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
cd "$REPO_ROOT"

VERSION="${APP_VERSION:-0.1.0}"
ARCH="$(uname -m)"
if [ "$ARCH" = "arm64" ]; then
    ARCH_LABEL="arm64"
else
    ARCH_LABEL="x86_64"
fi

echo "==> Construyendo Real Audio Restore v${VERSION} para macOS (${ARCH_LABEL})..."

rm -rf build dist pkg_root pkg_scripts dmg_root
mkdir -p pkg_root/Applications pkg_scripts dmg_root

pyinstaller --noconfirm --clean --windowed \
    --name "Real Audio Restore" \
    --osx-bundle-identifier "com.fromanproduccion.realaudiorestore" \
    --hidden-import "real_audio_restore.workers.separate_worker" \
    --hidden-import "real_audio_restore.workers.protocol" \
    --collect-submodules "real_audio_restore" \
    real_audio_restore/main.py

# Firma ad-hoc (necesaria en Apple Silicon para evitar error de app dañada)
codesign --force --deep --sign - "dist/Real Audio Restore.app"

# 1. Instalador nativo .pkg
cp -R "dist/Real Audio Restore.app" "pkg_root/Applications/Real Audio Restore.app"
cp "$SCRIPT_DIR/postinstall" "pkg_scripts/postinstall"
chmod +x "pkg_scripts/postinstall"

COMPONENT_PKG="dist/RealAudioRestore-component.pkg"
FINAL_PKG="dist/RealAudioRestore-macOS-${ARCH_LABEL}.pkg"

pkgbuild \
    --root pkg_root \
    --scripts pkg_scripts \
    --identifier "com.fromanproduccion.realaudiorestore" \
    --version "$VERSION" \
    --install-location "/" \
    "$COMPONENT_PKG"

productbuild --package "$COMPONENT_PKG" "$FINAL_PKG"
rm -f "$COMPONENT_PKG"

# 2. Imagen .dmg (arrastrar a Aplicaciones)
cp -R "dist/Real Audio Restore.app" "dmg_root/Real Audio Restore.app"
ln -s /Applications "dmg_root/Applications"

FINAL_DMG="dist/RealAudioRestore-macOS-${ARCH_LABEL}.dmg"
hdiutil create \
    -volname "Real Audio Restore" \
    -srcfolder dmg_root \
    -ov \
    -format UDZO \
    "$FINAL_DMG"

rm -rf pkg_root pkg_scripts dmg_root

echo "==> Instaladores listos:"
ls -lh "$FINAL_PKG" "$FINAL_DMG"
