"""Configuration loading (YAML/JSON, deep-merged over config/default.yaml)."""
from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import yaml

PKG_DIR = Path(__file__).resolve().parent
FRC_DIR = PKG_DIR.parent
CONFIG_DIR = PKG_DIR / "config"
DEFAULT_CONFIG = CONFIG_DIR / "default.yaml"
DEFAULT_RULES = CONFIG_DIR / "feedback_rules.yaml"
DATA_DIR = FRC_DIR / "data"
CACHE_DIR = PKG_DIR / ".cache"
OUTPUT_DIR = FRC_DIR / "analyzer_output"


def _load_file(path: Path) -> dict[str, Any]:
    text = Path(path).read_text(encoding="utf-8")
    if str(path).endswith(".json"):
        return json.loads(text)
    return yaml.safe_load(text) or {}


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    cfg = _load_file(DEFAULT_CONFIG)
    if path:
        cfg = deep_merge(cfg, _load_file(Path(path)))
    return cfg


def load_rules(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    name = cfg.get("feedback", {}).get("rules_file", "feedback_rules.yaml")
    p = Path(name)
    if not p.is_absolute():
        p = CONFIG_DIR / p if (CONFIG_DIR / p).exists() else p
    return _load_file(p).get("rules", [])
