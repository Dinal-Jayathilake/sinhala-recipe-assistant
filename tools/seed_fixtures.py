"""Build a local DATA_DIR from CLI review output so the web app can be run and screenshotted offline.

    python tools/seed_fixtures.py data/review /tmp/sra-data

Each <vid>.json (+ <vid>/audio/*.mp3) becomes recipes/<token>/{status,recipe}.json + audio/.
Tokens are fixed ("fx-<video id>") so screenshots and tests can link to them.
Two extra entries show the in-progress and error states.
"""
from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path


def main(src: Path, dst: Path) -> None:
    dst.mkdir(parents=True, exist_ok=True)
    idx = {}
    now = time.time()
    for i, f in enumerate(sorted(src.glob("*.json"))):
        r = json.loads(f.read_text())
        vid = r["video_id"]
        tok = f"fx-{vid}"
        d = dst / "recipes" / tok
        (d / "audio").mkdir(parents=True, exist_ok=True)
        r["token"] = tok
        r.setdefault("created", now - 3600 * (i + 1))
        (d / "recipe.json").write_text(json.dumps(r, ensure_ascii=False, indent=1))
        (d / "status.json").write_text(json.dumps(
            {"state": "done", "message": "Ready", "started": now - 3600 * (i + 1) - 120, "updated": now - 3600 * (i + 1)}))
        qa = src / vid / "qa.json"
        if qa.exists():
            shutil.copy(qa, d / "qa.json")
        audio = src / vid / "audio"
        if audio.exists():
            for mp3 in audio.glob("*.mp3"):
                shutil.copy(mp3, d / "audio" / mp3.name)
        idx[vid] = tok
    for vid, state, msg, ago in [("PENDING0001", "adapting", "Writing the Sinhala recipe", 40),
                                 ("FAILED00001", "error", "This video doesn't look like a cooking recipe.", 7200)]:
        tok = f"fx-{vid}"
        d = dst / "recipes" / tok
        d.mkdir(parents=True, exist_ok=True)
        (d / "status.json").write_text(json.dumps({"state": state, "message": msg, "started": now - ago - 30,
                                                   "updated": now - ago}))
        idx[vid] = tok
    (dst / "index.json").write_text(json.dumps(idx, indent=1))
    print(f"seeded {len(idx)} entries into {dst}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
