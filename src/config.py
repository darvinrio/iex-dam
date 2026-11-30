"""Repository configuration, loaded once from the root ``config.toml``.

The file is located by walking up from this module, and every path inside it is
resolved against the repository root, so nothing here depends on the working
directory the process happens to be started from.

A missing or malformed ``config.toml`` is a hard startup error: there are no
in-code fallbacks for values that belong in configuration.
"""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

CONFIG_NAME = "config.toml"


def _locate(start: Path) -> Path:
    for directory in (start, *start.parents):
        candidate = directory / CONFIG_NAME
        if candidate.is_file():
            return candidate
    raise RuntimeError(f"{CONFIG_NAME} not found in {start} or any of its parents")


def _load(path: Path) -> dict[str, Any]:
    try:
        with path.open("rb") as handle:
            return tomllib.load(handle)
    except tomllib.TOMLDecodeError as exc:
        raise RuntimeError(f"{path} is not valid TOML: {exc}") from exc


CONFIG_PATH = _locate(Path(__file__).resolve().parent)
REPO_ROOT = CONFIG_PATH.parent
CONFIG = _load(CONFIG_PATH)


def _table(dotted: str) -> dict[str, Any]:
    node: Any = CONFIG
    for part in dotted.split("."):
        if not isinstance(node, dict) or part not in node:
            raise RuntimeError(f"{CONFIG_PATH}: missing [{dotted}] section")
        node = node[part]
    if not isinstance(node, dict):
        raise RuntimeError(f"{CONFIG_PATH}: [{dotted}] must be a table")
    return node


def _required(dotted: str, key: str) -> Any:
    table = _table(dotted)
    if key not in table:
        raise RuntimeError(f"{CONFIG_PATH}: missing {key!r} in [{dotted}]")
    return table[key]


def _repo_path(dotted: str, key: str) -> Path:
    value = _required(dotted, key)
    if not isinstance(value, str) or not value.strip():
        raise RuntimeError(f"{CONFIG_PATH}: [{dotted}] {key} must be a non-empty string")
    return (REPO_ROOT / value).resolve()


def _number(dotted: str, key: str) -> float:
    value = _required(dotted, key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise RuntimeError(f"{CONFIG_PATH}: [{dotted}] {key} must be a number")
    if value <= 0:
        raise RuntimeError(f"{CONFIG_PATH}: [{dotted}] {key} must be positive")
    return float(value)


DATA_DIR = _repo_path("paths", "data_dir")
BRONZE_DIR = _repo_path("paths", "bronze_dir")
SILVER_DIR = _repo_path("paths", "silver_dir")

IEX_TIMEOUT_SECONDS = _number("ingest.iex", "timeout_seconds")
GRID_TIMEOUT_SECONDS = _number("ingest.grid", "timeout_seconds")
IEX_STATE_TIMEOUT_SECONDS = _number("ingest.iex_state", "timeout_seconds")
