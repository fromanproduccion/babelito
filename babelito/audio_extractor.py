"""Extracción de segmentos de audio sin requerir ffmpeg instalado en el sistema.

Utiliza PyAV (`av`), que incluye librerías FFmpeg precompiladas y viene junto con faster-whisper.
"""

from __future__ import annotations

import logging
import os
import re
from pathlib import Path
from typing import Optional
from urllib.parse import unquote, urlparse

import numpy as np

logger = logging.getLogger(__name__)

SAMPLE_RATE = 16000


def uri_to_local_path(uri: str) -> str:
    """Convierte una URI de VLC (ej. file:///C:/Videos/mi%20video.mkv) a una ruta usable.

    Si es una URL remota (http/https/rtsp), la devuelve sin modificar.
    """
    if not uri:
        return ""
    stripped = uri.strip()
    if stripped.startswith(("http://", "https://", "rtsp://", "rtmp://")):
        return stripped
    if stripped.startswith("file://"):
        parsed = urlparse(stripped)
        path = unquote(parsed.path)
        # En Windows file:///C:/foo produce "/C:/foo" -> quitar la barra inicial
        if re.match(r"^/[A-Za-z]:", path):
            path = path[1:]
        if parsed.netloc and parsed.netloc.lower() != "localhost":
            # Ruta UNC de red: //server/share/file
            path = f"//{parsed.netloc}{path}"
        return os.path.normpath(path)
    return stripped


class AudioExtractor:
    """Extrae bloques de audio PCM float32 mono a 16kHz desde cualquier archivo de video o stream."""

    def __init__(self, sample_rate: int = SAMPLE_RATE) -> None:
        self.sample_rate = sample_rate

    def get_duration(self, media_path: str) -> Optional[float]:
        """Obtiene la duración total del archivo multimedia en segundos, o None si es un stream."""
        import av

        resolved = uri_to_local_path(media_path)
        try:
            with av.open(resolved) as container:
                if container.duration is not None:
                    return float(container.duration) / float(av.time_base)
        except Exception as exc:
            logger.debug("No se pudo leer la duración de %s: %s", resolved, exc)
        return None

    def extract_chunk(
        self,
        media_path: str,
        start_sec: float,
        duration_sec: float,
    ) -> Optional[np.ndarray]:
        """Extrae [start_sec, start_sec + duration_sec] como array float32 mono a 16kHz.

        Devuelve None si ya no hay más audio a partir de `start_sec`.
        """
        import av

        resolved = uri_to_local_path(media_path)
        if not resolved:
            return None

        is_remote = resolved.startswith(("http://", "https://", "rtsp://", "rtmp://"))
        if not is_remote and not Path(resolved).exists():
            raise FileNotFoundError(f"Archivo no encontrado: {resolved}")

        start_sec = max(0.0, float(start_sec))
        end_sec = start_sec + float(duration_sec)
        target_samples = int(duration_sec * self.sample_rate)

        chunks: list[np.ndarray] = []
        total_samples = 0

        with av.open(resolved) as container:
            audio_streams = [s for s in container.streams if s.type == "audio"]
            if not audio_streams:
                raise ValueError(f"El archivo no contiene pistas de audio: {resolved}")
            audio_stream = audio_streams[0]

            if start_sec > 0.0 and not is_remote:
                seek_target = int(start_sec * av.time_base)
                try:
                    container.seek(seek_target, backward=True, any_frame=False)
                except av.AVError:
                    container.seek(0)

            resampler = av.AudioResampler(
                format="fltp",
                layout="mono",
                rate=self.sample_rate,
            )

            for frame in container.decode(audio_stream):
                frame_pts = frame.pts
                if frame_pts is not None and audio_stream.time_base is not None:
                    frame_time = float(frame_pts * audio_stream.time_base)
                else:
                    frame_time = start_sec + (total_samples / self.sample_rate)

                frame_duration = (
                    float(frame.samples) / float(frame.sample_rate)
                    if frame.sample_rate
                    else 0.0
                )

                # Saltar frames anteriores a start_sec tras un keyframe seek
                if frame_time + frame_duration < start_sec:
                    continue
                if frame_time >= end_sec:
                    break

                resampled_frames = resampler.resample(frame)
                if not isinstance(resampled_frames, list):
                    resampled_frames = [resampled_frames]

                for rframe in resampled_frames:
                    if rframe is None:
                        continue
                    arr = rframe.to_ndarray()
                    if arr.ndim == 2:
                        arr = arr[0]
                    arr = np.asarray(arr, dtype=np.float32)

                    # Recortar la parte previa a start_sec si este frame cruza la frontera
                    if frame_time < start_sec and total_samples == 0:
                        skip = int((start_sec - frame_time) * self.sample_rate)
                        if skip < len(arr):
                            arr = arr[skip:]
                        else:
                            continue

                    chunks.append(arr)
                    total_samples += len(arr)

                if total_samples >= target_samples:
                    break

            # Vaciar el buffer del resampler
            for rframe in resampler.resample(None):
                if rframe is None:
                    continue
                arr = rframe.to_ndarray()
                if arr.ndim == 2:
                    arr = arr[0]
                chunks.append(np.asarray(arr, dtype=np.float32))
                total_samples += len(arr)

        if not chunks or total_samples == 0:
            return None

        audio = np.concatenate(chunks)
        if len(audio) > target_samples:
            audio = audio[:target_samples]
        return audio
