"""Offline tests for the Q&A fixes: recording decoding, the speech gate, single-flight answer audio, non-blocking /ask."""
import array
import math
import random
import shutil
import subprocess
import threading
import time
from pathlib import Path

import pytest

from app import qa

needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
RATE = 16000


def pcm(samples) -> bytes:
    return array.array("h", [max(-32768, min(32767, int(s))) for s in samples]).tobytes()


def speechlike(seconds: float, amp: float = 8000):
    """A tone switched on and off a few times a second, like syllables, over faint noise."""
    rnd = random.Random(1)
    out = []
    for i in range(int(seconds * RATE)):
        t = i / RATE
        on = math.sin(2 * math.pi * 3.5 * t) > 0
        out.append((amp * math.sin(2 * math.pi * 220 * t) if on else 0) + rnd.gauss(0, 40))
    return out


def test_speech_gate_separates_speech_from_steady_sound():
    rnd = random.Random(2)
    assert qa.speech_seconds(pcm([0] * RATE * 3)) == 0
    assert qa.speech_seconds(pcm(rnd.gauss(0, 2000) for _ in range(RATE * 3))) < 0.4  # fan / hiss
    assert qa.speech_seconds(pcm(3000 * math.sin(2 * math.pi * 120 * i / RATE) for i in range(RATE * 3))) < 0.4  # hum
    assert qa.speech_seconds(pcm(speechlike(3))) > 1.0


def _encode(samples, path: Path, *args):
    raw = path.with_suffix(".raw")
    raw.write_bytes(pcm(samples))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ar", str(RATE), "-ac", "1", "-i", str(raw),
                    *args, str(path)], check=True)
    return path.read_bytes()


@needs_ffmpeg
def test_iphone_style_mp4_is_decoded(tmp_path):
    # Index (moov) at the end, as a plain mp4 recording has it. Read from a pipe this came out empty.
    data = _encode(speechlike(20), tmp_path / "q.mp4", "-c:a", "aac", "-b:a", "128k")
    assert data.find(b"moov") > data.find(b"mdat") > 0
    assert len(qa.to_ogg(data)) > 10_000


@needs_ffmpeg
def test_webm_is_decoded(tmp_path):
    data = _encode(speechlike(3), tmp_path / "q.webm", "-c:a", "libopus")
    assert len(qa.to_ogg(data)) > 3_000


@needs_ffmpeg
def test_silence_and_noise_are_rejected_before_any_model_call(tmp_path):
    rnd = random.Random(3)
    with pytest.raises(qa.TooShort):
        qa.to_ogg(_encode([0] * RATE * 3, tmp_path / "s.webm", "-c:a", "libopus"))
    with pytest.raises(qa.TooShort):
        qa.to_ogg(_encode(speechlike(0.3), tmp_path / "short.webm", "-c:a", "libopus"))
    with pytest.raises(qa.Unclear):
        qa.to_ogg(_encode([rnd.gauss(0, 2000) for _ in range(RATE * 3)], tmp_path / "n.webm", "-c:a", "libopus"))


@pytest.fixture
def web(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("APP_PASSWORD", "")
    import importlib
    from app import store, web
    importlib.reload(store)
    importlib.reload(web)
    tok = "fx-test"
    store.save_recipe(tok, {"english": {"title": "t", "servings": 4}, "sinhala": {"ingredients": []}})
    store.set_status(tok, "done", "Ready")
    return web, store, tok


def test_answer_audio_is_made_once_however_often_it_is_requested(web, monkeypatch):
    web, store, tok = web
    calls = []

    def fake_speak(text, out, usage=None, stage="tts"):
        calls.append(text)
        time.sleep(0.3)
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_bytes(b"ID3fake")
        return out

    monkeypatch.setattr(web.voice, "speak", fake_speak)
    qid = store.add_qa(tok, {"heard_si": "q", "answer_si": "a", "speech_si": "a"})
    from fastapi.testclient import TestClient
    c = TestClient(web.app)
    web.ensure_qa_audio(tok, qid, "a")  # what /ask does right after answering
    results = []
    ts = [threading.Thread(target=lambda: results.append(c.get(f"/r/{tok}/qa/{qid}.mp3"))) for _ in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert [r.status_code for r in results] == [200] * 4
    assert all(r.content == b"ID3fake" for r in results)
    assert len(calls) == 1


def test_ask_does_not_block_other_requests(web, monkeypatch):
    web, store, tok = web

    def slow_answer(recipe, **kw):
        time.sleep(1.5)
        return {"heard_si": "q", "answer_si": "a", "speech_si": "a", "model": "m"}

    monkeypatch.setattr(web.qa, "answer", slow_answer)
    monkeypatch.setattr(web, "ensure_qa_audio", lambda *a: threading.Event())
    import json
    import socket
    import urllib.parse
    import urllib.request

    import uvicorn

    with socket.socket() as sk:
        sk.bind(("127.0.0.1", 0))
        port = sk.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(web.app, host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    base = f"http://127.0.0.1:{port}"
    for _ in range(50):
        try:
            urllib.request.urlopen(base + "/health", timeout=1)
            break
        except OSError:
            time.sleep(0.1)
    out = {}

    def post():
        body = urllib.parse.urlencode({"text": "q"}).encode()
        with urllib.request.urlopen(base + f"/r/{tok}/ask", data=body, timeout=10) as resp:
            out["ask"] = (resp.status, json.loads(resp.read()))

    th = threading.Thread(target=post)
    th.start()
    time.sleep(0.3)  # the question is now being "answered"
    t = time.time()
    with urllib.request.urlopen(base + "/health", timeout=5) as resp:
        health = resp.status
    health_s = time.time() - t
    th.join()
    server.should_exit = True
    status, body = out["ask"]

    class R:
        status_code = status

        @staticmethod
        def json():
            return body

    r = R()
    h = R()
    h.status_code = health
    assert r.status_code == 200 and r.json()["id"] == 1
    assert h.status_code == 200 and health_s < 0.5


def test_unclear_recording_gets_a_sinhala_message(web, monkeypatch):
    web, store, tok = web

    def unclear(recipe, **kw):
        raise qa.Unclear("")

    monkeypatch.setattr(web.qa, "answer", unclear)
    from fastapi.testclient import TestClient
    r = TestClient(web.app).post(f"/r/{tok}/ask", files={"audio_file": ("q.webm", b"x" * 3000, "audio/webm")})
    assert r.status_code == 422 and r.json()["reason"] == "unclear" and r.json()["error"]


def test_scaling_down_never_gives_zero():
    recipe = {"english": {"servings": 8}, "sinhala": {"ingredients": [
        {"name_si": "පාන්", "quantity_metric": 1, "unit_metric": "count", "amount_si": "1"},
        {"name_si": "ලුණු", "quantity_metric": 0.25, "unit_metric": "tsp", "amount_si": "තේ හැඳි 1/4"},
        {"name_si": "බටර්", "quantity_metric": 115, "unit_metric": "g", "amount_si": "ග්‍රෑම් 115"},
    ]}}
    rows = {r["ingredient"]: r["amount"] for r in qa.make_scaler(recipe)(2)["ingredients"]}
    assert rows["පාන්"] == "1/4"
    assert rows["ලුණු"] == qa.PINCH
    assert rows["බටර්"].endswith("30")
    assert not any(a.split()[-1] in ("0", "0.0") for a in rows.values())
