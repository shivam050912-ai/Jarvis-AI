#!/usr/bin/env python3
"""Check JARVIS Android source contracts and, optionally, build-tool readiness."""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ANDROID = ROOT / "android"
APP_BUILD = ANDROID / "app/build.gradle.kts"
ROOT_BUILD = ANDROID / "build.gradle.kts"
WORKFLOW = ROOT / ".github/workflows/android-apk.yml"


def version_tuple(value: str) -> tuple[int, ...]:
    parts = re.findall(r"\d+", value)
    return tuple(int(item) for item in parts[:3])


def run_version(command: list[str], pattern: str) -> tuple[tuple[int, ...] | None, str]:
    try:
        result = subprocess.run(
            command, cwd=ROOT, text=True, capture_output=True, timeout=15, check=False
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return None, str(error)
    output = result.stdout + "\n" + result.stderr
    match = re.search(pattern, output, re.IGNORECASE)
    if result.returncode != 0 or not match:
        return None, output.strip() or f"command exited with {result.returncode}"
    return version_tuple(match.group(1)), match.group(1)


def source_contract_errors() -> list[str]:
    errors: list[str] = []
    try:
        app = APP_BUILD.read_text(encoding="utf-8")
        root = ROOT_BUILD.read_text(encoding="utf-8")
        workflow = WORKFLOW.read_text(encoding="utf-8")
    except OSError as error:
        return [f"Project build files are missing: {error}"]

    checks = (
        (r"\bcompileSdk\s*=\s*36\b", app, "compileSdk 36"),
        (r"\btargetSdk\s*=\s*36\b", app, "targetSdk 36"),
        (r'\bminSdk\s*=\s*24\b', app, "minSdk 24"),
        (r'version\s*=\s*"3\.12"', app, "Chaquopy Python 3.12"),
        (r'com\.android\.application"\)\s*version\s*"8\.13\.\d+"', root, "AGP 8.13.x"),
        (r'org\.jetbrains\.kotlin\.android"\)\s*version\s*"2\.3\.10"', root, "Kotlin Gradle Plugin 2.3.10"),
        (r'com\.chaquo\.python"\)\s*version\s*"17\.2\.0"', root, "Chaquopy Gradle plugin 17.2.0"),
        (r"gradle-version:\s*'8\.13'", workflow, "Gradle 8.13 CI pin"),
        (r"python scripts/verify_android_source\.py", workflow, "source mirror validation in CI"),
        (r"python scripts/verify_android_release\.py --require-toolchain", workflow, "strict toolchain gate in CI"),
        (r"assembleDebug", workflow, "debug APK build in CI"),
        (r"zipalign", workflow, "APK alignment verification in CI"),
        (r"apksigner\" verify", workflow, "APK signature verification in CI"),
        (r"actions/upload-artifact@v4", workflow, "APK artifact upload in CI"),
    )
    for pattern, content, label in checks:
        if not re.search(pattern, content):
            errors.append(f"Missing required build contract: {label}")

    if not (ANDROID / "app/src/main/AndroidManifest.xml").is_file():
        errors.append("AndroidManifest.xml is missing")
    if not (ANDROID / "app/src/main/java/com/jarvis/app/MainActivity.kt").is_file():
        errors.append("MainActivity.kt is missing")
    if not (ROOT / "scripts/verify_android_source.py").is_file():
        errors.append("Python mirror validator is missing")
    return errors


def sdk_directory() -> Path | None:
    candidates = [os.environ.get("ANDROID_HOME"), os.environ.get("ANDROID_SDK_ROOT")]
    local_properties = ANDROID / "local.properties"
    if local_properties.is_file():
        for line in local_properties.read_text(encoding="utf-8").splitlines():
            if line.startswith("sdk.dir="):
                candidates.append(line.partition("=")[2].strip().replace("\\\\", "\\"))
    for candidate in candidates:
        if candidate:
            path = Path(candidate).expanduser()
            if path.is_dir():
                return path
    return None


def toolchain_blockers() -> list[str]:
    blockers: list[str] = []

    java = shutil.which("java")
    if not java:
        blockers.append("Java 17+ is not on PATH")
    else:
        version, detail = run_version([java, "-version"], r'version\s+"([0-9]+(?:\.[0-9]+)*)"')
        if version is None or version < (17,):
            blockers.append(f"Java 17+ required; detected {detail}")

    gradle = shutil.which("gradle")
    if not gradle:
        blockers.append("Gradle 8.13.x is not on PATH")
    else:
        version, detail = run_version([gradle, "--version"], r"Gradle\s+([0-9]+(?:\.[0-9]+)*)")
        if version is None or version < (8, 13) or version >= (8, 14):
            blockers.append(f"Gradle 8.13.x required for the pinned Android build; detected {detail}")

    sdk = sdk_directory()
    if sdk is None:
        blockers.append("Android SDK directory is not configured (ANDROID_HOME/ANDROID_SDK_ROOT)")
    else:
        required = (
            (sdk / "platforms/android-36/android.jar", "Android SDK Platform 36"),
            (sdk / "build-tools/36.0.0/zipalign", "Android Build Tools 36.0.0 zipalign"),
            (sdk / "build-tools/36.0.0/apksigner", "Android Build Tools 36.0.0 apksigner"),
            (sdk / "platform-tools/adb", "Android platform-tools adb"),
        )
        for path, label in required:
            if not path.is_file():
                blockers.append(f"{label} is missing: {path}")
    return blockers


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--require-toolchain", action="store_true",
        help="fail unless Java, Gradle and Android SDK build components are installed",
    )
    args = parser.parse_args()

    errors = source_contract_errors()
    if errors:
        for error in errors:
            print(f"FAIL: {error}", file=sys.stderr)
        return 1

    validator = subprocess.run(
        [sys.executable, str(ROOT / "scripts/verify_android_source.py")],
        cwd=ROOT, text=True, capture_output=True, check=False,
    )
    if validator.returncode != 0:
        print(validator.stdout, end="")
        print(validator.stderr, end="", file=sys.stderr)
        return validator.returncode
    print(validator.stdout.strip())

    blockers = toolchain_blockers()
    if blockers:
        print("BUILD TOOLCHAIN: NOT READY")
        for blocker in blockers:
            print(f"  - {blocker}")
        if args.require_toolchain:
            return 2
    else:
        print("BUILD TOOLCHAIN: READY (Java, Gradle, Android 36 SDK and build-tools verified)")

    if not blockers:
        print("ANDROID RELEASE PREFLIGHT: PASS")
    elif args.require_toolchain:
        print("ANDROID RELEASE PREFLIGHT: FAIL", file=sys.stderr)
    else:
        print("ANDROID RELEASE PREFLIGHT: SOURCE PASS; APK BUILD BLOCKED BY MISSING LOCAL TOOLCHAIN")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
