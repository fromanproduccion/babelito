"""Pruebas de integración del motor BabelitoEngine y el servidor HTTP."""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np

from babelito.config import BabelitoConfig
from babelito.engine import BabelitoEngine
from babelito.server import BabelitoServer
from babelito.transcriber import TranscriptSegment
from babelito.translator import SpanishTranslator


class FakeExtractor:
    def get_duration(self, _media_path: str) -> Optional[float]:
        return 12.0

    def extract_chunk(self, _media_path: str, start_sec: float, duration_sec: float) -> Optional[np.ndarray]:
        if start_sec >= 12.0:
            return None
        return np.zeros(int(duration_sec * 16000), dtype=np.float32)


class FakeTranscriber:
    model_size = "small"

    def ensure_loaded(self) -> None:
        return None

    def reload_model(self, model_size: str) -> None:
        self.model_size = model_size

    def transcribe_chunk(
        self,
        _audio: np.ndarray,
        offset_sec: float = 0.0,
        language: Optional[str] = "auto",
    ) -> Tuple[List[TranscriptSegment], str]:
        lang = "ja" if language in (None, "auto") else language
        return [
            TranscriptSegment(
                start=offset_sec + 0.2,
                end=offset_sec + 3.5,
                text="こんにちは",
                language=lang,
            )
        ], lang


def test_engine_and_http_server_end_to_end(tmp_path: Path):
    fake_video = tmp_path / "anime.mkv"
    fake_video.write_bytes(b"")

    translator = SpanishTranslator(backend_fn=lambda text, src, _tgt: f"Hola ({src})")
    cfg = BabelitoConfig(chunk_duration_sec=4.0, lookahead_sec=8.0, save_srt=True)
    engine = BabelitoEngine(
        config=cfg,
        extractor=FakeExtractor(),
        transcriber=FakeTranscriber(),
        translator=translator,
    )
    server = BabelitoServer(engine=engine, host="127.0.0.1", port=0)
    server.start()
    base = f"http://127.0.0.1:{server.port}"

    try:
        # 1. Health check
        with urllib.request.urlopen(f"{base}/api/health") as resp:
            health = json.loads(resp.read().decode("utf-8"))
            assert health["ok"] is True
            assert "ja" in health["languages"]

        # 2. Start session (form-urlencoded, tal como lo envía VLC Lua)
        form = urllib.parse.urlencode(
            {
                "uri": fake_video.as_uri(),
                "time_sec": "0.5",
                "language": "ja",
                "model": "small",
                "paused": "0",
                "save_srt": "1",
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            f"{base}/api/start",
            data=form,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        with urllib.request.urlopen(req) as resp:
            started = json.loads(resp.read().decode("utf-8"))
            assert started["running"] is True

        # Esperar brevemente a que el worker procese el primer bloque
        deadline = time.time() + 3.0
        subtitle = ""
        while time.time() < deadline:
            with urllib.request.urlopen(f"{base}/api/subtitle?format=text") as resp:
                subtitle = resp.read().decode("utf-8")
            if subtitle:
                break
            time.sleep(0.05)

        assert subtitle == "Hola (ja)"

        # 3. Stop session y verificar .srt generado
        stop_req = urllib.request.Request(f"{base}/api/stop", data=b"", method="POST")
        with urllib.request.urlopen(stop_req) as resp:
            stopped = json.loads(resp.read().decode("utf-8"))
            assert stopped["running"] is False

        srt_file = fake_video.with_suffix(".es.babelito.srt")
        assert srt_file.exists()
        assert "Hola (ja)" in srt_file.read_text(encoding="utf-8")
    finally:
        engine.stop_session()
        server.stop()
