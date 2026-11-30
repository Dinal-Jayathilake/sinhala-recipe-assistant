"""Offline tests for the page furniture: clip lengths read from MP3 headers, seek bars and the ways back."""
import json
from pathlib import Path

import pytest

from app import ui

# MPEG-1 layer III, 128 kbit/s, 44.1 kHz, joint stereo, no padding: 417-byte frames of 1152 samples.
HEADER = bytes([0xFF, 0xFB, 0x90, 0x64])
FRAME = 417


def frames(n: int, first: bytes = b"") -> bytes:
    head = HEADER + first
    return head + bytes(FRAME - len(head)) + (HEADER + bytes(FRAME - 4)) * (n - 1)


def test_clip_length_comes_from_the_info_frame_count(tmp_path):
    info = bytes(32) + b"Info" + (1).to_bytes(4, "big") + (200).to_bytes(4, "big")  # 200 frames, after the side info
    id3 = b"ID3\x04\x00\x00\x00\x00\x00\x0a" + bytes(10)                             # a 10-byte tag in front
    p = tmp_path / "info.mp3"
    p.write_bytes(id3 + frames(20, info))
    assert ui.mp3_seconds(p) == pytest.approx(200 * 1152 / 44100)


def test_clip_length_without_a_header_frame_is_size_over_bitrate(tmp_path):
    p = tmp_path / "cbr.mp3"
    p.write_bytes(frames(100))
    assert ui.mp3_seconds(p) == pytest.approx(100 * 1152 / 44100, rel=0.01)


def test_unreadable_clip_has_no_length(tmp_path):
    (tmp_path / "junk.mp3").write_bytes(b"ID3fake")
    assert ui.mp3_seconds(tmp_path / "junk.mp3") is None
    assert ui.mp3_seconds(tmp_path / "missing.mp3") is None


def test_seek_bar_is_a_labelled_range_with_both_times():
    html = str(ui.seek_bar("/r/t/a/step-1.mp3", "Step 1", 71.4))
    assert 'type="range"' in html and 'aria-label="Step 1"' in html and 'data-seek="/r/t/a/step-1.mp3"' in html
    assert ">0:00<" in html and ">1:11<" in html and 'max="71.40"' in html
    assert ">–:––<" in str(ui.seek_bar("qa:3", "Answer"))  # length not known yet


@pytest.fixture
def site(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("APP_PASSWORD", "")
    import importlib
    from app import store, web
    importlib.reload(store)
    importlib.reload(web)
    tok = "ui-test"
    bench = Path(__file__).resolve().parent.parent / "bench" / "results"
    si = json.loads((bench / "adapt/4-hydrogen/Gynu6NydVJQ.json").read_text())
    audio = {"intro": "intro.mp3", "steps": {str(s["n"]): f"step-{s['n']}.mp3" for s in si["steps"]}}
    store.save_recipe(tok, {"token": tok, "video_id": "Gynu6NydVJQ", "video_url": "https://www.youtube.com/watch?v=Gynu6NydVJQ",
                            "english": json.loads((bench / "extract/3.8-flash/Gynu6NydVJQ.json").read_text()),
                            "sinhala": si, "audio": audio, "checks": {"passed": True, "remaining_problems": [], "fix_rounds": 0},
                            "models": {"extract": "x", "adapt": "y"}, "seconds": 100, "cost_usd": 0.1})
    store.set_status(tok, "done", "Ready")
    (store.rdir(tok) / "audio").mkdir(parents=True, exist_ok=True)
    (store.rdir(tok) / "audio" / "intro.mp3").write_bytes(frames(100))
    from fastapi.testclient import TestClient
    return TestClient(web.app), tok, len(si["steps"])


def test_chef_page_has_a_seek_bar_per_clip_and_a_way_back_to_the_top(site):
    client, tok, n = site
    page = client.get(f"/r/{tok}").text
    assert page.count('class="seek"') == 1 + n                      # the ingredients clip and every step
    assert 'data-seek="/r/ui-test/a/intro.mp3' in page and ">0:03<" in page   # length read from the file
    assert 'data-to-top hidden aria-label="උඩටම යන්න"' in page
    assert page.count("data-play") == 1 + n                          # the play links still work without JavaScript
    assert "/static/seek.js" in page


def test_review_page_says_where_back_goes_and_has_seek_bars(site):
    client, tok, n = site
    page = client.get(f"/h/{tok}").text
    assert 'aria-label="All recipes"' in page and 'class="round"' in page   # back arrow; the round copy-link button
    assert page.count('class="seek"') == n and "Back to top" in page and "/static/seek.js" in page


def test_cook_page_is_sinhala_by_default_with_three_views_and_no_earlier_answers(site):
    client, tok, n = site
    page = client.get(f"/r/{tok}").text
    assert '<html lang="si"' in page
    for view in ("home", "step", "done"):
        assert f'data-view="{view}"' in page
    assert "උයන්න පටන් ගන්න" in page and "ප්‍රශ්නයක් අහන්න…" in page and "රසට කන්න!" in page
    assert page.count("<li class=\"step") == n and 'class="appbar' in page and 'class="langsw"' in page
    assert "data-qa-list" not in page and "data-ask-type" not in page   # no answers list, no keyboard toggle
    assert "data-theme-toggle" in page and "Start cooking" not in page
    assert "SRA Flair" not in page and "f-flair" not in page and 'class="hi' not in page
    assert 'window.SRA = {' in page and '"start": ' in page   # the strings table reaches chef.js as JSON


def test_cook_page_in_english_from_the_cookie(site):
    client, tok, n = site
    client.cookies.set("lang", "en")
    page = client.get(f"/r/{tok}").text
    from app import store
    r = store.get_recipe(tok)
    en_step = next(s["text"] for s in r["english"]["steps"] if s.get("text"))
    assert '<html lang="en"' in page
    assert "Start cooking" in page and "Ask a question…" in page and "Listen to the ingredients" in page
    assert "Enjoy!" in page and "Step 1 of " + str(n) in page
    assert en_step.split()[0] in page and "උයන්න පටන් ගන්න" not in page.split("<script>window.SRA")[0]
    assert r["english"]["title"] in page


def test_lang_query_sets_the_cookie(site):
    client, tok, _ = site
    resp = client.get(f"/r/{tok}?lang=en")
    assert '<html lang="en"' in resp.text and "lang=en" in resp.headers.get("set-cookie", "")
    assert '<html lang="si"' in client.get(f"/r/{tok}?lang=si").text
    client.cookies.set("lang", "si")
    assert "Start cooking" not in client.get(f"/r/{tok}?lang=xx").text
