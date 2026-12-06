"""Turn ssh/rsync failures into plain language. All messages are lowercase."""

from __future__ import annotations

_PATTERNS: list[tuple[str, str]] = [
    ("no space left on device", "not enough disk space on {target}."),
    ("disk quota exceeded", "not enough disk space on {target} (quota)."),
    ("permission denied (publickey", "can't log in to {pc}. run the setup for this pc again."),
    ("host key verification failed", "{pc} looks different than last time (its ssh key changed). if you reinstalled it, remove its line from ~/.ssh/known_hosts."),
    ("connection refused", "{pc} is on, but ssh isn't running."),
    ("connection timed out", "lost connection to {pc}."),
    ("no route to host", "can't reach {pc}. is it on and on the same network?"),
    ("connection reset", "lost connection to {pc}."),
    ("broken pipe", "lost connection to {pc}."),
    ("connection closed", "lost connection to {pc}."),
    ("could not resolve hostname", "can't find a pc called {pc}."),
    ("rsync: command not found", "rsync isn't installed on {pc}."),
    ("rsync: not found", "rsync isn't installed on {pc}."),
    ("permission denied", "permission denied on {target}. check that you own that folder."),
    ("read-only file system", "{target} is read-only."),
]


def explain(stderr: str, *, pc: str = "the other pc", target: str = "the target") -> str:
    low = stderr.lower()
    for needle, msg in _PATTERNS:
        if needle in low:
            return msg.format(pc=pc, target=target).lower()
    last = next((l for l in reversed(stderr.strip().splitlines()) if l.strip()), "")
    return (f"something went wrong: {last}" if last else "something went wrong.").lower()


def is_disk_full(stderr: str) -> bool:
    low = stderr.lower()
    return "no space left" in low or "quota exceeded" in low
