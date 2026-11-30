"""The sender's pages: the ready recipe page, the remake state, the home list and removing a recipe."""
import re
import time

import pytest
from fastapi.testclient import TestClient

RECIPE = {
    "token": "tk-send", "video_id": "abcdefghijk", "video_url": "https://www.youtube.com/watch?v=abcdefghijk",
    "english": {"title": "Easy Garlic Bread", "servings": 8, "total_minutes": 25, "tips": ["Use a serrated knife."],
                "gaps": ["Salt amount"], "left_out": [],
                "ingredients": [{"id": "i1", "name": "garlic", "quantity_text": "4 cloves", "source": "spoken"},
                                {"id": "i2", "name": "salt", "quantity_text": "1/4 tsp", "source": "estimated"}],
                "steps": [{"text": "Heat the oven."}, {"text": "Cut the bread."}]},
    "sinhala": {"title_si": "සුදු ලූනු පාන්", "tips_si": ["දැති පිහියක් ගන්න."],
                "ingredients": [{"id": "i1", "name_si": "සුදු ලූනු", "amount_si": "බික් 4"},
                                {"id": "i2", "name_si": "ලුණු", "amount_si": "තේ හැඳි 1/4", "estimated": True}],
                "steps": [{"n": 1, "text_si": "ඕවන් එක රත් කරන්න."}, {"n": 2, "text_si": "පාන් කපන්න."}]},
    "audio": {"intro": "intro.mp3", "steps": {"1": "step-1.mp3", "2": "step-2.mp3"}},
    "checks": {"passed": True, "remaining_problems": [], "fix_rounds": 0},
    "models": {"extract": "model-x", "adapt": "model-y"}, "seconds": 140, "cost_usd": 0.1234, "created": 1,
}


@pytest.fixture
def site(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("APP_PASSWORD", "")
    import importlib
    from app import store, web
    importlib.reload(store)
    importlib.reload(web)
    tok = "tk-send"
    store._write(store.DATA / "index.json", {"abcdefghijk": tok})
    store.save_recipe(tok, dict(RECIPE))
    store.set_status(tok, "done", "Ready")
    store.add_qa(tok, {"heard_si": "පාස්ලි නැත්නම්?", "question_en": "No parsley?", "answer_si": "කොත්තමල්ලි දාන්න.",
                       "answer_en": "Use coriander.", "by_voice": True})
    (store.rdir(tok) / "audio").mkdir(parents=True, exist_ok=True)
    (store.rdir(tok) / "audio" / "step-1.mp3").write_bytes(b"ID3fake")
    return TestClient(web.app), web, store, tok


def test_ready_page_has_the_send_card_and_no_cost_or_how_it_was_made(site):
    client, _, _, tok = site
    page = client.get(f"/h/{tok}").text
    assert "Send it to the cook" in page and "Share on WhatsApp" in page and 'class="round"' in page
    assert "Open the recipe page" in page and f"/r/{tok}" in page
    assert "Ready to share" in page or "Updated just now" in page
    assert "25 min" in page and "Serves 8" in page
    assert "How it was made" not in page and "$0.123" not in page and "Made in" not in page
    assert "chef" not in re.sub(r"(?s)<script.*?</script>", "", page).lower()  # user-facing text says "the cook"
    assert 'aria-label="More actions"' in page and "Remove recipe" in page and "Make it again" in page
    assert "Remove this recipe?" in page and "Make this recipe again?" in page and f'action="/h/{tok}/delete"' in page


def test_ready_page_accordions(site):
    client, _, _, tok = site
    page = client.get(f"/h/{tok}").text
    for sec in ("ingredients", "steps", "tips", "gaps", "questions"):
        assert f'<details class="acc" id="{sec}">' in page
    assert "2 items, 1 estimated" in page and "2 steps, each with a Sinhala clip" in page
    assert page.count("From the video") == 3 and page.count("For the cook") == 3
    assert "1 so far, the last one" in page and "No parsley?" in page and "Use coriander." in page
    assert f"/r/{tok}/qa/1.mp3" in page and page.count("data-play") == 3


def test_updated_just_now_only_right_after_finishing(site, monkeypatch):
    client, _, store, tok = site
    assert "Updated just now" in client.get(f"/h/{tok}").text
    st = store.get_status(tok)
    st["updated"] = time.time() - 3600
    store._write(store.rdir(tok) / "status.json", st)
    page = client.get(f"/h/{tok}").text
    assert "Updated just now" not in page and "Ready to share" in page


def test_remake_state_shows_the_title_and_the_stages(site):
    client, _, store, tok = site
    store.set_status(tok, "voicing", "Recording the Sinhala audio")
    page = client.get(f"/h/{tok}").text
    assert "Easy Garlic Bread" in page and "සුදු ලූනු පාන්" in page
    assert "Making it again" in page and "the current version keeps working" in page
    for name in ("Watching the video", "Writing the Sinhala recipe", "Recording the audio", "Ready to share"):
        assert name in page
    assert 'data-remake' in page and "Open the current recipe page" in page
    assert "Share on WhatsApp" not in page and "pot-art" not in page  # no pot: that is the first make
    assert "data-elapsed" in page and "so far" in page  # how long it has been going


def test_first_make_keeps_the_progress_page(site):
    client, _, store, _ = site
    store.set_status("new-one", "adapting", "Writing")
    page = client.get("/h/new-one").text
    assert "Making your Sinhala recipe" in page and "data-elapsed" in page and "data-remake" not in page


def test_home_lists_a_recipe_being_made_again(site):
    client, _, store, tok = site
    store.set_status(tok, "voicing", "Recording the Sinhala audio")
    page = client.get("/").text
    assert "Easy Garlic Bread" in page and "Making it again · Recording the audio" in page
    store.set_status(tok, "done", "Ready")
    page = client.get("/").text
    assert "Ready to share · " in page and 'class="tagline"' in page


def test_home_failed_row_gives_a_short_reason(site):
    client, _, store, _ = site
    store._write(store.DATA / "index.json", {**store.index(), "zzzzzzzzzzz": "bad-one"})
    store.set_status("bad-one", "error", "This video doesn't look like a cooking recipe.")
    assert "Didn't work · not a recipe" in client.get("/").text


def test_login_headline_has_no_serif_line(site):
    client, *_ = site
    page = client.get("/login").text
    assert 'class="plain">Then paste a video.' in page and "tagline" not in page


def test_delete_removes_the_folder_and_the_index_entry(site):
    client, _, store, tok = site
    r = client.post(f"/h/{tok}/delete", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/?removed=1"
    assert not store.rdir(tok).exists() and tok not in store.index().values()
    assert "Recipe removed" in client.get("/?removed=1").text
    assert client.get(f"/h/{tok}").status_code == 404
    assert client.post(f"/h/{tok}/delete", follow_redirects=False).status_code == 404


def test_delete_is_refused_while_the_job_runs(site):
    client, web, store, tok = site
    web._running.add(tok)
    try:
        r = client.post(f"/h/{tok}/delete", follow_redirects=False)
    finally:
        web._running.discard(tok)
    assert r.status_code == 303 and r.headers["location"] == f"/h/{tok}?busy=1"
    assert store.rdir(tok).exists() and tok in store.index().values()
    assert "being made right now" in client.get(f"/h/{tok}?busy=1").text


def test_delete_needs_auth(site, monkeypatch):
    client, web, store, tok = site
    monkeypatch.setattr(web, "PASSWORD", "secret")
    r = client.post(f"/h/{tok}/delete", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("/login")
    assert store.rdir(tok).exists()


def test_delete_rejects_odd_tokens(site):
    client, *_ = site
    assert client.post("/h/..%2F..%2Fx/delete", follow_redirects=False).status_code == 404


def test_delete_recipe_falls_back_to_unlinking_files(site, monkeypatch):
    _, _, store, tok = site
    def broken(_):
        raise OSError("not supported on this mount")
    monkeypatch.setattr(store.shutil, "rmtree", broken)
    assert store.delete_recipe(tok) is True
    assert not store.rdir(tok).exists()


def test_a_failed_entry_can_be_removed_too(site):
    client, _, store, _ = site
    store.set_status("failedtok", "error", "This video doesn't look like a cooking recipe.")
    page = client.get("/h/failedtok").text
    assert 'data-open="remove"' in page and "Remove from the list" in page and 'action="/h/failedtok/delete"' in page
    assert 'data-open="remake"' not in page
    assert client.post("/h/failedtok/delete", follow_redirects=False).headers["location"] == "/?removed=1"
    assert store.get_status("failedtok") is None
