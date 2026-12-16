"""Pruebas de configuración y normalización de idiomas y URIs."""

from babelito.audio_extractor import uri_to_local_path
from babelito.config import BabelitoConfig, SUPPORTED_LANGUAGES


def test_supported_languages_contains_required_five():
    for code in ("auto", "es", "en", "de", "zh", "ja", "fr"):
        assert code in SUPPORTED_LANGUAGES


def test_normalize_language_aliases():
    cfg = BabelitoConfig()
    assert cfg.normalize_language("Español") == "es"
    assert cfg.normalize_language("Inglés") == "en"
    assert cfg.normalize_language("alemán") == "de"
    assert cfg.normalize_language("zh-CN") == "zh"
    assert cfg.normalize_language("Japonés") == "ja"
    assert cfg.normalize_language("frances") == "fr"
    assert cfg.normalize_language("unknown") == "auto"


def test_uri_to_local_path_windows_and_http():
    win_path = uri_to_local_path("file:///C:/Videos/mi%20pelicula%20(2026).mkv")
    assert win_path.endswith("mi pelicula (2026).mkv")
    assert not win_path.startswith("/")

    url = "https://example.com/live/stream.m3u8"
    assert uri_to_local_path(url) == url
