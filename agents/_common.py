"""Shared helpers for agent modules: prompt loading and per-agent model
resolution from config.yaml's tiered `models` section."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

_PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"


@lru_cache(maxsize=None)
def load_prompt(name: str) -> str:
    path = _PROMPTS_DIR / f"{name}.md"
    if not path.exists():
        raise FileNotFoundError(f"Missing prompt file: {path}")
    return path.read_text(encoding="utf-8")


def get_model(config: dict, agent_name: str) -> str:
    models_cfg = config.get("models", {})
    tier = models_cfg.get("agent_overrides", {}).get(agent_name)
    if tier is None:
        raise ValueError(f"No model tier configured for agent '{agent_name}' in config.yaml")
    model_id = models_cfg.get(tier)
    if not model_id:
        raise ValueError(f"Model tier '{tier}' referenced by '{agent_name}' has no entry in config.yaml")
    return model_id
