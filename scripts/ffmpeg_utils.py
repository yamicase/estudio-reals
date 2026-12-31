"""Utilidades para localizar FFmpeg y FFprobe en Windows/Linux/macOS."""

from __future__ import annotations

import os
import shutil
from pathlib import Path


def _find_winget_ffmpeg_bin() -> Path | None:
    local_app_data = os.environ.get("LOCALAPPDATA")
    if not local_app_data:
        return None
    packages_dir = Path(local_app_data) / "Microsoft" / "WinGet" / "Packages"
    if not packages_dir.exists():
        return None
    for pkg in packages_dir.glob("Gyan.FFmpeg*"):
        for exe in pkg.rglob("ffmpeg.exe"):
            return exe.parent
    return None


def find_ffmpeg_bin_dir() -> Path | None:
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        return Path(ffmpeg).parent
    return _find_winget_ffmpeg_bin()


def get_ffmpeg_path() -> str:
    env_path = os.environ.get("HYPERFRAMES_FFMPEG_PATH")
    if env_path and Path(env_path).exists():
        return env_path
    found = shutil.which("ffmpeg")
    if found:
        return found
    bin_dir = _find_winget_ffmpeg_bin()
    if bin_dir and (bin_dir / "ffmpeg.exe").exists():
        return str(bin_dir / "ffmpeg.exe")
    raise FileNotFoundError(
        "No se encontró ffmpeg. Instálalo con: winget install --id Gyan.FFmpeg -e"
    )


def get_ffprobe_path() -> str:
    env_path = os.environ.get("HYPERFRAMES_FFPROBE_PATH")
    if env_path and Path(env_path).exists():
        return env_path
    found = shutil.which("ffprobe")
    if found:
        return found
    bin_dir = _find_winget_ffmpeg_bin()
    if bin_dir and (bin_dir / "ffprobe.exe").exists():
        return str(bin_dir / "ffprobe.exe")
    raise FileNotFoundError(
        "No se encontró ffprobe. Instálalo con: winget install --id Gyan.FFmpeg -e"
    )


def build_env_with_ffmpeg() -> dict[str, str]:
    env = os.environ.copy()
    ffmpeg_path = get_ffmpeg_path()
    ffprobe_path = get_ffprobe_path()
    bin_dir = str(Path(ffmpeg_path).parent)
    if bin_dir not in env.get("PATH", ""):
        env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["HYPERFRAMES_FFMPEG_PATH"] = ffmpeg_path
    env["HYPERFRAMES_FFPROBE_PATH"] = ffprobe_path
    return env
