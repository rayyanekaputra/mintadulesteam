"""Copying a batch of games, UI-agnostic.

Follows the failure protocol in AGENTS.md: manifest last, each game stands
alone, auto-retry network drops, job file for resume, stash the old manifest
when updating an installed game.
"""

from __future__ import annotations

import posixpath
import time
from dataclasses import dataclass
from typing import Protocol

from . import errors, job as jobmod, steam, transfer
from .host import Host

RETRY_DELAYS = (5, 15, 30)


class Reporter(Protocol):
    def game_start(self, index: int, total: int, game: steam.Game, updating: bool) -> None: ...
    def progress(self, p: transfer.Progress) -> None: ...
    def retrying(self, attempt: int, total: int, delay: int, reason: str) -> None: ...
    def reconnected(self) -> None: ...
    def game_done(self, game: steam.Game, seconds: float, bytes_sent: int) -> None: ...
    def game_failed(self, game: steam.Game, message: str) -> None: ...
    def wait_for_steam_closed(self, host: Host) -> bool: ...


class StopBatch(Exception):
    """A failure that should stop the whole batch (offline, disk full, ...)."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


@dataclass
class Plan:
    game: steam.Game                 # on the source
    other: steam.Game | None         # same app on the target, if any
    status: steam.Status


def make_job(mode: str, host_name: str, target_lib: steam.Library, plans: list[Plan]) -> jobmod.Job:
    return jobmod.Job(mode, host_name, target_lib.path, [
        jobmod.JobGame(p.game.appid, p.game.name, p.game.installdir, p.game.library.path) for p in plans
    ])


def _sleep(seconds: int) -> None:
    time.sleep(seconds)


def copy_one(src: Host, dst: Host, dst_lib: steam.Library, plan: Plan, jg: jobmod.JobGame,
             job: jobmod.Job, reporter: Reporter, index: int, total: int, pc_label: str) -> None:
    game = plan.game
    updating = plan.other is not None or bool(jg.stashed_path)
    if plan.other is None and jg.stashed_path:
        # resuming an interrupted update: the old manifest is stashed, so the
        # rescan doesn't see the game, but its files are still there
        dst_manifest = jg.stashed_path
        dst_dir = posixpath.join(posixpath.dirname(jg.stashed_path), "common", game.installdir)
    elif plan.other is not None:
        # update the existing copy where it already lives
        dst_dir = plan.other.files_dir
        dst_manifest = plan.other.manifest_path
    else:
        dst_dir = dst_lib.common_dir(game.installdir)
        dst_manifest = dst_lib.manifest_path(game.appid)
    reporter.game_start(index, total, game, updating)

    # updating in place: move the old manifest aside so steam sees "not installed" meanwhile
    if updating and jg.stashed_manifest is None:
        old = dst.read_file(dst_manifest)
        if old is not None:
            jg.stashed_manifest = old
            jg.stashed_path = dst_manifest
            jobmod.save(job)
            dst.remove_file(dst_manifest)

    if not updating and not jg.created_dir:
        jg.created_dir = True
        jg.files_dir = dst_dir
        jobmod.save(job)
    transfer.mkdir(dst, dst_dir)

    argv = transfer.rsync_argv(src, game.files_dir, dst, dst_dir)
    start = time.monotonic()
    last: list[transfer.Progress] = []

    def on_progress(p: transfer.Progress) -> None:
        last[:] = [p]
        jg.percent = p.percent
        reporter.progress(p)

    attempt = 0
    while True:
        res = transfer.run_rsync(argv, on_progress)
        if res.ok:
            if attempt:
                reporter.reconnected()
            break
        if errors.is_disk_full(res.stderr):
            raise StopBatch(errors.explain(res.stderr, pc=pc_label, target=dst_lib.path))
        if res.retryable and attempt < len(RETRY_DELAYS):
            delay = RETRY_DELAYS[attempt]
            attempt += 1
            reporter.retrying(attempt, len(RETRY_DELAYS), delay, errors.explain(res.stderr, pc=pc_label))
            _sleep(delay)
            continue
        msg = errors.explain(res.stderr, pc=pc_label, target=dst_lib.path)
        if res.retryable:
            raise StopBatch(f"couldn't reach {pc_label} after {len(RETRY_DELAYS)} tries.".lower())
        raise StopBatch(msg)

    if not transfer.same_stats(src, game.files_dir, dst, dst_dir):
        raise StopBatch(f"{game.name} changed while copying (did steam update it?). run it again.".lower())

    # steam must not be running on the target when we register the game
    while steam.is_steam_running(dst):
        if not reporter.wait_for_steam_closed(dst):
            raise StopBatch("steam is still running, so the game wasn't registered. run it again after closing steam.")

    dst.write_file_atomic(dst_manifest, steam.prepare_manifest(game.manifest_text))
    jg.status = jobmod.DONE
    jg.stashed_manifest = None
    jg.stashed_path = ""
    jg.percent = 100
    jobmod.save(job)
    reporter.game_done(game, time.monotonic() - start, last[0].bytes_done if last else 0)


def run(src: Host, dst: Host, dst_lib: steam.Library, plans: list[Plan], job: jobmod.Job,
        reporter: Reporter, pc_label: str) -> list[Plan]:
    """Copy every plan in order. Returns the plans that finished.

    Raises StopBatch on a failure that ends the batch, transfer.Cancelled on ctrl+c.
    The job file stays on disk in both cases so the batch can be resumed.
    """
    jobmod.save(job)
    by_appid = {g.appid: g for g in job.games}
    done: list[Plan] = []
    todo = [p for p in plans if by_appid[p.game.appid].status != jobmod.DONE]
    for i, plan in enumerate(todo, 1):
        jg = by_appid[plan.game.appid]
        try:
            copy_one(src, dst, dst_lib, plan, jg, job, reporter, i, len(todo), pc_label)
        except (StopBatch, transfer.Cancelled) as e:
            jg.status = jobmod.FAILED
            jobmod.save(job)
            if isinstance(e, StopBatch):
                reporter.game_failed(plan.game, e.message)
            raise
        done.append(plan)
    jobmod.clear()
    return done


def discard(job: jobmod.Job, dst: Host, dst_lib: steam.Library) -> None:
    """Undo an unfinished job: delete only folders we created, restore stashed manifests."""
    for jg in job.unfinished:
        if jg.created_dir:
            dst.run(["rm", "-rf", "--", jg.files_dir or dst_lib.common_dir(jg.installdir)], timeout=600)
        if jg.stashed_manifest:
            dst.write_file_atomic(jg.stashed_path or dst_lib.manifest_path(jg.appid), jg.stashed_manifest)
    jobmod.clear()
