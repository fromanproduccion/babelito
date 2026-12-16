"""Orquestador en tiempo real de Babelito.

Gestiona la reproducción sincronizada con VLC, procesa audio por adelantado (lookahead)
para eliminar demoras, mantiene el buffer de subtítulos traducidos al español y escribe
el archivo `.srt` de forma incremental.
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List, Optional

from babelito.audio_extractor import AudioExtractor, uri_to_local_path
from babelito.config import BabelitoConfig, SUPPORTED_LANGUAGES
from babelito.srt_writer import SubtitleCue, build_srt_path, write_srt_atomic
from babelito.transcriber import WhisperTranscriber
from babelito.translator import SpanishTranslator

logger = logging.getLogger(__name__)


@dataclass
class EngineStatus:
    """Estado actual visible para VLC Lua y el overlay."""

    running: bool
    paused: bool
    media_uri: str
    media_name: str
    source_language: str
    detected_language: str
    model_size: str
    current_time: float
    buffered_until: float
    cues_count: int
    current_subtitle_es: str
    current_subtitle_original: str
    srt_path: Optional[str]
    status_message: str
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, object]:
        return asdict(self)


class BabelitoEngine:
    """Motor en tiempo real para transcribir y traducir videos de VLC al español."""

    def __init__(
        self,
        config: Optional[BabelitoConfig] = None,
        extractor: Optional[AudioExtractor] = None,
        transcriber: Optional[WhisperTranscriber] = None,
        translator: Optional[SpanishTranslator] = None,
    ) -> None:
        self.config = config or BabelitoConfig()
        self.extractor = extractor or AudioExtractor()
        self.transcriber = transcriber or WhisperTranscriber(
            model_size=self.config.model_size,
            device=self.config.device,
            compute_type=self.config.compute_type,
        )
        self.translator = translator or SpanishTranslator(
            target_language=self.config.target_language
        )

        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()
        self._worker: Optional[threading.Thread] = None

        self._running = False
        self._paused = False
        self._media_uri = ""
        self._media_name = ""
        self._source_language = self.config.source_language
        self._detected_language = ""
        self._save_srt = self.config.save_srt
        self._srt_path: Optional[Path] = None

        # Reloj de reproducción sincronizado con VLC
        self._anchor_media_time: float = 0.0
        self._anchor_wall_time: float = time.monotonic()

        # Cursor de procesamiento lookahead
        self._next_chunk_start: float = 0.0
        self._media_duration: Optional[float] = None
        self._processed_ranges: List[tuple[float, float]] = []
        self._cues: List[SubtitleCue] = []

        self._status_message = "Listo. Abrí un video en VLC y activá Babelito."
        self._error: Optional[str] = None

    def get_current_time(self) -> float:
        """Devuelve el segundo estimado actual de reproducción en VLC."""
        with self._lock:
            if not self._running or self._paused:
                return self._anchor_media_time
            elapsed = max(0.0, time.monotonic() - self._anchor_wall_time)
            return self._anchor_media_time + elapsed

    def start_session(
        self,
        media_uri: str,
        time_sec: float = 0.0,
        language: str = "auto",
        model_size: Optional[str] = None,
        paused: bool = False,
        save_srt: Optional[bool] = None,
    ) -> EngineStatus:
        """Inicia una sesión de subtitulado en tiempo real para el archivo o stream indicado."""
        resolved = uri_to_local_path(media_uri)
        if not resolved:
            raise ValueError("No se recibió la ruta del video desde VLC.")

        norm_lang = self.config.normalize_language(language)
        with self._lock:
            same_media = self._running and self._media_uri == resolved and self._source_language == norm_lang
            if same_media and (not model_size or model_size == self.transcriber.model_size):
                self._sync_unlocked(time_sec=time_sec, paused=paused)
                return self.get_status()

        # Detener sesión anterior si existía
        self.stop_session()

        with self._lock:
            if model_size:
                self.transcriber.reload_model(model_size)
                self.config.model_size = model_size

            self._media_uri = resolved
            self._media_name = Path(resolved).name if not resolved.startswith("http") else resolved
            self._source_language = norm_lang
            self._detected_language = "" if norm_lang == "auto" else norm_lang
            self._save_srt = self.config.save_srt if save_srt is None else bool(save_srt)
            self._srt_path = build_srt_path(resolved) if self._save_srt else None

            self._anchor_media_time = max(0.0, float(time_sec))
            self._anchor_wall_time = time.monotonic()
            self._paused = bool(paused)

            self._next_chunk_start = max(0.0, self._anchor_media_time - 0.5)
            self._media_duration = self.extractor.get_duration(resolved)
            self._processed_ranges = []
            self._cues = []
            self._error = None
            self._running = True
            self._status_message = "Cargando modelo y analizando audio..."

            self._stop_event.clear()
            self._wake_event.set()
            self._worker = threading.Thread(
                target=self._worker_loop,
                name="babelito-worker",
                daemon=True,
            )
            self._worker.start()

        return self.get_status()

    def sync(self, time_sec: Optional[float] = None, paused: Optional[bool] = None) -> EngineStatus:
        """Sincroniza el reloj interno con la posición actual de VLC (seek, pausa o reanudar)."""
        with self._lock:
            self._sync_unlocked(time_sec=time_sec, paused=paused)
        return self.get_status()

    def nudge_time(self, delta_sec: float) -> EngineStatus:
        """Ajusta manualmente el tiempo de sincronización (útil desde el overlay)."""
        with self._lock:
            if self._running:
                new_time = max(0.0, self.get_current_time() + float(delta_sec))
                self._sync_unlocked(time_sec=new_time, paused=self._paused)
        return self.get_status()

    def _sync_unlocked(self, time_sec: Optional[float] = None, paused: Optional[bool] = None) -> None:
        if not self._running:
            return
        now = time.monotonic()
        current = self.get_current_time()

        if time_sec is not None:
            target = max(0.0, float(time_sec))
            jump = abs(target - current)
            self._anchor_media_time = target
            self._anchor_wall_time = now
            # Si el usuario adelantó o retrocedió a una zona no procesada, mover el cursor ahí
            if jump > 2.5 and not self._is_time_processed(target):
                self._next_chunk_start = max(0.0, target - 0.5)
                self._status_message = f"Sincronizando en {int(target)}s..."
                self._wake_event.set()
        else:
            self._anchor_media_time = current
            self._anchor_wall_time = now

        if paused is not None:
            self._paused = bool(paused)
            if not self._paused:
                self._wake_event.set()

    def stop_session(self) -> EngineStatus:
        """Detiene el procesamiento actual y guarda el archivo .srt si corresponde."""
        worker: Optional[threading.Thread] = None
        with self._lock:
            self._stop_event.set()
            self._wake_event.set()
            worker = self._worker
            self._running = False
            self._paused = False
            self._status_message = "Detenido."

        if worker is not None and worker.is_alive() and worker is not threading.current_thread():
            worker.join(timeout=3.0)

        with self._lock:
            self._worker = None
            if self._save_srt and self._srt_path and self._cues:
                try:
                    write_srt_atomic(self._srt_path, self._cues, bilingual=self.config.bilingual)
                except Exception as exc:
                    logger.warning("No se pudo guardar .srt al detener: %s", exc)

        return self.get_status()

    def get_active_cue(self, at_time: Optional[float] = None) -> Optional[SubtitleCue]:
        """Devuelve el subtítulo activo para el segundo `at_time`."""
        t = self.get_current_time() if at_time is None else float(at_time)
        with self._lock:
            for cue in reversed(self._cues):
                if cue.start - 0.15 <= t <= cue.end + 0.35:
                    return cue
        return None

    def get_status(self) -> EngineStatus:
        """Construye un snapshot completo del estado actual del motor."""
        t = self.get_current_time()
        with self._lock:
            cue = self.get_active_cue(t)
            buffered_until = max((end for _, end in self._processed_ranges), default=0.0)
            return EngineStatus(
                running=self._running,
                paused=self._paused,
                media_uri=self._media_uri,
                media_name=self._media_name,
                source_language=self._source_language,
                detected_language=self._detected_language,
                model_size=self.transcriber.model_size,
                current_time=round(t, 2),
                buffered_until=round(buffered_until, 2),
                cues_count=len(self._cues),
                current_subtitle_es=cue.text_es if cue else "",
                current_subtitle_original=cue.text_original if cue else "",
                srt_path=str(self._srt_path) if self._srt_path else None,
                status_message=self._status_message,
                error=self._error,
            )

    def _is_time_processed(self, t: float) -> bool:
        return any(start <= t <= end for start, end in self._processed_ranges)

    def _worker_loop(self) -> None:
        try:
            self.transcriber.ensure_loaded()
        except Exception as exc:
            logger.exception("Error cargando el modelo Whisper")
            with self._lock:
                self._error = f"Error al cargar Whisper: {exc}"
                self._status_message = self._error
                self._running = False
            return

        with self._lock:
            lang_label = SUPPORTED_LANGUAGES.get(self._source_language, self._source_language)
            self._status_message = f"Subtitulando ({lang_label} -> Español)..."

        chunk_dur = self.config.chunk_duration_sec
        lookahead = self.config.lookahead_sec

        while not self._stop_event.is_set():
            with self._lock:
                if not self._running:
                    break
                media_uri = self._media_uri
                source_lang = self._source_language
                chunk_start = self._next_chunk_start
                duration = self._media_duration
                current_t = self.get_current_time()

            # Si ya procesamos suficiente por adelantado, esperar un poco
            if chunk_start > current_t + lookahead:
                self._wake_event.wait(timeout=0.5)
                self._wake_event.clear()
                continue

            if duration is not None and chunk_start >= duration:
                with self._lock:
                    self._status_message = "Video completamente subtitulado."
                self._wake_event.wait(timeout=1.0)
                self._wake_event.clear()
                continue

            # Si este rango ya fue procesado (por ejemplo tras un seek hacia atrás), avanzar
            with self._lock:
                if self._is_time_processed(chunk_start + 0.5):
                    self._next_chunk_start = chunk_start + chunk_dur
                    continue

            try:
                audio = self.extractor.extract_chunk(media_uri, chunk_start, chunk_dur)
            except Exception as exc:
                logger.exception("Error extrayendo audio en %.2fs", chunk_start)
                with self._lock:
                    self._error = f"Error de audio: {exc}"
                    self._status_message = self._error
                time.sleep(1.0)
                continue

            if audio is None or len(audio) == 0:
                with self._lock:
                    self._status_message = "Fin del audio alcanzado."
                self._wake_event.wait(timeout=1.0)
                self._wake_event.clear()
                continue

            try:
                segments, detected_lang = self.transcriber.transcribe_chunk(
                    audio,
                    offset_sec=chunk_start,
                    language=source_lang,
                )
            except Exception as exc:
                logger.exception("Error transcribiendo bloque en %.2fs", chunk_start)
                with self._lock:
                    self._error = f"Error de transcripción: {exc}"
                    self._status_message = self._error
                time.sleep(1.0)
                continue

            new_cues: List[SubtitleCue] = []
            for seg in segments:
                if self._stop_event.is_set():
                    break
                translated = self.translator.translate(seg.text, source_lang=seg.language)
                new_cues.append(
                    SubtitleCue(
                        start=seg.start,
                        end=seg.end,
                        text_es=translated,
                        text_original=seg.text,
                        language=seg.language,
                    )
                )

            with self._lock:
                if detected_lang:
                    self._detected_language = detected_lang
                self._processed_ranges.append((chunk_start, chunk_start + chunk_dur))
                # Solo avanzar el cursor si no hubo un seek mientras procesábamos
                if abs(self._next_chunk_start - chunk_start) < 0.01:
                    self._next_chunk_start = chunk_start + chunk_dur

                if new_cues:
                    self._merge_cues_unlocked(new_cues)
                    if self._save_srt and self._srt_path:
                        try:
                            write_srt_atomic(
                                self._srt_path,
                                self._cues,
                                bilingual=self.config.bilingual,
                            )
                        except Exception as exc:
                            logger.warning("Error guardando .srt: %s", exc)

                lang_name = SUPPORTED_LANGUAGES.get(
                    self._detected_language, self._detected_language or "Auto"
                )
                self._status_message = f"Activo: {lang_name} → Español"

    def _merge_cues_unlocked(self, new_cues: List[SubtitleCue]) -> None:
        """Agrega nuevos subtítulos evitando duplicados exactos por solapamiento."""
        for cue in new_cues:
            duplicate = any(
                abs(existing.start - cue.start) < 0.4 and existing.text_es == cue.text_es
                for existing in self._cues
            )
            if not duplicate:
                self._cues.append(cue)
        self._cues.sort(key=lambda c: (c.start, c.end))
