"""Network helpers: local interfaces/subnets and the reachability check."""

from __future__ import annotations

import ipaddress
import json
import socket
import subprocess
from dataclasses import dataclass
from enum import Enum

VIRTUAL_PREFIXES = ("lo", "docker", "br-", "veth", "virbr", "vnet", "podman", "cni", "flannel", "vmnet", "vboxnet")


@dataclass(frozen=True)
class Iface:
    name: str
    address: str
    prefix: int
    is_default: bool = False

    @property
    def network(self) -> ipaddress.IPv4Network:
        return ipaddress.ip_network(f"{self.address}/{self.prefix}", strict=False)

    @property
    def cidr(self) -> str:
        return str(self.network)


def _ip_json(args: list[str]):
    try:
        r = subprocess.run(["ip", "-j", *args], capture_output=True, text=True, timeout=5)
        return json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else []
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return []


def parse_interfaces(addr_json: list, default_dev: str | None) -> list[Iface]:
    out: list[Iface] = []
    for link in addr_json:
        name = link.get("ifname", "")
        if not name or name.startswith(VIRTUAL_PREFIXES):
            continue
        if "UP" not in link.get("flags", []):
            continue
        for a in link.get("addr_info", []):
            if a.get("family") == "inet" and a.get("scope", "global") != "host":
                out.append(Iface(name, a["local"], int(a["prefixlen"]), name == default_dev))
                break
    out.sort(key=lambda i: (not i.is_default, i.name))
    return out


def interfaces() -> list[Iface]:
    """Real, up interfaces with an IPv4 address; default-route one first."""
    route = _ip_json(["route", "get", "1.1.1.1"])  # asks the kernel, sends nothing
    default_dev = route[0].get("dev") if route else None
    return parse_interfaces(_ip_json(["addr"]), default_dev)


def in_network(address: str, iface: Iface) -> bool | None:
    """True/False if `address` is an IP; None if it's a hostname we don't resolve here."""
    try:
        return ipaddress.ip_address(address) in iface.network
    except ValueError:
        return None


# ---------- reachability ----------

class Reach(Enum):
    OK = "ok"
    NO_NAME = "no_name"          # hostname doesn't resolve
    NOT_SSH = "not_ssh"          # something answered, but it isn't ssh
    REFUSED = "refused"          # host up, nothing on that port
    BLOCKED = "blocked"          # timeout, but ping answers: firewall
    OFFLINE = "offline"          # timeout and no ping: looks offline


@dataclass
class ReachResult:
    status: Reach
    ip: str | None = None
    banner: str = ""


def resolve(address: str) -> str | None:
    try:
        infos = socket.getaddrinfo(address, None, socket.AF_INET, socket.SOCK_STREAM)
        return infos[0][4][0]
    except (socket.gaierror, IndexError, UnicodeError):
        return None


def ping(ip: str) -> bool:
    try:
        r = subprocess.run(["ping", "-c", "1", "-W", "1", ip], capture_output=True, timeout=4)
        return r.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def check_reach(address: str, port: int = 22, timeout: float = 3.0) -> ReachResult:
    ip = resolve(address)
    if ip is None:
        return ReachResult(Reach.NO_NAME)
    try:
        with socket.create_connection((ip, port), timeout=timeout) as s:
            s.settimeout(timeout)
            try:
                banner = s.recv(256).decode("utf-8", "replace").strip()
            except socket.timeout:
                banner = ""
    except ConnectionRefusedError:
        return ReachResult(Reach.REFUSED, ip)
    except (socket.timeout, TimeoutError):
        return ReachResult(Reach.BLOCKED if ping(ip) else Reach.OFFLINE, ip)
    except OSError:
        # e.g. no route to host / network unreachable
        return ReachResult(Reach.OFFLINE, ip)
    if banner.startswith("SSH-"):
        return ReachResult(Reach.OK, ip, banner.splitlines()[0])
    return ReachResult(Reach.NOT_SSH, ip, banner)
