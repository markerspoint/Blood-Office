#!/usr/bin/env python3
"""Build "Blood Office.app" for macOS on Apple Silicon or Intel.

Usage:
    python3 scripts/build_macos_app.py                 # Apple Silicon
    python3 scripts/build_macos_app.py --arch x86_64   # Intel

Needs macOS 15+ on arm64, Xcode Command Line Tools 16.3+ and Blood on PATH.
Uses only the Python standard library and tools that ship with macOS. Blood has
no compiler for Intel Macs, so the Intel app is cross-compiled on Apple Silicon.

Output:
    dist/Blood Office.app
    dist/blood-office-macos-<arch>.zip

The app is signed ad hoc, which Apple Silicon requires to run it at all. It is
not signed with a Developer ID or notarised.
"""

from __future__ import annotations

import argparse
import platform
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
APP = DIST / "Blood Office.app"
ICON_SOURCE = ROOT / "assets" / "icon" / "blood-office.png"
BUNDLE_ID = "io.github.saboorsarem.blood-office"
MIN_MACOS = "15.0"
# The names that `uname -m` and `file` print, with the target Blood knows them by.
BLOOD_TARGETS = {"arm64": "macos-arm64", "x86_64": "macos-x64"}


def run(*command: str | Path) -> None:
    print("+", *command, flush=True)
    subprocess.run([str(part) for part in command], cwd=ROOT, check=True)


def package_version() -> str:
    manifest = (ROOT / "package.blood").read_text(encoding="utf-8")
    match = re.search(r'^\s*version:\s*"([^"]+)"', manifest, re.MULTILINE)
    if match is None:
        sys.exit("error: no version in package.blood")
    return match.group(1)


def build_icon(target: Path) -> None:
    # The source is 600 px wide, so the optional 1024 px entry is left out.
    with tempfile.TemporaryDirectory() as tmp:
        iconset = Path(tmp) / "blood-office.iconset"
        iconset.mkdir()
        for size, scale in ((16, 1), (16, 2), (32, 1), (32, 2), (128, 1), (128, 2), (256, 1), (256, 2), (512, 1)):
            suffix = "" if scale == 1 else "@2x"
            pixels = str(size * scale)
            subprocess.run(
                ["sips", "-z", pixels, pixels, str(ICON_SOURCE), "--out", str(iconset / f"icon_{size}x{size}{suffix}.png")],
                check=True,
                stdout=subprocess.DEVNULL,
            )
        run("iconutil", "-c", "icns", iconset, "-o", target)


def write_info_plist(target: Path, version: str) -> None:
    # No CFBundleDocumentTypes: Blood's ui shell does not receive Finder's
    # open-file events yet, so a double-clicked document would not load.
    info = {
        "CFBundleDevelopmentRegion": "en",
        "CFBundleDisplayName": "Blood Office",
        "CFBundleExecutable": "blood-office",
        "CFBundleIconFile": "blood-office",
        "CFBundleIdentifier": BUNDLE_ID,
        "CFBundleInfoDictionaryVersion": "6.0",
        "CFBundleName": "Blood Office",
        "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": version,
        "CFBundleVersion": version,
        "LSApplicationCategoryType": "public.app-category.productivity",
        "LSMinimumSystemVersion": MIN_MACOS,
        "NSHighResolutionCapable": True,
    }
    with target.open("wb") as handle:
        plistlib.dump(info, handle)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Blood Office.app for macOS.")
    parser.add_argument("--arch", choices=sorted(BLOOD_TARGETS), default="arm64", help="processor the app runs on")
    arch = parser.parse_args().arch
    archive = DIST / f"blood-office-macos-{arch}.zip"

    if platform.system() != "Darwin" or platform.machine() != "arm64":
        sys.exit("error: this script builds on macOS on Apple Silicon (arm64)")
    if shutil.which("blood") is None:
        sys.exit("error: blood is not on PATH")

    shutil.rmtree(APP, ignore_errors=True)
    archive.unlink(missing_ok=True)
    binaries = APP / "Contents" / "MacOS"
    resources = APP / "Contents" / "Resources"
    binaries.mkdir(parents=True)
    resources.mkdir()

    run("blood", "build", "office.main", "--target", BLOOD_TARGETS[arch], "-o", binaries / "blood-office")
    build_icon(resources / "blood-office.icns")
    write_info_plist(APP / "Contents" / "Info.plist", package_version())
    shutil.copy2(ROOT / "LICENSE", resources / "LICENSE")

    run("codesign", "--force", "--sign", "-", APP)
    run("codesign", "--verify", "--strict", APP)
    run("ditto", "-c", "-k", "--keepParent", APP, archive)
    print(f"built {APP.relative_to(ROOT)} and {archive.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
