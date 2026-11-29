"""Run the pipeline from the command line: python cli.py <youtube-url> [...]"""
import argparse
import logging
import sys
from pathlib import Path

from dotenv_lite import load_env

load_env()

from app.pipeline import run  # noqa: E402

TEST_VIDEOS = {
    "garlic-bread": "https://www.youtube.com/watch?v=wBFrmiDDIek",
    "aglio-e-olio": "https://www.youtube.com/watch?v=j1iq2hElcSc",
    "roast-chicken": "https://www.youtube.com/watch?v=EhrK8zwg-88",
    "hummus": "https://www.youtube.com/watch?v=Gynu6NydVJQ",
    "shakshuka": "https://www.youtube.com/watch?v=SjCkW-oAFQ8",
}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("urls", nargs="*", help="YouTube links, or test-video names; default: all test videos")
    p.add_argument("--out", default="data/cli")
    p.add_argument("--voice", action="store_true", help="also record the Sinhala audio")
    a = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s", stream=sys.stdout)
    urls = [TEST_VIDEOS.get(u, u) for u in a.urls] or list(TEST_VIDEOS.values())
    for u in urls:
        try:
            r = run(u, Path(a.out), voice=a.voice)
            c = r["checks"]
            print(f"DONE {u} '{r['sinhala']['title_si']}' checks={'PASS' if c['passed'] else 'FAIL'} "
                  f"fixes={c['fix_rounds']} models={r['models']} ${r['cost_usd']} {r['seconds']}s", flush=True)
            for prob in c["remaining_problems"]:
                print("   -", prob, flush=True)
        except Exception as e:
            print(f"FAILED {u}: {e}", flush=True)


if __name__ == "__main__":
    main()
