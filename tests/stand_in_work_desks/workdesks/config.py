import json
import os
from pathlib import Path
from types import SimpleNamespace


def data_dir() -> Path:
    return Path(os.environ["WORKDESKS_DATA"])


def desk(slug: str) -> SimpleNamespace:
    return SimpleNamespace(slug=slug, port=json.loads((data_dir() / "desks.json").read_text())[slug])
