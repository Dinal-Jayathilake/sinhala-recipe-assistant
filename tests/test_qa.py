"""Offline tests for the Q&A fixes: recording decoding, the speech gate, single-flight answer audio, non-blocking /ask."""
import array
import json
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

    def fake_speak(text, out, usage=None, stage="tts", retries=2):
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


# ---------- the answer text (raw JSON once reached the chef) ----------

RECIPE = {"english": {"title": "Hummus", "servings": 6, "ingredients": [], "steps": [], "tips": [], "gaps": []},
          "sinhala": {"title_si": "හුමුස්", "kitchen_note_si": "", "tips_si": [], "steps": [], "ingredients": [
              {"name_si": "කඩල", "amount_si": "ග්‍රෑම් 250", "quantity_metric": 250, "unit_metric": "g"}]}}
LEAKED = ('මේ රෙසිපියට බටර් දාන්නේ නැහැ. Format strictly as json: {"heard_si": "බටර් නැත්නම්?", '
          '"answer_si": "මේ රෙසිපියට බටර් දාන්නේ නැහැ, ඔලිව් තෙල් දාන්න.", "speech_si": "ඔලිව් තෙල් දාන්න."}')


class Reply:
    def __init__(self, parsed=None, text="", calls=None):
        self.parsed, self.text, self.function_calls = parsed, text, calls
        self.candidates = [type("C", (), {"content": "model turn with the call"})()]


class Call:
    def __init__(self, servings):
        self.id, self.name, self.args = "c1", "scale_recipe", {"servings": servings}


def fake_model(monkeypatch, *replies):
    seen = []

    def generate(stage, contents, **kw):
        seen.append({"stage": stage, "contents": contents, **kw})
        return replies[len(seen) - 1], "fake-model"
    monkeypatch.setattr(qa, "generate", generate)
    return seen


def test_json_wrapped_in_prose_never_reaches_the_chef(monkeypatch):
    fake_model(monkeypatch, Reply(text=LEAKED))
    out = qa.answer(RECIPE, text="බටර් නැත්නම් මොනවද දාන්නේ?")
    assert out["answer_si"] == "මේ රෙසිපියට බටර් දාන්නේ නැහැ, ඔලිව් තෙල් දාන්න."
    assert "{" not in out["answer_si"] + out["speech_si"] and "json" not in out["answer_si"].lower()


def test_cut_off_json_keeps_only_the_sinhala():
    assert qa.salvage(LEAKED[:LEAKED.index('"answer_si"') + 5])["answer_si"] == "මේ රෙසිපියට බටර් දාන්නේ නැහැ."
    assert qa.salvage('{"answer_si": "තෙල් දාන්න", "speech_si": "තෙල්')["answer_si"] == "තෙල් දාන්න"
    assert qa.salvage("") == {}


def test_answers_are_asked_for_in_a_fixed_format(monkeypatch):
    seen = fake_model(monkeypatch, Reply(parsed=qa.Answer(answer_si="ඔව්.", speech_si="ඔව්.")))
    out = qa.answer(RECIPE, text="හරිද?")
    assert seen[0]["schema"] is qa.Answer
    assert seen[0]["config_extra"]["automatic_function_calling"].disable
    assert out["answer_si"] == "ඔව්."


def test_typed_question_is_shown_as_typed(monkeypatch):
    fake_model(monkeypatch, Reply(parsed=qa.Answer(answer_si="ඔව්.", speech_si="ඔව්.")))
    assert qa.answer(RECIPE, text=" තහිනි නැත්නම්? ")["heard_si"] == "තහිනි නැත්නම්?"


def test_scaling_is_one_tool_round_then_an_answer(monkeypatch):
    seen = fake_model(monkeypatch, Reply(calls=[Call(12)]),
                      Reply(parsed=qa.Answer(answer_si="කඩල 500 g ගන්න.", speech_si="කඩල ග්‍රෑම් 500ක් ගන්න.")))
    out = qa.answer(RECIPE, text="12 දෙනෙකුට?")
    assert len(seen) == 2 and out["scaled"] == [{"servings": 12}]
    result = seen[1]["contents"][-1].parts[0].function_response.response["result"]
    assert result["ingredients"] == [{"ingredient": "කඩල", "amount": "ග්‍රෑම් 500"}]
    assert seen[1]["config_extra"]["tool_config"].function_calling_config.mode == "NONE"
    assert seen[1]["models"] == ["fake-model"]  # same model: its tool call carries a thought signature


def test_english_in_the_answer_is_asked_again(monkeypatch):
    seen = fake_model(monkeypatch, Reply(parsed=qa.Answer(answer_si="Hummus is ready.", speech_si="Hummus.")),
                      Reply(parsed=qa.Answer(answer_si="හුමුස් ලෑස්තියි.", speech_si="හුමුස් ලෑස්තියි.")))
    assert qa.answer(RECIPE, text="?")["answer_si"] == "හුමුස් ලෑස්තියි." and len(seen) == 2


def test_spoken_answer_says_the_written_numbers():
    out = {"answer_si": "වතුර ලීටර් 1 3/4ක් (කෝප්ප 7) ගන්න.", "speech_si": "වතුර ලීටර් එකයි කාලක් ගන්න."}
    assert qa.speech_for(out) == "වතුර ලීටර් 1 3/4ක් ගන්න."
    out = {"answer_si": "කඩල 420 g ගන්න.", "speech_si": "කඩල ග්‍රෑම් 420ක් ගන්න."}
    assert qa.speech_for(out) == "කඩල ග්‍රෑම් 420ක් ගන්න."


def test_only_clean_answers_are_kept_as_history_and_shown_to_the_sender(web):
    """The cook's page no longer lists earlier answers; they are the model's history and the sender's record.
    An answer saved with raw JSON, or a question that arrived garbled, is in neither."""
    web, store, tok = web
    bench = Path(__file__).resolve().parent.parent / "bench" / "results"
    store.save_recipe(tok, {"token": tok, "video_id": "Gynu6NydVJQ", "video_url": "https://www.youtube.com/watch?v=Gynu6NydVJQ",
                            "english": json.loads((bench / "extract/3.8-flash/Gynu6NydVJQ.json").read_text(encoding="utf-8")),
                            "sinhala": json.loads((bench / "adapt/4-hydrogen/Gynu6NydVJQ.json").read_text(encoding="utf-8"))})
    from fastapi.testclient import TestClient
    assert web.good_answers(tok) == []
    first = store.add_qa(tok, {"heard_si": "පළමු ප්‍රශ්නය", "answer_si": "පළමු උත්තරය", "by_voice": True})
    store.add_qa(tok, {"asked_text": "දෙවැනි ප්‍රශ්නය", "heard_si": "", "answer_si": "දෙවැනි උත්තරය"})
    store.add_qa(tok, {"heard_si": "බටර්?", "answer_si": LEAKED})  # saved before the fix
    store.add_qa(tok, {"asked_text": "????? ???????", "heard_si": "????? ???????", "answer_si": "ආයෙත් අහන්න."})
    assert [q["answer_si"] for q in web.good_answers(tok)] == ["පළමු උත්තරය", "දෙවැනි උත්තරය"]
    page = TestClient(web.app).get(f"/h/{tok}").text
    assert "පළමු උත්තරය" in page and "දෙවැනි ප්‍රශ්නය" in page and f"/r/{tok}/qa/{first}.mp3" in page
    assert "Format strictly" not in page and "????? ???????" not in page
    cook = TestClient(web.app).get(f"/r/{tok}").text
    assert "පළමු උත්තරය" not in cook  # the cook's page shows an answer when it is asked, not a list of old ones


def test_question_ids_are_never_reused(web):
    web, store, tok = web
    ids = [store.add_qa(tok, {"answer_si": "a"}) for _ in range(3)]
    log = [q for q in store.qa_log(tok) if q["id"] != 2]
    store._write(store.rdir(tok) / "qa.json", log)
    assert store.add_qa(tok, {"answer_si": "b"}) == max(ids) + 1


def test_clip_links_change_when_a_recipe_is_made_again(web):
    """Clips are cached for a year under fixed names, so the link must change when the audio does."""
    import os
    web, store, tok = web
    recipe = {"audio": {"intro": "intro.mp3", "all": "all.mp3", "steps": {"1": "step-1.mp3"}}}
    path = store.rdir(tok) / "recipe.json"
    os.utime(path, (1000, 1000))
    first = web.with_fresh_audio(tok, recipe)["audio"]
    assert first == {"intro": "intro.mp3?v=1000", "all": "all.mp3?v=1000", "steps": {"1": "step-1.mp3?v=1000"}}
    os.utime(path, (2000, 2000))
    assert web.with_fresh_audio(tok, recipe)["audio"]["steps"]["1"] == "step-1.mp3?v=2000"
    assert recipe["audio"]["intro"] == "intro.mp3"  # the stored recipe is left alone
    assert web.with_fresh_audio(tok, {"sinhala": {}}) == {"sinhala": {}}


# ---------- English translation of the answer, for helpers who don't read Sinhala ----------

def test_english_translation_is_returned_and_does_not_cause_a_retry(monkeypatch):
    seen = fake_model(monkeypatch, Reply(parsed=qa.Answer(
        answer_si="කඩල ග්‍රෑම් 250ක් ගන්න.", speech_si="කඩල ග්‍රෑම් 250ක් ගන්න.",
        answer_en="Take 250 g of chickpeas (Hummus base).")))
    out = qa.answer(RECIPE, text="කඩල කීයද?")
    assert len(seen) == 1  # English in answer_en is expected, not a reason to ask again
    assert out["answer_en"] == "Take 250 g of chickpeas (Hummus base)."  # English glosses are not stripped here
    assert "answer_en" in qa.Answer.model_json_schema()["properties"]
    assert "answer_en" in qa.SYSTEM


def test_english_translation_with_json_is_dropped_without_a_retry(monkeypatch):
    seen = fake_model(monkeypatch, Reply(parsed=qa.Answer(
        answer_si="ඔව්.", speech_si="ඔව්.", answer_en='Yes. {"answer_si": "ඔව්."}')))
    out = qa.answer(RECIPE, text="හරිද?")
    assert len(seen) == 1 and out["answer_en"] == "" and out["answer_si"] == "ඔව්."


def test_missing_english_translation_is_fine(monkeypatch):
    fake_model(monkeypatch, Reply(parsed=qa.Answer(answer_si="ඔව්.", speech_si="ඔව්.")))
    assert qa.answer(RECIPE, text="හරිද?")["answer_en"] == ""
    fake_model(monkeypatch, Reply(text="ඔව්, හරි."))  # plain text, no JSON at all
    assert qa.answer(RECIPE, text="හරිද?")["answer_en"] == ""


def test_salvage_keeps_the_english_translation():
    raw = 'Here: {"answer_si": "තෙල් දාන්න", "speech_si": "තෙල් දාන්න", "answer_en": "Add oil"}'
    assert qa.salvage(raw)["answer_en"] == "Add oil"
    assert qa.salvage('{"answer_si": "තෙල් දාන්න", "answer_en": "Add oil", "speech_si": "තෙල්')["answer_en"] == "Add oil"
    assert qa.salvage('{"answer_si": "තෙල් දාන්න"}')["answer_en"] == ""


def test_ask_returns_and_stores_the_english_translation(web, monkeypatch):
    web, store, tok = web
    store.save_recipe(tok, RECIPE)
    fake_model(monkeypatch, Reply(parsed=qa.Answer(answer_si="ඔව්.", speech_si="ඔව්.", answer_en="Yes.")))
    monkeypatch.setattr(web, "ensure_qa_audio", lambda *a: threading.Event())
    from fastapi.testclient import TestClient
    r = TestClient(web.app).post(f"/r/{tok}/ask", data={"text": "හරිද?"})
    assert r.status_code == 200 and r.json()["answer_en"] == "Yes."
    assert store.qa_log(tok)[-1]["answer_en"] == "Yes."


def test_answers_stored_before_the_translation_still_work(web, monkeypatch):
    web, store, tok = web
    store.add_qa(tok, {"heard_si": "පළමු ප්‍රශ්නය", "answer_si": "පළමු උත්තරය", "speech_si": "පළමු උත්තරය"})
    assert [q["answer_si"] for q in web.good_answers(tok)] == ["පළමු උත්තරය"]
    seen = fake_model(monkeypatch, Reply(parsed=qa.Answer(answer_si="ඔව්.", speech_si="ඔව්.", answer_en="Yes.")))
    out = qa.answer(RECIPE, text="හරිද?", history=web.good_answers(tok))
    assert out["answer_en"] == "Yes." and len(seen[0]["contents"]) == 5  # the old answer is history
    from fastapi.testclient import TestClient
    assert TestClient(web.app).get(f"/r/{tok}").status_code == 200


# ---------- English of the question ----------

def test_question_en_is_returned_and_english_there_never_retries(monkeypatch):
    seen = fake_model(monkeypatch, Reply(parsed=qa.Answer(
        answer_si="ඔව්.", speech_si="ඔව්.", answer_en="Yes.", question_en="Is it ready?")))
    out = qa.answer(RECIPE, text="හරිද?")
    assert len(seen) == 1 and out["question_en"] == "Is it ready?" and out["heard_si"] == "හරිද?"
    assert "question_en" in qa.Answer.model_json_schema()["properties"] and "question_en" in qa.SYSTEM
    fake_model(monkeypatch, Reply(parsed=qa.Answer(answer_si="ඔව්.", speech_si="ඔව්.", question_en='{"x": 1}')))
    assert qa.answer(RECIPE, text="හරිද?")["question_en"] == ""


def test_missing_question_en_is_fine(monkeypatch):
    fake_model(monkeypatch, Reply(parsed=qa.Answer(answer_si="ඔව්.", speech_si="ඔව්.")))
    assert qa.answer(RECIPE, text="හරිද?")["question_en"] == ""
    fake_model(monkeypatch, Reply(text="ඔව්, හරි."))
    assert qa.answer(RECIPE, text="හරිද?")["question_en"] == ""
    assert qa.salvage('x {"answer_si": "ඔව්", "question_en": "Ready?"}')["question_en"] == "Ready?"
    assert qa.salvage('{"answer_si": "ඔව්", "question_en": "Ready?", "speech_si": "ඔ')["question_en"] == "Ready?"
    assert qa.salvage('{"answer_si": "ඔව්"}')["question_en"] == ""


def test_ask_returns_and_stores_the_question_in_english(web, monkeypatch):
    web, store, tok = web
    store.save_recipe(tok, RECIPE)
    fake_model(monkeypatch, Reply(parsed=qa.Answer(answer_si="ඔව්.", speech_si="ඔව්.", question_en="Is it right?")))
    monkeypatch.setattr(web, "ensure_qa_audio", lambda *a: threading.Event())
    from fastapi.testclient import TestClient
    r = TestClient(web.app).post(f"/r/{tok}/ask", data={"text": "හරිද?"})
    assert r.status_code == 200 and r.json()["question_en"] == "Is it right?"
    assert store.qa_log(tok)[-1]["question_en"] == "Is it right?"
