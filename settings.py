"""Remembers settings between sessions, in a small JSON file."""

import json
import os
from pathlib import Path


def default_path():
    base = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(base) / "cosmic-wimpout" / "settings.json"


def load(path):
    """The saved settings, or an empty dict if there are none that can be read."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save(path, data):
    """Write via a temporary file, so a crash can't leave half a file behind."""
    path = Path(path)
    temporary = path.with_suffix(".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        temporary.replace(path)
    except OSError as error:
        print(f"Couldn't save settings: {error}")
