"""Servidor HTTP local ligero para comunicar la extensión Lua de VLC con el motor Babelito."""

from __future__ import annotations

import base64
import json
import logging
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Optional
from urllib.parse import parse_qs, urlparse

from babelito import __app_name__, __version__
from babelito.config import DEFAULT_HOST, DEFAULT_PORT, SUPPORTED_LANGUAGES, WHISPER_MODELS
from babelito.engine import BabelitoEngine

logger = logging.getLogger(__name__)


def _parse_bool(value: Any, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    s = str(value).strip().lower()
    if s in ("1", "true", "yes", "on", "si", "sí"):
        return True
    if s in ("0", "false", "no", "off"):
        return False
    return default


def _parse_float(value: Any, default: float = 0.0) -> float:
    if value is None or value == "":
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _parse_body(content_type: str, raw: bytes) -> Dict[str, Any]:
    if not raw:
        return {}
    text = raw.decode("utf-8", errors="replace").strip()
    if not text:
        return {}
    if "application/json" in content_type or text.startswith("{"):
        try:
            data = json.loads(text)
            return data if isinstance(data, dict) else {}
        except json.JSONDecodeError:
            pass
    parsed = parse_qs(text, keep_blank_values=True)
    return {k: v[0] if len(v) == 1 else v for k, v in parsed.items()}


class BabelitoServer:
    """Envuelve ThreadingHTTPServer exponiendo la API local de Babelito."""

    def __init__(
        self,
        engine: BabelitoEngine,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
    ) -> None:
        self.engine = engine
        self.host = host
        self.port = port
        self._httpd: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        """Inicia el servidor HTTP en un hilo en segundo plano."""
        if self._httpd is not None:
            return
        engine = self.engine

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                logger.debug("HTTP %s - " + format, self.address_string(), *args)

            def _send_json(self, payload: Dict[str, Any], status: int = 200) -> None:
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(body)

            def _send_text(self, text: str, status: int = 200) -> None:
                body = text.encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(body)

            def _read_payload(self) -> Dict[str, Any]:
                length = int(self.headers.get("Content-Length", "0") or "0")
                raw = self.rfile.read(length) if length > 0 else b""
                ctype = self.headers.get("Content-Type", "")
                return _parse_body(ctype, raw)

            def do_GET(self) -> None:  # noqa: N802
                parsed = urlparse(self.path)
                path = parsed.path
                query = parse_qs(parsed.query)

                if path == "/api/health":
                    self._send_json(
                        {
                            "ok": True,
                            "app": __app_name__,
                            "version": __version__,
                            "languages": SUPPORTED_LANGUAGES,
                            "models": WHISPER_MODELS,
                        }
                    )
                    return

                if path == "/api/status":
                    status = engine.get_status()
                    if query.get("format", [""])[0] == "text":
                        lines = [
                            f"running={'1' if status.running else '0'}",
                            f"paused={'1' if status.paused else '0'}",
                            f"language={status.detected_language or status.source_language}",
                            f"status={status.status_message}",
                            f"subtitle={status.current_subtitle_es}",
                        ]
                        self._send_text("\n".join(lines))
                    else:
                        self._send_json(status.to_dict())
                    return

                if path == "/api/subtitle":
                    status = engine.get_status()
                    if query.get("format", [""])[0] == "text":
                        self._send_text(status.current_subtitle_es)
                    else:
                        self._send_json(
                            {
                                "text_es": status.current_subtitle_es,
                                "text_original": status.current_subtitle_original,
                                "time": status.current_time,
                                "running": status.running,
                            }
                        )
                    return

                self._send_json({"error": "Endpoint no encontrado"}, status=404)

            def do_POST(self) -> None:  # noqa: N802
                parsed = urlparse(self.path)
                path = parsed.path
                data = self._read_payload()

                try:
                    if path == "/api/start":
                        media_uri = str(data.get("uri") or data.get("media_uri") or "")
                        time_sec = _parse_float(data.get("time_sec", data.get("time")), 0.0)
                        language = str(data.get("language") or "auto")
                        model_size = data.get("model") or data.get("model_size")
                        paused = _parse_bool(data.get("paused"), default=False)
                        save_srt_raw = data.get("save_srt")
                        save_srt = None if save_srt_raw is None else _parse_bool(save_srt_raw, True)
                        status = engine.start_session(
                            media_uri=media_uri,
                            time_sec=time_sec,
                            language=language,
                            model_size=str(model_size) if model_size else None,
                            paused=paused,
                            save_srt=save_srt,
                        )
                        self._send_json(status.to_dict())
                        return

                    if path == "/api/sync":
                        time_raw = data.get("time_sec", data.get("time"))
                        time_sec = _parse_float(time_raw) if time_raw is not None else None
                        paused_raw = data.get("paused")
                        paused = _parse_bool(paused_raw) if paused_raw is not None else None
                        status = engine.sync(time_sec=time_sec, paused=paused)
                        self._send_json(status.to_dict())
                        return

                    if path == "/api/nudge":
                        delta = _parse_float(data.get("delta_sec", data.get("delta")), 0.0)
                        status = engine.nudge_time(delta)
                        self._send_json(status.to_dict())
                        return

                    if path == "/api/stop":
                        status = engine.stop_session()
                        self._send_json(status.to_dict())
                        return

                    self._send_json({"error": "Endpoint no encontrado"}, status=404)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=400)
                except Exception as exc:
                    logger.exception("Error procesando %s", path)
                    self._send_json({"error": str(exc)}, status=500)

        class _ExclusiveHTTPServer(ThreadingHTTPServer):
            allow_reuse_address = sys.platform != "win32"

            def server_bind(self) -> None:
                if sys.platform == "win32" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                    self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                super().server_bind()

        self._httpd = _ExclusiveHTTPServer((self.host, self.port), Handler)
        self._httpd.daemon_threads = True
        self.port = self._httpd.server_address[1]
        self._thread = threading.Thread(
            target=self._httpd.serve_forever,
            name="babelito-http",
            daemon=True,
        )
        self._thread.start()
        logger.info("Servidor Babelito escuchando en http://%s:%d", self.host, self.port)

    def stop(self) -> None:
        """Detiene el servidor HTTP limpiamente."""
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.0)
            self._thread = None


class VlcHttpPoller:
    """Sincronizador automático opcional usando la interfaz Web de VLC (status.json)."""

    def __init__(
        self,
        engine: BabelitoEngine,
        base_url: str,
        password: str = "",
        interval_sec: float = 0.35,
    ) -> None:
        self.engine = engine
        self.base_url = base_url.rstrip("/")
        self.password = password
        self.interval_sec = interval_sec
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._thread is not None:
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, name="babelito-vlc-poller", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.0)
            self._thread = None

    def _loop(self) -> None:
        token = base64.b64encode(f":{self.password}".encode("utf-8")).decode("ascii")
        url = f"{self.base_url}/requests/status.json"
        while not self._stop_event.is_set():
            try:
                req = urllib.request.Request(url, headers={"Authorization": f"Basic {token}"})
                with urllib.request.urlopen(req, timeout=1.0) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                state = str(payload.get("state", "")).lower()
                time_sec = _parse_float(payload.get("time"), 0.0)
                if state in ("playing", "paused"):
                    self.engine.sync(time_sec=time_sec, paused=(state == "paused"))
            except (urllib.error.URLError, TimeoutError, ValueError, OSError):
                pass
            self._stop_event.wait(self.interval_sec)
