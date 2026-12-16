"""Motor de reconocimiento de voz (ASR) basado en faster-whisper."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import List, Optional, Tuple

import numpy as np

from babelito.config import DEFAULT_MODEL, SUPPORTED_LANGUAGES

logger = logging.getLogger(__name__)


@dataclass
class TranscriptSegment:
    """Segmento transcrito con marcas de tiempo absolutas en segundos."""

    start: float
    end: float
    text: str
    language: str


class WhisperTranscriber:
    """Envuelve faster-whisper con carga diferida y detección automática de GPU/CPU."""

    def __init__(
        self,
        model_size: str = DEFAULT_MODEL,
        device: str = "auto",
        compute_type: str = "auto",
    ) -> None:
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self._model = None

    def _resolve_device_and_compute(self) -> Tuple[str, str]:
        device = self.device
        compute_type = self.compute_type

        if device == "auto":
            try:
                import ctranslate2

                if ctranslate2.get_cuda_device_count() > 0:
                    device = "cuda"
                else:
                    device = "cpu"
            except Exception:
                device = "cpu"

        if compute_type == "auto":
            compute_type = "float16" if device == "cuda" else "int8"

        return device, compute_type

    def ensure_loaded(self) -> None:
        """Carga el modelo faster-whisper si aún no está en memoria."""
        if self._model is not None:
            return
        from faster_whisper import WhisperModel

        device, compute_type = self._resolve_device_and_compute()
        logger.info(
            "Cargando modelo Whisper '%s' en %s (%s)...",
            self.model_size,
            device,
            compute_type,
        )
        self._model = WhisperModel(
            self.model_size,
            device=device,
            compute_type=compute_type,
        )
        logger.info("Modelo Whisper '%s' listo.", self.model_size)

    def reload_model(self, model_size: str) -> None:
        """Cambia el tamaño de modelo si es diferente al actual."""
        if model_size and model_size != self.model_size:
            self.model_size = model_size
            self._model = None

    def transcribe_chunk(
        self,
        audio: np.ndarray,
        offset_sec: float = 0.0,
        language: Optional[str] = "auto",
    ) -> Tuple[List[TranscriptSegment], str]:
        """Transcribe un bloque de audio float32 a 16kHz y devuelve segmentos + idioma detectado."""
        self.ensure_loaded()
        assert self._model is not None

        lang_arg: Optional[str] = None
        if language and language != "auto" and language in SUPPORTED_LANGUAGES:
            lang_arg = language

        segments_iter, info = self._model.transcribe(
            audio,
            language=lang_arg,
            task="transcribe",
            beam_size=1,
            best_of=1,
            vad_filter=True,
            vad_parameters={
                "min_silence_duration_ms": 400,
                "speech_pad_ms": 200,
            },
            condition_on_previous_text=False,
        )

        detected_lang = getattr(info, "language", None) or lang_arg or "auto"
        results: List[TranscriptSegment] = []

        for seg in segments_iter:
            text = (seg.text or "").strip()
            if not text:
                continue
            results.append(
                TranscriptSegment(
                    start=offset_sec + float(seg.start),
                    end=offset_sec + float(seg.end),
                    text=text,
                    language=detected_lang,
                )
            )

        return results, detected_lang
