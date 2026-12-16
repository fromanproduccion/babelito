"""Instalador multiplataforma de la extensión Lua de Babelito para VLC Player."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path


def get_vlc_extensions_dir() -> Path:
    """Devuelve la carpeta de extensiones Lua de VLC según el sistema operativo."""
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        base = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
        return base / "vlc" / "lua" / "extensions"
    if sys.platform == "darwin":
        return (
            Path.home()
            / "Library"
            / "Application Support"
            / "org.videolan.vlc"
            / "lua"
            / "extensions"
        )
    return Path.home() / ".local" / "share" / "vlc" / "lua" / "extensions"


def find_lua_source() -> Path:
    """Localiza el archivo `babelito.lua` dentro del repositorio o del bundle PyInstaller."""
    candidates = []
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidates.append(Path(meipass) / "vlc_extension" / "babelito.lua")
        candidates.append(Path(sys.executable).resolve().parent / "vlc_extension" / "babelito.lua")

    repo_root = Path(__file__).resolve().parent.parent
    candidates.append(repo_root / "vlc_extension" / "babelito.lua")

    for candidate in candidates:
        if candidate.exists():
            return candidate
    raise FileNotFoundError(f"No se encontró babelito.lua en: {candidates}")


def install_vlc_extension(target_dir: Path | None = None) -> Path:
    """Copia `babelito.lua` a la carpeta de extensiones de VLC y devuelve la ruta destino."""
    src = find_lua_source()
    dest_dir = target_dir or get_vlc_extensions_dir()
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / "babelito.lua"
    shutil.copy2(src, dest)
    return dest
