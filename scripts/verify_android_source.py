#!/usr/bin/env python3
"""Validate the Python mirror and Android packaging inputs before an APK build."""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ANDROID_PY = ROOT / "android/app/src/main/python"
MIRRORED_MODULES = (
    "config", "core", "database", "intelligence", "memory", "music", "remote", "tools", "voice"
)


def fail(message: str) -> None:
    print(f"FAIL: {message}", file=sys.stderr)
    raise SystemExit(1)


def verify_python_mirror() -> int:
    checked = 0
    for module in MIRRORED_MODULES:
        source_root = ROOT / module
        embedded_root = ANDROID_PY / module
        source_files = {
            path.relative_to(source_root)
            for path in source_root.rglob("*")
            if path.is_file() and path.suffix in {".py", ".txt"}
            and "__pycache__" not in path.parts
            and not (module == "music" and path.name == "android_backend.py")
        }
        embedded_files = {
            path.relative_to(embedded_root)
            for path in embedded_root.rglob("*")
            if path.is_file() and path.suffix in {".py", ".txt"}
            and "__pycache__" not in path.parts
            and not (module == "music" and path.name == "android_backend.py")
        }
        if source_files != embedded_files:
            missing = sorted(str(item) for item in source_files - embedded_files)
            extra = sorted(str(item) for item in embedded_files - source_files)
            fail(f"Python mirror file set differs for {module}; missing={missing}, extra={extra}")
        for relative in sorted(source_files):
            if (source_root / relative).read_bytes() != (embedded_root / relative).read_bytes():
                fail(f"Python mirror content differs: {module}/{relative}")
            checked += 1

    if (ROOT / "android_bridge.py").read_bytes() != (ANDROID_PY / "android_bridge.py").read_bytes():
        fail("Root and embedded android_bridge.py differ")
    checked += 1
    if not (ANDROID_PY / "music/android_backend.py").is_file():
        fail("Android-specific music backend is missing")
    return checked


def verify_packaging_clean() -> None:
    caches = [path for path in ANDROID_PY.rglob("__pycache__") if path.is_dir()]
    bytecode = list(ANDROID_PY.rglob("*.pyc"))
    if caches or bytecode:
        fail(
            "Android Python source contains host bytecode/cache files: "
            f"{len(caches)} __pycache__ directories, {len(bytecode)} .pyc files"
        )


def verify_android_config() -> None:
    build = (ROOT / "android/app/build.gradle.kts").read_text(encoding="utf-8")
    compile_match = re.search(r"\bcompileSdk\s*=\s*(\d+)", build)
    target_match = re.search(r"\btargetSdk\s*=\s*(\d+)", build)
    if not compile_match or int(compile_match.group(1)) < 36:
        fail("compileSdk must be at least 36")
    if not target_match or int(target_match.group(1)) < 36:
        fail("targetSdk must be at least 36 for current Google Play submission requirements")
    if 'version = "3.12"' not in build:
        fail("Chaquopy Python runtime must remain pinned to 3.12")
    if '"arm64-v8a"' not in build:
        fail("arm64-v8a ABI is required for supported Android phones")


def main() -> int:
    checked = verify_python_mirror()
    verify_packaging_clean()
    verify_android_config()
    print(f"Android release source validation passed: {checked} mirrored Python files, clean package, SDK configuration OK.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
