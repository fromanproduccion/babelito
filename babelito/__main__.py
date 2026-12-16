"""Punto de entrada CLI para ejecutar Babelito (`python -m babelito`)."""

from __future__ import annotations

import argparse
import logging
import signal
import sys
import time

from babelito import __version__
from babelito.config import (
    BabelitoConfig,
    DEFAULT_HOST,
    DEFAULT_MODEL,
    DEFAULT_PORT,
    SUPPORTED_LANGUAGES,
    WHISPER_MODELS,
)
from babelito.engine import BabelitoEngine
from babelito.installer import install_vlc_extension
from babelito.overlay import SubtitleOverlay
from babelito.server import BabelitoServer, VlcHttpPoller


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="babelito",
        description="Babelito — Subtítulos en tiempo real en español para VLC Player.",
    )
    parser.add_argument("--version", action="version", version=f"Babelito {__version__}")
    parser.add_argument(
        "--install-vlc",
        action="store_true",
        help="Instala la extensión babelito.lua en la carpeta de extensiones de VLC y sale.",
    )
    parser.add_argument(
        "--host",
        default=DEFAULT_HOST,
        help=f"Host del servidor local (por defecto: {DEFAULT_HOST}).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_PORT,
        help=f"Puerto del servidor local (por defecto: {DEFAULT_PORT}).",
    )
    parser.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        choices=list(WHISPER_MODELS.keys()),
        help=f"Modelo Whisper a usar (por defecto: {DEFAULT_MODEL}).",
    )
    parser.add_argument(
        "--language",
        default="auto",
        choices=list(SUPPORTED_LANGUAGES.keys()),
        help="Idioma origen por defecto (auto, es, en, de, zh, ja, fr).",
    )
    parser.add_argument(
        "--no-overlay",
        action="store_true",
        help="Ejecuta solo el servidor en segundo plano (sin ventana flotante).",
    )
    parser.add_argument(
        "--bilingual",
        action="store_true",
        help="Muestra el subtítulo en español y el texto original debajo.",
    )
    parser.add_argument(
        "--font-size",
        type=int,
        default=24,
        help="Tamaño inicial de fuente del overlay (por defecto: 24).",
    )
    parser.add_argument(
        "--vlc-http",
        default=None,
        help="URL opcional de la interfaz Web de VLC (ej. http://127.0.0.1:8080) para auto-sincronizar seeks.",
    )
    parser.add_argument(
        "--vlc-password",
        default="",
        help="Contraseña de la interfaz Web de VLC si usás --vlc-http.",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Activa logs detallados.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    if args.install_vlc:
        dest = install_vlc_extension()
        print(f"Extensión instalada correctamente en: {dest}")
        print("Reiniciá VLC y abrila desde el menú: Ver -> Babelito")
        return 0

    config = BabelitoConfig(
        host=args.host,
        port=args.port,
        model_size=args.model,
        source_language=args.language,
        bilingual=args.bilingual,
        font_size=args.font_size,
        vlc_http_url=args.vlc_http,
        vlc_http_password=args.vlc_password,
    )

    engine = BabelitoEngine(config=config)
    server = BabelitoServer(engine=engine, host=config.host, port=config.port)
    poller = (
        VlcHttpPoller(engine=engine, base_url=config.vlc_http_url, password=config.vlc_http_password or "")
        if config.vlc_http_url
        else None
    )

    def shutdown() -> None:
        if poller:
            poller.stop()
        engine.stop_session()
        server.stop()

    try:
        server.start()
    except OSError:
        # Si ya hay una instancia de Babelito escuchando en ese puerto, salir sin error
        logger.info("Babelito ya está ejecutándose en http://%s:%d", config.host, config.port)
        return 0
    if poller:
        poller.start()

    print(f"Babelito v{__version__} activo en http://{server.host}:{server.port}")
    print("Abrí tu video en VLC -> Ver -> Babelito -> Iniciar subtítulos")

    if args.no_overlay:
        def _sig_handler(_sig: int, _frame: object) -> None:
            shutdown()
            sys.exit(0)

        signal.signal(signal.SIGINT, _sig_handler)
        try:
            while True:
                time.sleep(0.5)
        except KeyboardInterrupt:
            shutdown()
        return 0

    overlay = SubtitleOverlay(
        engine=engine,
        font_size=config.font_size,
        bilingual=config.bilingual,
        on_close=shutdown,
    )
    try:
        overlay.run()
    finally:
        shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
