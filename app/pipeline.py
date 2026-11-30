"""Extract -> adapt -> check. Voice is added in a later stage."""
from __future__ import annotations

import json
import logging
import re
import time
from pathlib import Path
from typing import Optional

from google.genai import types

from . import checks, obs, prompts
from .gemini import Usage, generate, parse
from .schemas import Extraction, RecipeSi
from .units import conversion_table


YT_ID = re.compile(r"(?:v=|youtu\.be/|shorts/|embed/)([A-Za-z0-9_-]{11})")


def video_id(url: str) -> str:
    m = YT_ID.search(url)
    if not m:
        raise ValueError("That doesn't look like a YouTube video link.")
    return m.group(1)


def canonical_url(url: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id(url)}"


def extract(url: str, usage: Usage) -> tuple[Extraction, str]:
    contents = types.Content(role="user", parts=[
        types.Part(file_data=types.FileData(file_uri=canonical_url(url), mime_type="video/*")),
        types.Part(text="Extract the recipe from this video."),
    ])
    resp, model = generate("extract", contents, schema=Extraction, system=prompts.EXTRACT, usage=usage,
                           config_extra={"media_resolution": types.MediaResolution.MEDIA_RESOLUTION_LOW})
    ex = parse(resp, Extraction)
    problems = checks.check_extraction(ex)
    if problems:
        obs.event("checks_failed", stage="extract", round=0, problems=problems[:40], count=len(problems))
        fix_contents = [contents, types.Content(role="model", parts=[types.Part(text=resp.text)]),
                        types.Content(role="user", parts=[types.Part(text=prompts.FIX.format(problems="\n".join(problems)))])]
        resp, model = generate("extract-fix", fix_contents, schema=Extraction, system=prompts.EXTRACT, usage=usage,
                               config_extra={"media_resolution": types.MediaResolution.MEDIA_RESOLUTION_LOW})
        ex = parse(resp, Extraction)
    return ex, model


def adapt(ex: Extraction, usage: Usage, max_fixes: int = 2) -> tuple[RecipeSi, str, list[str], int]:
    table = conversion_table(ex)
    brief = {
        "recipe": ex.model_dump(mode="json", exclude={"left_out"}),
        "metric_conversions": table["ingredients"],
        "step_temperatures_celsius": table["step_temperatures_c"],
    }
    history = [types.Content(role="user", parts=[types.Part(text=json.dumps(brief, ensure_ascii=False))])]
    rounds = 0
    resp, model = generate("adapt", history, schema=RecipeSi, system=prompts.ADAPT, usage=usage)
    r = parse(resp, RecipeSi)
    problems = checks.run_all(ex, r, table)
    while problems and rounds < max_fixes:
        obs.event("checks_failed", stage="adapt", round=rounds, problems=problems[:40], count=len(problems))
        rounds += 1
        history += [types.Content(role="model", parts=[types.Part(text=resp.text)]),
                    types.Content(role="user", parts=[types.Part(text=prompts.FIX.format(problems="\n".join(problems[:40])))])]
        resp, model = generate(f"adapt-fix{rounds}", history, schema=RecipeSi, system=prompts.ADAPT, usage=usage)
        r = parse(resp, RecipeSi)
        problems = checks.run_all(ex, r, table)
    if problems:
        obs.event("checks_still_failing", level=logging.WARNING, stage="adapt", round=rounds,
                  problems=problems[:40], count=len(problems))
    mirror = checks.check_english_mirror(r)
    if mirror:
        obs.event("english_mirror_differs", level=logging.WARNING, problems=mirror[:40], count=len(mirror))
    return r, model, problems, rounds


def run(url: str, out_dir: Optional[Path] = None, voice: bool = False) -> dict:
    usage = Usage()
    t0 = time.time()
    ex, ex_model = extract(url, usage)
    if not ex.is_recipe:
        raise ValueError("This video doesn't look like a recipe.")
    si, si_model, remaining, rounds = adapt(ex, usage)
    result = {
        "video_id": video_id(url),
        "video_url": canonical_url(url),
        "english": ex.model_dump(mode="json"),
        "sinhala": si.model_dump(mode="json"),
        "checks": {"passed": not remaining, "remaining_problems": remaining, "fix_rounds": rounds},
        "models": {"extract": ex_model, "adapt": si_model},
        "usage": usage.calls,
        "cost_usd": usage.total_usd(),
        "seconds": round(time.time() - t0, 1),
    }
    if voice and out_dir:
        from .voice import voice_recipe
        result["audio"] = voice_recipe(result["sinhala"], out_dir / result["video_id"] / "audio", usage)
        result["cost_usd"] = usage.total_usd()
        result["usage"] = usage.calls
        result["seconds"] = round(time.time() - t0, 1)
    if out_dir:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / f"{result['video_id']}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
    return result
