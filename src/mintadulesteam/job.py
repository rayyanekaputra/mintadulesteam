"""The job file: what a transfer is doing, so an interrupted one can be resumed."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import paths

PENDING, DONE, FAILED = "pending", "done", "failed"


@dataclass
class JobGame:
    appid: str
    name: str
    installdir: str
    src_library: str
    status: str = PENDING
    created_dir: bool = False             # we created the files folder (safe to delete on discard)
    stashed_manifest: str | None = None   # target's old manifest, moved aside during an update
    stashed_path: str = ""                # where that manifest goes back
    files_dir: str = ""                   # target files folder we created
    percent: int = 0


@dataclass
class Job:
    mode: str           # "receive" | "send"
    host: str           # saved host name
    target_library: str
    games: list[JobGame] = field(default_factory=list)

    @property
    def unfinished(self) -> list[JobGame]:
        return [g for g in self.games if g.status != DONE]


def job_file() -> Path:
    return paths.state_dir() / "job.json"


def save(job: Job) -> None:
    f = job_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(asdict(job), indent=2))
    tmp.replace(f)


def load() -> Job | None:
    try:
        d = json.loads(job_file().read_text())
        games = [JobGame(**g) for g in d.pop("games", [])]
        return Job(**d, games=games)
    except (OSError, ValueError, TypeError):
        return None


def clear() -> None:
    job_file().unlink(missing_ok=True)
