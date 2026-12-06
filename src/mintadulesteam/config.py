"""Saved settings: this pc's custom steam path and saved remote pcs (hosts.toml)."""

from __future__ import annotations

import tomllib
from dataclasses import asdict, dataclass, field
from pathlib import Path

import tomli_w

from . import paths


@dataclass
class SavedHost:
    name: str
    address: str
    user: str
    port: int = 22
    iface: str = ""
    steam_paths: list[str] = field(default_factory=list)


def _load(path: Path) -> dict:
    try:
        return tomllib.loads(path.read_text())
    except (OSError, tomllib.TOMLDecodeError):
        return {}


def _save(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(tomli_w.dumps(data))
    tmp.replace(path)


def hosts_file() -> Path:
    return paths.config_dir() / "hosts.toml"


def config_file() -> Path:
    return paths.config_dir() / "config.toml"


def load_hosts() -> list[SavedHost]:
    out = []
    for name, h in (_load(hosts_file()).get("hosts") or {}).items():
        try:
            out.append(SavedHost(
                name=name,
                address=str(h["address"]),
                user=str(h.get("user", "")),
                port=int(h.get("port", 22)),
                iface=str(h.get("iface", "")),
                steam_paths=[str(p) for p in h.get("steam_paths", [])],
            ))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def save_host(host: SavedHost) -> None:
    data = _load(hosts_file())
    hosts = data.setdefault("hosts", {})
    d = asdict(host)
    d.pop("name")
    hosts[host.name] = {k: v for k, v in d.items() if v not in ("", [], None)}
    _save(hosts_file(), data)


def local_steam_paths() -> list[str]:
    return [str(p) for p in _load(config_file()).get("steam_paths", [])]


def add_local_steam_path(path: str) -> None:
    data = _load(config_file())
    ps = data.setdefault("steam_paths", [])
    if path not in ps:
        ps.append(path)
    _save(config_file(), data)
