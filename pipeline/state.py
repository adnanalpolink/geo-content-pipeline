"""Run-state tracking for resumability.

Each article run gets output/<slug>/run_state.json recording, per stage, its
completion status and a hash of the inputs that produced it. On rerun, the
orchestrator skips any stage whose recorded input hash still matches current
inputs and whose output file still exists — this is what lets a crash mid-run
resume instead of restarting (and avoids re-billing DataForSEO/LLM calls).
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path


def hash_inputs(*parts: str) -> str:
    raw = "\x1f".join(parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


@dataclass
class StageRecord:
    status: str  # "complete" | "failed"
    output_file: str
    input_hash: str
    error: str | None = None


@dataclass
class RunState:
    output_dir: Path
    stages: dict[str, StageRecord] = field(default_factory=dict)

    @property
    def _path(self) -> Path:
        return self.output_dir / "run_state.json"

    @classmethod
    def load(cls, output_dir: Path) -> "RunState":
        state = cls(output_dir=output_dir)
        path = state._path
        if path.exists():
            raw = json.loads(path.read_text(encoding="utf-8"))
            state.stages = {
                name: StageRecord(**record) for name, record in raw.get("stages", {}).items()
            }
        return state

    def save(self) -> None:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        payload = {"stages": {name: vars(r) for name, r in self.stages.items()}}
        self._path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def is_complete(self, stage: str, input_hash: str, force: bool = False) -> bool:
        if force:
            return False
        record = self.stages.get(stage)
        if not record or record.status != "complete" or record.input_hash != input_hash:
            return False
        return (self.output_dir / record.output_file).exists()

    def mark_complete(self, stage: str, output_file: str, input_hash: str) -> None:
        self.stages[stage] = StageRecord(
            status="complete", output_file=output_file, input_hash=input_hash
        )
        self.save()

    def mark_failed(self, stage: str, input_hash: str, error: str) -> None:
        self.stages[stage] = StageRecord(
            status="failed", output_file="", input_hash=input_hash, error=error
        )
        self.save()
