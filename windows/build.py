"""Build the portable x64 executable using Python 3.12, npm and Go."""

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYTHON = "https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip"
DIGEST = "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3"


def dependencies(tmp, runtime):
    archive = tmp / "python.zip"
    urllib.request.urlretrieve(PYTHON, archive)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("Unexpected CPython archive")
    pip = [
        sys.executable,
        "-m",
        "pip",
        "install",
        "--platform",
        "win_amd64",
        "--python-version",
        "3.12",
        "--only-binary=:all:",
        "--no-deps",
        "--no-compile",
        "--target",
    ]
    pins = [
        line
        for line in (ROOT / "requirements.txt").read_text().splitlines()
        if "==" in line
        and not line.startswith(
            (
                "pywin32",
                "colorama",
                "uvloop",
                "pytest",
                "iniconfig",
                "pluggy",
                "pygments",
            )
        )
    ]
    subprocess.run([*pip, runtime, *pins, "colorama==0.4.6"], check=True)
    with zipfile.ZipFile(archive) as z:
        z.extractall(runtime)
    extra = tmp / "pywin"
    subprocess.run([*pip, extra, "pywin32==311"], check=True)
    for name in (
        "pywin32_system32/pywintypes312.dll",
        "win32/win32api.pyd",
        "win32/win32gui.pyd",
        "win32/win32job.pyd",
        "win32/lib/win32con.py",
        "win32/lib/pywintypes.py",
        "win32/_win32sysloader.pyd",
    ):
        shutil.copy(extra / name, runtime)
    for folder in extra.glob("*.dist-info"):
        shutil.copytree(folder, runtime / folder.name)


def bundle(tmp, runtime):
    for name in (
        "app.py",
        "telemetry.py",
        "LICENSE",
        "gamestate_integration_coach.cfg.example",
        "windows/desktop.py",
    ):
        shutil.copy(ROOT / name, runtime)
    shutil.copytree(ROOT / "ui/dist", runtime / "ui/dist", dirs_exist_ok=True)
    with zipfile.ZipFile(tmp / "runtime.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(runtime.rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts:
                z.write(f, f.relative_to(runtime))
    shutil.copy(ROOT / "windows/launcher.go", tmp)
    target = ROOT / "dist/DotaCoach.exe"
    target.parent.mkdir(exist_ok=True)
    subprocess.run(
        [
            "go",
            "build",
            "-trimpath",
            "-ldflags=-s -w -H=windowsgui",
            "-o",
            target,
            "launcher.go",
        ],
        cwd=tmp,
        env=dict(os.environ, GOOS="windows", GOARCH="amd64", CGO_ENABLED="0"),
        check=True,
    )
    print(target, hashlib.sha256(target.read_bytes()).hexdigest())


if __name__ == "__main__":
    npm = shutil.which("npm")
    for args in [["ci"], ["run", "build"]]:
        subprocess.run([npm, *args], cwd=ROOT / "ui", check=True)
    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory)
        dependencies(tmp, tmp / "win")
        bundle(tmp, tmp / "win")
