"""Pruebas del traductor al español con caché y fallback."""

from babelito.translator import SpanishTranslator


def test_translator_uses_cache_and_normalizes_chinese():
    calls = []

    def fake_backend(text: str, src: str, tgt: str) -> str:
        calls.append((text, src, tgt))
        return f"[ES:{src}] {text}"

    tr = SpanishTranslator(backend_fn=fake_backend)
    out1 = tr.translate("你好世界", source_lang="zh")
    out2 = tr.translate("你好世界", source_lang="zh")

    assert out1 == "[ES:zh-CN] 你好世界"
    assert out2 == out1
    assert len(calls) == 1


def test_translator_skips_if_already_spanish():
    calls = []

    def fake_backend(text: str, src: str, tgt: str) -> str:
        calls.append((text, src, tgt))
        return text

    tr = SpanishTranslator(backend_fn=fake_backend)
    assert tr.translate("Hola", source_lang="es") == "Hola"
    assert len(calls) == 0


def test_translator_falls_back_on_error():
    def broken_backend(_text: str, _src: str, _tgt: str) -> str:
        raise RuntimeError("Sin conexión")

    tr = SpanishTranslator(backend_fn=broken_backend)
    assert tr.translate("Bonjour", source_lang="fr") == "Bonjour"
