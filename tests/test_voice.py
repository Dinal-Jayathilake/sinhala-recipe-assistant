"""The voice model must get the Sinhala text alone: any direction in front of it can be read out loud."""
from types import SimpleNamespace as NS

from app import voice
from app.numbers_si import spell_out


def test_speak_sends_only_the_text(monkeypatch, tmp_path):
    seen = {}

    def fake_generate(stage, contents, **kw):
        seen["contents"] = contents
        part = NS(inline_data=NS(data=b"\x00\x00" * 10, mime_type="audio/L16;codec=pcm;rate=24000"))
        return NS(candidates=[NS(content=NS(parts=[part]))]), "fake-tts"

    monkeypatch.setattr(voice, "STYLE", "")
    monkeypatch.setattr(voice, "generate", fake_generate)
    monkeypatch.setattr(voice, "_pcm_to_mp3", lambda pcm, out, rate=24000: None)
    text = "ලොකු ලූනු 2ක් දාන්න."
    voice.speak(text, tmp_path / "a.mp3", stage="tts-qa")
    assert seen["contents"] == spell_out(text)
    assert "Read" not in seen["contents"]
