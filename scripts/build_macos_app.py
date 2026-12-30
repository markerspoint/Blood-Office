#!/usr/bin/env python3
"""Build "Blood Office.app" for macOS, for the kind of Mac it runs on.

Usage on Apple Silicon, with Blood on PATH:
    python3 scripts/build_macos_app.py

Usage on an Intel Mac, which Blood has no compiler for. Let Blood translate the
app on Linux or Apple Silicon first, then copy the folder over and finish it:
    blood build office.main --target macos-x64 --emit ir -o target/macos-x64-ir
    python3 scripts/build_macos_app.py --ir target/macos-x64-ir

Needs macOS 15+ and Xcode Command Line Tools 16.3+.
Uses only the Python standard library and tools that ship with macOS.

Output:
    dist/Blood Office.app
    dist/blood-office-macos-<arm64 or x86_64>.zip

The app is signed ad hoc, which Apple Silicon requires to run it at all. It is
not signed with a Developer ID or notarised.
"""

from __future__ import annotations

import argparse
import os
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
ARCH = platform.machine()
ARCHIVE = DIST / f"blood-office-macos-{ARCH}.zip"
ICON_SOURCE = ROOT / "assets" / "icon" / "blood-office.png"
BUNDLE_ID = "io.github.saboorsarem.blood-office"
MIN_MACOS = "15.0"
# The frameworks of package.blood and of Blood's ui and ui.desktop packages.
# `blood build` links them by itself, the script that comes with the IR does not.
FRAMEWORKS = (
    "AppKit", "Carbon", "CoreGraphics", "CoreText", "CoreVideo", "Foundation", "IOSurface", "ImageIO", "Metal",
    "QuartzCore", "Security", "UniformTypeIdentifiers", "UserNotifications",
)


def run(*command: str | Path) -> None:
    print("+", *command, flush=True)
    subprocess.run([str(part) for part in command], cwd=ROOT, check=True)


def package_version() -> str:
    manifest = (ROOT / "package.blood").read_text(encoding="utf-8")
    match = re.search(r'^\s*version:\s*"([^"]+)"', manifest, re.MULTILINE)
    if match is None:
        sys.exit("error: no version in package.blood")
    return match.group(1)


def build_from_ir(ir: Path, target: Path) -> None:
    # Blood's bootstrap.sh compiles the folder with nothing but $CC and names the result blood0.
    flags = " ".join(f"-framework {name}" for name in FRAMEWORKS)
    with tempfile.TemporaryDirectory() as tmp:
        cc = Path(tmp) / "cc"
        cc.write_text(f'#!/bin/sh\ncase " $* " in *" -c "*) exec clang "$@" ;; esac\nexec clang "$@" {flags}\n')
        cc.chmod(0o755)
        print("+ sh", ir / "bootstrap.sh", flush=True)
        subprocess.run(["sh", str(ir / "bootstrap.sh")], env={**os.environ, "CC": str(cc)}, check=True)
    shutil.copy2(ir / "blood0", target)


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
    parser.add_argument("--ir", type=Path, help="folder from `blood build --target macos-x64 --emit ir`, for Intel Macs")
    ir = parser.parse_args().ir
    if platform.system() != "Darwin":
        sys.exit("error: this script builds on macOS")
    if ARCH == "x86_64" and (ir is None or not (ir / "bootstrap.sh").is_file()):
        sys.exit("error: an Intel Mac needs --ir with the folder that Blood wrote on another machine, see --help")
    if ARCH == "arm64" and ir is not None:
        sys.exit("error: --ir is for Intel Macs")
    if ARCH == "arm64" and shutil.which("blood") is None:
        sys.exit("error: blood is not on PATH")

    shutil.rmtree(APP, ignore_errors=True)
    ARCHIVE.unlink(missing_ok=True)
    binaries = APP / "Contents" / "MacOS"
    resources = APP / "Contents" / "Resources"
    binaries.mkdir(parents=True)
    resources.mkdir()

    if ir is None:
        run("blood", "build", "office.main", "-o", binaries / "blood-office")
    else:
        build_from_ir(ir.resolve(), binaries / "blood-office")
    build_icon(resources / "blood-office.icns")
    write_info_plist(APP / "Contents" / "Info.plist", package_version())
    shutil.copy2(ROOT / "LICENSE", resources / "LICENSE")

    run("codesign", "--force", "--sign", "-", APP)
    run("codesign", "--verify", "--strict", APP)
    run("ditto", "-c", "-k", "--keepParent", APP, ARCHIVE)
    print(f"built {APP.relative_to(ROOT)} and {ARCHIVE.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
