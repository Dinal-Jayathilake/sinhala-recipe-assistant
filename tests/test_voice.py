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
    monkeypatch.setattr(voice, "_pcm_to_mp3", lambda pcm, rate=24000: b"mp3")
    monkeypatch.setattr(voice, "VERIFY", False)
    text = "ලොකු ලූනු 2ක් දාන්න."
    voice.speak(text, tmp_path / "a.mp3", stage="tts-qa")
    assert seen["contents"] == spell_out(text)
    assert "Read" not in seen["contents"]


# ---------- hearing each clip back ----------

def _fake_takes(monkeypatch, heard):
    """TTS returns take 1, 2, 3... as the clip bytes; hear() returns the transcript listed for that take."""
    takes = []

    def fake_record(prompt, usage, stage):
        takes.append(len(takes) + 1)
        return f"take{len(takes)}".encode()

    def fake_hear(mp3, usage=None, stage="listen"):
        h = heard[int(mp3.decode()[4:]) - 1]
        if isinstance(h, Exception):
            raise h
        return h

    monkeypatch.setattr(voice, "VERIFY", True)
    monkeypatch.setattr(voice, "_record", fake_record)
    monkeypatch.setattr(voice, "hear", fake_hear)
    return takes


TEXT = "ලූනු ගෙඩි 2ක් හීනියට කපාගන්න."
JUNK = "රුපියල් හාරසිය හැත්තෑ අටක් වන ඉන්දීය කජු වල දානයක් අරන් දෙන්න. "


def test_a_take_with_an_invented_sentence_is_recorded_again(monkeypatch, tmp_path):
    good = spell_out(TEXT)
    takes = _fake_takes(monkeypatch, [JUNK + good, good])
    out = voice.speak(TEXT, tmp_path / "s.mp3")
    assert takes == [1, 2] and out.read_bytes() == b"take2"


def test_a_good_first_take_is_not_recorded_twice(monkeypatch, tmp_path):
    takes = _fake_takes(monkeypatch, [spell_out(TEXT)])
    voice.speak(TEXT, tmp_path / "s.mp3")
    assert takes == [1]


def test_the_closest_take_is_kept_when_none_is_clean(monkeypatch, tmp_path):
    good = spell_out(TEXT)
    takes = _fake_takes(monkeypatch, [JUNK + good, JUNK[:20] + good, JUNK + JUNK + good])
    out = voice.speak(TEXT, tmp_path / "s.mp3", retries=2)
    assert takes == [1, 2, 3] and out.read_bytes() == b"take2"


def test_a_clip_is_kept_when_it_cannot_be_heard_back(monkeypatch, tmp_path):
    takes = _fake_takes(monkeypatch, [RuntimeError("quota")])
    out = voice.speak(TEXT, tmp_path / "s.mp3")
    assert takes == [1] and out.read_bytes() == b"take1"


def test_cer_ignores_spacing_and_punctuation_but_not_numbers():
    assert voice.cer("ග්‍රෑම් හාරසිය හැටක්", "ග්‍රෑම් හාරසිය  හැටක්.") == 0
    assert voice.cer("ග්‍රෑම් හාරසිය හැටක් බර පාන් ගෙඩිය", "ග්‍රෑම් එකසිය හතළිහ බර පාන් ගෙඩිය") > voice.MAX_CER
