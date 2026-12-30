#!/usr/bin/env bash
# Test the archive written by scripts/build_macos_app.py.
# Usage: scripts/smoke-macos.sh [arm64|x86_64]
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
arch="${1:-arm64}"
out=target/ci-samples
smoke=target/macos-smoke
rm -rf "$out" "$smoke"
mkdir -p "$out" "$smoke"

ditto -x -k "dist/blood-office-macos-$arch.zip" "$smoke"
bundle="$smoke/Blood Office.app"
app="$bundle/Contents/MacOS/blood-office"
codesign --verify --strict "$bundle"
plutil -lint "$bundle/Contents/Info.plist"
file "$app" | grep "Mach-O 64-bit executable $arch"

version="$(plutil -extract CFBundleShortVersionString raw "$bundle/Contents/Info.plist")"
"$app" --version | grep -F "Blood Office $version "

"$app" --write-samples "$out"
"$app" --convert "$out/sample.docx" "$out/converted.pdf"
"$app" --convert "$out/sample.xlsx" "$out/converted.csv"
"$app" --convert "$out/sample.pptx" "$out/converted.bslides"
"$app" --convert "$out/converted.bslides" "$out/roundtrip.pptx"
"$app" --convert "$out/sample.bdoc" "$out/roundtrip.docx"

for tab in writer calc slides; do
  "$app" --tab "$tab" --headless-render "$smoke/$tab.png" --frames 30
  file "$smoke/$tab.png" | grep "PNG image data"
done

python3 -m venv "$smoke/venv"
"$smoke/venv/bin/pip" install --quiet --disable-pip-version-check python-docx openpyxl python-pptx pypdf
"$smoke/venv/bin/python" scripts/validate_samples.py "$out"
