"""Load KEY=VALUE lines from .env into os.environ (no dependency)."""
import os
from pathlib import Path


def load_env(path: str = ".env") -> None:
    p = Path(__file__).with_name(path)
    if not p.exists():
        return
    for line in p.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())
