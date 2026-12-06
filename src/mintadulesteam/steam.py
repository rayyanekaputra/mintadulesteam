"""Steam on a PC: roots, library folders, installed games, manifests.

Discovery runs as one shell script per step on the host (local or over ssh)
and the output is parsed here in python, so the remote needs only a shell.
"""

from __future__ import annotations

import posixpath
from dataclasses import dataclass, field
from enum import Enum

from . import vdf
from .host import Host

# relative to $HOME; order matters (first match of a real path wins its kind)
ROOT_CANDIDATES: list[tuple[str, str]] = [
    (".local/share/Steam", "native"),
    (".steam/steam", "native"),
    (".steam/root", "native"),
    (".var/app/com.valvesoftware.Steam/.local/share/Steam", "flatpak"),
    ("snap/steam/common/.local/share/Steam", "snap"),
]

# steam tools that are not games; the receiver's steam fetches them by itself
TOOL_APPIDS = {
    "228980",   # steamworks common redistributables
    "1070560",  # steam linux runtime 1.0 (scout)
    "1391110",  # steam linux runtime 2.0 (soldier)
    "1628350",  # steam linux runtime 3.0 (sniper)
    "1493710",  # proton experimental
    "2180100",  # proton hotfix
    "1826330",  # proton easyanticheat runtime
    "1161040",  # proton battleye runtime
}
TOOL_NAME_PREFIXES = ("proton", "steam linux runtime", "steamworks common")

STATE_FULLY_INSTALLED = 4
MARK = "@@MDS@@"


@dataclass(frozen=True)
class SteamRoot:
    path: str  # real path, true case
    kind: str  # native | flatpak | snap | custom

    @property
    def steamapps(self) -> str:
        return posixpath.join(self.path, "steamapps")


@dataclass
class Library:
    path: str  # library folder (contains steamapps/)
    root: SteamRoot
    free_bytes: int | None = None

    @property
    def steamapps(self) -> str:
        return posixpath.join(self.path, "steamapps")

    def common_dir(self, installdir: str) -> str:
        return posixpath.join(self.steamapps, "common", installdir)

    def manifest_path(self, appid: str) -> str:
        return posixpath.join(self.steamapps, f"appmanifest_{appid}.acf")


@dataclass
class Game:
    appid: str
    name: str
    installdir: str
    size: int
    buildid: str
    state_flags: int
    library: Library
    manifest_text: str = field(repr=False, default="")
    has_files: bool = True

    @property
    def is_tool(self) -> bool:
        return self.appid in TOOL_APPIDS or self.name.lower().startswith(TOOL_NAME_PREFIXES)

    @property
    def fully_installed(self) -> bool:
        return self.state_flags == STATE_FULLY_INSTALLED

    @property
    def files_dir(self) -> str:
        return self.library.common_dir(self.installdir)

    @property
    def manifest_path(self) -> str:
        return self.library.manifest_path(self.appid)


@dataclass
class SteamInstall:
    """Everything we know about steam on one host."""
    roots: list[SteamRoot]
    libraries: list[Library]
    games: list[Game]

    def copyable_games(self) -> list[Game]:
        gs = [g for g in self.games if g.fully_installed and g.has_files and not g.is_tool]
        return sorted(gs, key=lambda g: g.name.lower())

    def by_appid(self) -> dict[str, Game]:
        return {g.appid: g for g in self.games}


# ---------- roots ----------

ROOTS_SCRIPT = """
for p in "$@"; do
  case "$p" in "~") p="$HOME";; "~/"*) p="$HOME/${p#\\~/}";; /*) ;; *) p="$HOME/$p";; esac
  if [ -d "$p/steamapps" ]; then printf '%s\\t%s\\n' "$p" "$(realpath "$p")"; fi
done
"""


def _strip_steamapps(p: str) -> str:
    p = p.rstrip("/") or "/"
    if posixpath.basename(p) == "steamapps":
        p = posixpath.dirname(p)
    return p


def _kind_for(given: str, real: str) -> str:
    if "/.var/app/com.valvesoftware.Steam/" in real + "/":
        return "flatpak"
    if "/snap/steam/" in real:
        return "snap"
    for cand, k in ROOT_CANDIDATES:
        if given.endswith("/" + cand):
            return k
    return "custom"


def find_roots(host: Host, custom_paths: list[str] | None = None) -> list[SteamRoot]:
    """Find steam roots in the usual places, plus any user-given paths."""
    args = [c for c, _ in ROOT_CANDIDATES] + [_strip_steamapps(p) for p in custom_paths or []]
    r = host.run(["sh", "-c", ROOTS_SCRIPT, "sh", *args])
    return parse_roots(r.stdout)


def parse_roots(output: str) -> list[SteamRoot]:
    roots: list[SteamRoot] = []
    seen: set[str] = set()
    for line in output.splitlines():
        if "\t" not in line:
            continue
        given, real = line.split("\t", 1)
        if real in seen:
            continue
        seen.add(real)
        roots.append(SteamRoot(real, _kind_for(given, real)))
    return roots


def check_custom_path(host: Host, path: str) -> SteamRoot | None:
    """Is `path` (or its parent, if it is a steamapps folder) a steam root?"""
    r = host.run(["sh", "-c", ROOTS_SCRIPT, "sh", _strip_steamapps(path)])
    roots = parse_roots(r.stdout)
    return roots[0] if roots else None


# ---------- scan libraries + games (one call) ----------

def scan_script() -> str:
    """Shell script: args are steam root paths. Prints marked sections."""
    m = MARK
    return f"""
for root in "$@"; do
  printf '{m} ROOT %s\\n' "$root"
  if [ -f "$root/steamapps/libraryfolders.vdf" ]; then
    printf '{m} LIBVDF %s\\n' "$root"
    cat "$root/steamapps/libraryfolders.vdf"
    printf '\\n'
  fi
done
"""


def library_script() -> str:
    """Shell script: args are library paths. Prints manifests, common dirs and free space."""
    m = MARK
    return f"""
seen=""
for lib in "$@"; do
  [ -d "$lib/steamapps" ] || continue
  real="$(realpath "$lib")"
  case "$seen" in *"|$real|"*) continue;; esac
  seen="$seen|$real|"
  printf '{m} LIB %s\\t%s\\n' "$real" "$lib"
  printf '{m} FREE %s\\n' "$(df -P -k "$lib/steamapps" 2>/dev/null | awk 'NR==2 {{print $4}}')"
  for f in "$lib"/steamapps/appmanifest_*.acf; do
    [ -f "$f" ] || continue
    printf '{m} MANIFEST %s\\n' "$f"
    cat "$f"
    printf '\\n'
  done
  printf '{m} COMMON\\n'
  if [ -d "$lib/steamapps/common" ]; then ls -1A "$lib/steamapps/common"; fi
done
"""


def _sections(output: str):
    """Yield (tag, arg, body) for each marked section."""
    tag = arg = None
    body: list[str] = []
    for line in output.splitlines():
        if line.startswith(MARK + " "):
            if tag is not None:
                yield tag, arg, "\n".join(body)
            rest = line[len(MARK) + 1:]
            tag, _, arg = rest.partition(" ")
            body = []
        else:
            body.append(line)
    if tag is not None:
        yield tag, arg, "\n".join(body)


def library_paths_from_vdf(text: str) -> list[str]:
    try:
        d = vdf.loads(text)
    except vdf.VdfError:
        return []
    top = vdf.get_ci(d, "libraryfolders") or {}
    out = []
    for v in top.values():
        if isinstance(v, dict):
            p = vdf.get_ci(v, "path")
            if p:
                out.append(p)
        elif isinstance(v, str) and v.startswith("/"):  # very old format
            out.append(v)
    return out


def parse_library_output(output: str, root_for: dict[str, SteamRoot]) -> SteamInstall:
    libraries: list[Library] = []
    games: list[Game] = []
    current: Library | None = None
    pending: list[Game] = []

    def finish(common_names: set[str]):
        for g in pending:
            g.has_files = g.installdir in common_names
        games.extend(pending)
        pending.clear()

    for tag, arg, body in _sections(output):
        if tag == "LIB":
            real, _, given = arg.partition("\t")
            root = root_for.get(real) or root_for.get(given) or next(iter(root_for.values()))
            current = Library(real, root)
            libraries.append(current)
        elif tag == "FREE" and current:
            current.free_bytes = int(arg) * 1024 if arg.strip().isdigit() else None
        elif tag == "MANIFEST" and current:
            g = parse_manifest(body, current)
            if g:
                pending.append(g)
        elif tag == "COMMON":
            finish({n for n in body.splitlines() if n})
    finish(set())
    roots = list(dict.fromkeys(root_for.values()))
    return SteamInstall(roots, libraries, games)


def parse_manifest(text: str, library: Library) -> Game | None:
    try:
        app = vdf.get_ci(vdf.loads(text), "AppState")
    except vdf.VdfError:
        return None
    if not isinstance(app, dict) or not vdf.get_ci(app, "appid"):
        return None

    def num(k: str) -> int:
        v = vdf.get_ci(app, k, "0")
        return int(v) if str(v).isdigit() else 0

    return Game(
        appid=str(vdf.get_ci(app, "appid")),
        name=str(vdf.get_ci(app, "name", "") or vdf.get_ci(app, "installdir", "")),
        installdir=str(vdf.get_ci(app, "installdir", "")),
        size=num("SizeOnDisk"),
        buildid=str(vdf.get_ci(app, "buildid", "0")),
        state_flags=num("StateFlags"),
        library=library,
        manifest_text=text,
    )


def scan(host: Host, roots: list[SteamRoot]) -> SteamInstall:
    """List every library folder and installed game for these roots: two calls."""
    if not roots:
        return SteamInstall([], [], [])
    r = host.run(["sh", "-c", scan_script(), "sh", *[x.path for x in roots]], timeout=120)
    root_for: dict[str, SteamRoot] = {}
    for root in roots:
        root_for[root.path] = root
    for tag, arg, body in _sections(r.stdout):
        if tag == "LIBVDF":
            root = next((x for x in roots if x.path == arg), roots[0])
            for p in library_paths_from_vdf(body):
                root_for.setdefault(p, root)
    r = host.run(["sh", "-c", library_script(), "sh", *root_for.keys()], timeout=120)
    return parse_library_output(r.stdout, root_for)


# ---------- comparing source vs target ----------

class Status(Enum):
    NEW = "new"
    OLDER_THERE = "older"     # target has an older build: only changes are sent
    SAME = "same"             # nothing to copy
    NEWER_THERE = "newer"     # target is newer: copying would downgrade


def compare(game: Game, target: SteamInstall) -> tuple[Status, Game | None]:
    other = target.by_appid().get(game.appid)
    if other is None or not other.fully_installed:
        return (Status.NEW if other is None else Status.OLDER_THERE), other
    if other.buildid == game.buildid:
        return Status.SAME, other
    if other.buildid.isdigit() and game.buildid.isdigit() and int(other.buildid) > int(game.buildid):
        return Status.NEWER_THERE, other
    return Status.OLDER_THERE, other


# ---------- manifest for the target ----------

RESET_TO_ZERO = ("BytesToDownload", "BytesDownloaded", "BytesToStage", "BytesStaged",
                 "UpdateResult", "StagingSize", "TargetBuildID", "ScheduledAutoUpdate")


def prepare_manifest(text: str) -> str:
    """Make a source manifest say 'fully installed' on the target."""
    d = vdf.loads(text)
    app = vdf.get_ci(d, "AppState")
    if not isinstance(app, dict):
        raise vdf.VdfError("not an app manifest")
    vdf.set_ci(app, "StateFlags", str(STATE_FULLY_INSTALLED))
    for k in RESET_TO_ZERO:
        if vdf.get_ci(app, k) is not None:
            vdf.set_ci(app, k, "0")
    for k in list(app):
        if k.lower() == "launcherpath":  # machine specific, steam rewrites it
            del app[k]
    return vdf.dumps(d)


def is_steam_running(host: Host) -> bool:
    r = host.run(["sh", "-c", "pgrep -x steam >/dev/null 2>&1 || pgrep -f '[u]buntu12_32/steam' >/dev/null 2>&1"])
    return r.returncode == 0
