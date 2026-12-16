"""Traductor rápido al español para Babelito con caché LRU y manejo de errores."""

from __future__ import annotations

import json
import logging
import time
import urllib.parse
import urllib.request
from collections import OrderedDict
from typing import Callable, Optional

from babelito.config import TARGET_LANGUAGE, TRANSLATOR_LANG_MAP

logger = logging.getLogger(__name__)


class SpanishTranslator:
    """Traduce texto desde inglés, alemán, chino, japonés o francés al español.

    Usa GoogleTranslator (deep-translator) sin necesidad de API keys, con caché LRU
    para evitar traducciones repetidas y degradación segura si se cae la conexión.
    """

    def __init__(
        self,
        target_language: str = TARGET_LANGUAGE,
        cache_size: int = 2048,
        backend_fn: Optional[Callable[[str, str, str], str]] = None,
    ) -> None:
        self.target_language = target_language
        self.cache_size = cache_size
        self._cache: OrderedDict[tuple[str, str], str] = OrderedDict()
        self._backend_fn = backend_fn or self._multi_translate

    @staticmethod
    def _normalize_source(source_lang: Optional[str]) -> str:
        if not source_lang:
            return "auto"
        code = source_lang.strip().lower()
        return TRANSLATOR_LANG_MAP.get(code, code)

    @staticmethod
    def _mymemory_translate(text: str, source: str, target: str) -> str:
        src = "en" if source == "auto" else source
        url = (
            "https://api.mymemory.translated.net/get?"
            + urllib.parse.urlencode({"q": text, "langpair": f"{src}|{target}"})
        )
        req = urllib.request.Request(url, headers={"User-Agent": "Babelito/1.1"})
        with urllib.request.urlopen(req, timeout=6.0) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        if int(payload.get("responseStatus", 0)) != 200:
            raise RuntimeError(f"MyMemory status {payload.get('responseStatus')}")
        translated = (payload.get("responseData", {}).get("translatedText") or "").strip()
        if not translated or translated.upper().startswith("MYMEMORY WARNING"):
            raise RuntimeError("MyMemory empty/warning response")
        return translated

    @staticmethod
    def _google_gtx_translate(text: str, source: str, target: str) -> str:
        url = (
            "https://translate.googleapis.com/translate_a/single?"
            + urllib.parse.urlencode(
                {"client": "gtx", "sl": source, "tl": target, "dt": "t", "q": text}
            )
        )
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        parts = [seg[0] for seg in (data[0] or []) if seg and seg[0]]
        translated = "".join(parts).strip()
        if not translated:
            raise RuntimeError("Google GTX empty response")
        return translated

    @staticmethod
    def _deep_google_translate(text: str, source: str, target: str) -> str:
        from deep_translator import GoogleTranslator

        translator = GoogleTranslator(source=source, target=target)
        translated = translator.translate(text)
        return (translated or text).strip()

    @classmethod
    def _multi_translate(cls, text: str, source: str, target: str) -> str:
        errors: list[str] = []
        for fn in (cls._mymemory_translate, cls._google_gtx_translate, cls._deep_google_translate):
            try:
                out = fn(text, source, target)
                if out:
                    return out
            except Exception as exc:
                errors.append(f"{fn.__name__}: {exc}")
        raise RuntimeError(" | ".join(errors))

    def translate(self, text: str, source_lang: Optional[str] = "auto") -> str:
        """Traduce `text` al español. Devuelve el texto original si ya está en español o falla la red."""
        cleaned = (text or "").strip()
        if not cleaned:
            return ""

        src = self._normalize_source(source_lang)
        if src == self.target_language:
            return cleaned

        cache_key = (src, cleaned)
        if cache_key in self._cache:
            self._cache.move_to_end(cache_key)
            return self._cache[cache_key]

        last_err: Optional[Exception] = None
        for attempt in range(2):
            try:
                result = self._backend_fn(cleaned, src, self.target_language)
                result = (result or cleaned).strip()
                self._store_cache(cache_key, result)
                return result
            except Exception as exc:
                last_err = exc
                if attempt == 0:
                    time.sleep(0.25)

        logger.warning("Fallo al traducir (%s -> %s): %s", src, self.target_language, last_err)
        return cleaned

    def _store_cache(self, key: tuple[str, str], value: str) -> None:
        self._cache[key] = value
        self._cache.move_to_end(key)
        while len(self._cache) > self.cache_size:
            self._cache.popitem(last=False)
