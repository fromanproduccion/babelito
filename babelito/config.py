"""Configuración central de Babelito."""

from dataclasses import dataclass, field
from typing import Dict, Optional

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765

# Idiomas origen soportados por Babelito -> código Whisper y nombre visible
SUPPORTED_LANGUAGES: Dict[str, str] = {
    "auto": "Automático",
    "es": "Español",
    "en": "Inglés",
    "de": "Alemán",
    "zh": "Chino",
    "ja": "Japonés",
    "fr": "Francés",
}

# Mapeo de códigos Whisper a códigos esperados por GoogleTranslator (deep-translator)
TRANSLATOR_LANG_MAP: Dict[str, str] = {
    "auto": "auto",
    "en": "en",
    "de": "de",
    "zh": "zh-CN",
    "ja": "ja",
    "fr": "fr",
    "es": "es",
}

# Modelos Whisper disponibles (equilibrio velocidad / precisión)
WHISPER_MODELS: Dict[str, str] = {
    "tiny": "Ultra rápido (tiny)",
    "base": "Ligero (base)",
    "small": "Rápido (small - Recomendado)",
    "medium": "Equilibrado (medium)",
    "large-v3-turbo": "Alta precisión (large-v3-turbo)",
}

DEFAULT_MODEL = "small"
TARGET_LANGUAGE = "es"


@dataclass
class BabelitoConfig:
    """Configuración de ejecución del motor Babelito."""

    host: str = DEFAULT_HOST
    port: int = DEFAULT_PORT
    model_size: str = DEFAULT_MODEL
    device: str = "auto"  # "auto", "cuda", "cpu"
    compute_type: str = "auto"  # "auto", "float16", "int8"
    source_language: str = "auto"
    target_language: str = TARGET_LANGUAGE
    chunk_duration_sec: float = 8.0
    lookahead_sec: float = 24.0
    save_srt: bool = True
    bilingual: bool = False
    vlc_http_url: Optional[str] = None
    vlc_http_password: Optional[str] = None
    font_size: int = 24
    extra: Dict[str, str] = field(default_factory=dict)

    def normalize_language(self, lang: Optional[str]) -> str:
        """Normaliza y valida el código de idioma origen."""
        if not lang:
            return "auto"
        cleaned = lang.strip().lower()
        if cleaned in ("zh-cn", "zh-tw", "chinese", "chino"):
            return "zh"
        if cleaned in ("spanish", "español", "espanol"):
            return "es"
        if cleaned in ("english", "inglés", "ingles"):
            return "en"
        if cleaned in ("german", "alemán", "aleman"):
            return "de"
        if cleaned in ("japanese", "japonés", "japones"):
            return "ja"
        if cleaned in ("french", "francés", "frances"):
            return "fr"
        if cleaned in SUPPORTED_LANGUAGES:
            return cleaned
        return "auto"
