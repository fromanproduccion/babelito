"""Generación y guardado incremental de archivos de subtítulos .srt."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List

from babelito.audio_extractor import uri_to_local_path


@dataclass
class SubtitleCue:
    """Un subtítulo individual con marca de tiempo inicio/fin y texto traducido."""

    start: float
    end: float
    text_es: str
    text_original: str = ""
    language: str = "auto"


def format_srt_timestamp(seconds: float) -> str:
    """Convierte segundos en formato SRT `HH:MM:SS,mmm`."""
    safe = max(0.0, float(seconds))
    total_ms = int(round(safe * 1000))
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def build_srt_path(media_uri: str) -> Path:
    """Genera la ruta `<video>.es.babelito.srt` junto al video local (o en carpeta actual si es URL)."""
    resolved = uri_to_local_path(media_uri)
    if resolved.startswith(("http://", "https://", "rtsp://", "rtmp://")):
        return Path.cwd() / "stream.es.babelito.srt"
    media_path = Path(resolved)
    return media_path.with_suffix(".es.babelito.srt")


def render_srt(cues: Iterable[SubtitleCue], bilingual: bool = False) -> str:
    """Renderiza una lista de SubtitleCue en contenido SRT válido."""
    sorted_cues: List[SubtitleCue] = sorted(cues, key=lambda c: (c.start, c.end))
    blocks: List[str] = []
    for idx, cue in enumerate(sorted_cues, start=1):
        start_ts = format_srt_timestamp(cue.start)
        end_ts = format_srt_timestamp(max(cue.end, cue.start + 0.5))
        if bilingual and cue.text_original and cue.text_original.strip() != cue.text_es.strip():
            body = f"{cue.text_es}\n{cue.text_original}"
        else:
            body = cue.text_es
        blocks.append(f"{idx}\n{start_ts} --> {end_ts}\n{body}\n")
    return "\n".join(blocks)


def write_srt_atomic(path: Path, cues: Iterable[SubtitleCue], bilingual: bool = False) -> Path:
    """Escribe el archivo .srt de forma atómica en UTF-8."""
    content = render_srt(cues, bilingual=bilingual)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(content, encoding="utf-8")
    os.replace(tmp_path, path)
    return path
