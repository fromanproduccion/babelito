"""Pruebas del generador y escritor atómico de subtítulos .srt."""

from pathlib import Path

from babelito.srt_writer import SubtitleCue, format_srt_timestamp, render_srt, write_srt_atomic


def test_format_srt_timestamp():
    assert format_srt_timestamp(0.0) == "00:00:00,000"
    assert format_srt_timestamp(65.432) == "00:01:05,432"
    assert format_srt_timestamp(3661.5) == "01:01:01,500"
    assert format_srt_timestamp(-5.0) == "00:00:00,000"


def test_render_srt_monolingual_and_bilingual():
    cues = [
        SubtitleCue(start=5.0, end=8.0, text_es="Hola mundo", text_original="Hello world", language="en"),
        SubtitleCue(start=1.0, end=3.5, text_es="Buenos días", text_original="Guten Morgen", language="de"),
    ]
    mono = render_srt(cues, bilingual=False)
    assert "1\n00:00:01,000 --> 00:00:03,500\nBuenos días" in mono
    assert "Guten Morgen" not in mono

    bi = render_srt(cues, bilingual=True)
    assert "Buenos días\nGuten Morgen" in bi
    assert "Hola mundo\nHello world" in bi


def test_write_srt_atomic(tmp_path: Path):
    target = tmp_path / "video.es.babelito.srt"
    cues = [SubtitleCue(start=0.0, end=2.0, text_es="¿Cómo estás?", text_original="Comment ça va?", language="fr")]
    written = write_srt_atomic(target, cues)
    assert written == target
    text = target.read_text(encoding="utf-8")
    assert "¿Cómo estás?" in text
