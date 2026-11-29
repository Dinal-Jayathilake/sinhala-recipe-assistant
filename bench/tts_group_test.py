"""Can one TTS request voice several steps, then be cut back into per-step clips? (cuts requests per recipe)

One call reads K steps separated by "[long pause]" tags; the PCM is split at the K-1 longest silences; each piece
is checked by duration share and by an STT round trip against its own step and its neighbours.

    BENCH_ENV_FILE=../build/.env python3 -m bench.tts_group_test <tts-model>
"""
from __future__ import annotations

import json
import sys
import time

import numpy as np

from bench.common import SCRATCH, load, load_key, record, reference, save

load_key()

from google.genai import types  # noqa: E402

from app import voice  # noqa: E402
from app.gemini import Usage, generate  # noqa: E402
from app.numbers_si import spell_out  # noqa: E402
from bench.stt import cer, transcribe  # noqa: E402

GROUPS = [("Gynu6NydVJQ", [1, 2, 3, 4]), ("j1iq2hElcSc", [9, 10, 11, 12, 13])]
PAUSE = "[long pause]"


def silences(pcm: bytes, rate: int, frame_s: float = 0.02, min_s: float = 0.25):
    x = np.frombuffer(pcm, dtype="<i2").astype(np.float32)
    n = int(rate * frame_s)
    frames = x[: len(x) // n * n].reshape(-1, n)
    rms = np.sqrt((frames ** 2).mean(axis=1))
    voiced = rms[rms > 0]
    thr = max(150.0, 0.06 * float(np.percentile(voiced, 90))) if len(voiced) else 150.0
    quiet = rms < thr
    runs, start = [], None
    for i, q in enumerate(quiet):
        if q and start is None:
            start = i
        if (not q or i == len(quiet) - 1) and start is not None:
            end = i if not q else i + 1
            if start > 0 and end < len(quiet) and (end - start) * frame_s >= min_s:  # interior silences only
                runs.append((start * frame_s, end * frame_s))
            start = None
    return runs, len(x) / rate


def split(pcm: bytes, rate: int, k: int):
    runs, total = silences(pcm, rate)
    if len(runs) < k - 1:
        return None, {"silences": len(runs), "total_s": round(total, 1)}
    by_len = sorted(runs, key=lambda r: r[1] - r[0], reverse=True)
    chosen = sorted(by_len[: k - 1])
    margin = (min(r[1] - r[0] for r in chosen), (by_len[k - 1][1] - by_len[k - 1][0]) if len(by_len) >= k else 0.0)
    cuts = [0.0] + [(a + b) / 2 for a, b in chosen] + [total]
    pieces = [pcm[int(cuts[i] * rate) * 2: int(cuts[i + 1] * rate) * 2] for i in range(k)]
    return pieces, {"silences": len(runs), "total_s": round(total, 1), "cut_at_s": [round(c, 2) for c in cuts[1:-1]],
                    "shortest_chosen_pause_s": round(margin[0], 2), "longest_other_pause_s": round(margin[1], 2)}


def main(model: str):
    out_rows = load("tts_group_test.json", [])
    for vid, steps in GROUPS:
        si = reference(vid)["sinhala"]
        texts = [spell_out(next(s["speech_si"] for s in si["steps"] if s["n"] == n)) for n in steps]
        prompt = (f"{voice.STYLE} Leave a long silent pause wherever the text says {PAUSE}; never read the tag aloud."
                  f"\n\n" + f"\n{PAUSE}\n".join(texts))
        cfg = {"response_modalities": ["AUDIO"], "speech_config": types.SpeechConfig(
            voice_config=types.VoiceConfig(prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice.VOICE)))}
        u = Usage()
        t = time.time()
        try:
            resp, _ = generate("tts-group", prompt, models=[model], usage=u, config_extra=cfg, attempts_per_model=1)
        finally:
            record(u.calls, f"tts-group/{model}")
        secs = round(time.time() - t, 1)
        part = resp.candidates[0].content.parts[0]
        mt = part.inline_data.mime_type or ""
        rate = int(mt.split("rate=")[1].split(";")[0]) if "rate=" in mt else 24000
        pieces, info = split(part.inline_data.data, rate, len(texts))
        row = {"model": model, "vid": vid, "steps": steps, "seconds": secs, **info, "calls": u.calls}
        if pieces:
            d = SCRATCH / "tts-group" / model / vid
            total_chars = sum(len(x) for x in texts)
            segs = []
            for n, text, pcm in zip(steps, texts, pieces):
                mp3 = d / f"step-{n}.mp3"
                voice._pcm_to_mp3(pcm, mp3, rate)
                hyp = transcribe(mp3, f"stt/tts-group/{model}")
                own = cer(text, hyp)
                others = [cer(o, hyp) for o in texts if o is not text]
                segs.append({"n": n, "audio_s": round(len(pcm) / 2 / rate, 1),
                             "share_ratio": round((len(pcm) / 2 / rate / info["total_s"]) / (len(text) / total_chars), 2),
                             "cer_own": own, "cer_best_other": min(others), "transcript": hyp[:200]})
            row["segments"] = segs
            row["aligned"] = all(s["cer_own"] < s["cer_best_other"] for s in segs)
        print(json.dumps({k: v for k, v in row.items() if k != "calls"}, ensure_ascii=False, indent=1))
        out_rows.append(row)
    save("tts_group_test.json", out_rows)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "gemini-3.8-flash-lite-tts")
