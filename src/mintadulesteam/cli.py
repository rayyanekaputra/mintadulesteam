"""The interactive flow: check → (resume) → mode → network → remote → connect → games → target → transfer → verify → done."""

from __future__ import annotations

import getpass
import sys
import time
from dataclasses import dataclass

from rich.progress import BarColumn, Progress, TextColumn

from . import config, distro, engine, health, job as jobmod, net, steam, sshsetup, transfer, ui
from .host import Host, LocalHost, RemoteHost, SshTarget
from .ui import console, esc, low

LOCAL = LocalHost()


@dataclass
class Side:
    """One pc as the flow sees it."""
    host: Host
    install: steam.SteamInstall


# ---------- [check] ----------

def local_check(d: distro.Distro) -> list[steam.SteamRoot]:
    ui.say("check", "checking your setup…", "q")
    while True:
        tools = [health.rsync_check(d), health.ssh_check(d)]
        for c in tools:
            if c.level == health.OK:
                ui.ok(c.text)
            else:
                ui.fail(c.text)
                if c.fix:
                    ui.hint(f"install it with:  {c.fix}", 6)
        missing = [c for c in tools if c.level == health.FAIL]
        if not missing:
            break
        fixes = [c.fix for c in missing if c.fix]
        if fixes and ui.confirm("check", "install it now? (needs sudo)", default=True):
            for f in fixes:
                sshsetup.run_interactive(f)
            ui.say("check", "checking again…", "q")
            continue
        ui.say("check", "fix the problem above, then run mintadulesteam again.")
        sys.exit(1)

    net_c = health.network_check()
    (ui.ok if net_c.level == health.OK else ui.fail)(net_c.text)

    roots = steam.find_roots(LOCAL, config.local_steam_paths())
    if not roots:
        ui.fail("couldn't find steam in the usual places.")
        roots = ask_steam_path(LOCAL, "check")
    if roots:
        inst = steam.scan(LOCAL, roots)
        for r in roots:
            ui.ok(f"steam ({r.kind})", f"{r.path}  · {health.steam_summary(inst, r)}")
        if steam.is_steam_running(LOCAL):
            ui.warn("steam is running. fine for sending, but close it before receiving games.")
        else:
            ui.ok("steam is not running")
    console.print()
    return roots


def ask_steam_path(host: Host, phase: str) -> list[steam.SteamRoot]:
    """Ask where steam is (local or remote). Empty answer skips."""
    where = "your" if not host.is_remote else f"{host.label}'s"
    while True:
        if host.is_remote:
            p = ui.text(phase, f"where is {where} steam folder? (the one containing \"steamapps\", empty to cancel):")
        else:
            p = ui.path(phase, f"where is {where} steam folder? (the one containing \"steamapps\", empty to skip):")
        if not p:
            return []
        root = steam.check_custom_path(host, p)
        if root:
            ui.ok(f"steam found at {root.path}")
            return [root]
        ui.fail("that folder doesn't look like steam. try again?")


# ---------- [network] + [remote] ----------

def pick_iface(saved: str = "") -> net.Iface | None:
    ifs = net.interfaces()
    if len(ifs) <= 1:
        return ifs[0] if ifs else None
    choices = [ui.choice(f"{i.name:<12} {i.cidr:<18} {'(default)' if i.is_default else ''}".rstrip(), i) for i in ifs]
    return ui.select("network", "you have more than one network. which one is the other pc on?", choices)


def remind_network(iface: net.Iface | None) -> None:
    ui.say("remote", "make sure you're on the same network or subnet.")
    if iface:
        console.print(f"         [hint]reminder: you're in network[/] [num]{iface.cidr}[/] [hint]({iface.name})[/]")


def pick_pc(iface: net.Iface | None) -> config.SavedHost:
    saved = config.load_hosts()
    choices = [ui.choice(f"{h.name:<16} {h.address}:{h.port}   (saved)", h) for h in saved]
    choices.append(ui.choice("enter address manually…", "manual"))
    pick = ui.select("remote", "which pc?", choices) if saved else "manual"
    if pick != "manual":
        return pick
    address = ui.text("remote", "enter the pc's address (ip or hostname):", validate=lambda s: bool(s.strip()) or "type an address")
    if iface and net.in_network(address, iface) is False:
        ui.warn(f"{address} is not in your network ({iface.cidr}).")
        if not ui.confirm("remote", "continue anyway?", default=False):
            return pick_pc(iface)
    user = ui.text("remote", "username on that pc:", default=getpass.getuser())
    return config.SavedHost(name=address, address=address, user=user, iface=iface.name if iface else "")


REACH_TEXT = {
    net.Reach.NO_NAME: "can't find a pc with that name.",
    net.Reach.NOT_SSH: "something answered on port {port}, but it isn't ssh.",
    net.Reach.REFUSED: "{pc} is on, but ssh isn't running on port {port}.",
    net.Reach.BLOCKED: "{pc} is on, but port {port} is blocked (firewall?).",
    net.Reach.OFFLINE: "{pc} looks offline. is it on and on the same network?",
}


def reach(h: config.SavedHost) -> bool:
    """[connect] reachability with the try-another-port menu. May change h.port."""
    while True:
        r = net.check_reach(h.address, h.port)
        if r.status is net.Reach.OK:
            ui.ok(f"found ({r.ip})")
            ui.ok(f"ssh on port {h.port}")
            return True
        if r.ip:
            ui.ok(f"found ({r.ip})")
        ui.fail(REACH_TEXT[r.status].format(pc=h.name, port=h.port))
        pick = ui.select("connect", "what now?", [
            ui.choice("try another port", "port"),
            ui.choice("show how to make that pc reachable", "howto"),
            ui.choice("try again", "again"),
            ui.choice("cancel", "cancel"),
        ])
        if pick == "port":
            p = ui.text("connect", "which port?", validate=lambda s: (s.isdigit() and 0 < int(s) < 65536) or "type a port number")
            h.port = int(p)
        elif pick == "howto":
            ui.hint("on that pc, run mintadulesteam and pick \"make this pc reachable\".", 2)
            ui.hint("it turns on ssh, opens the firewall and shows the address to type here.", 2)
        elif pick == "cancel":
            return False


def connect(h: config.SavedHost, mode: str) -> RemoteHost | None:
    console.print()
    ui.say("connect", f"connecting to {h.name}…", "q")
    if not reach(h):
        return None
    remote = RemoteHost(SshTarget(h.address, h.user, h.port), h.name)

    ok, err = health.remote_login(remote)
    if not ok:
        if "permission denied" in err.lower() or "publickey" in err.lower():
            ui.fail("can't log in without a password yet.")
            if ui.confirm("setup", f"set up a login for {h.name}? you'll type its password once.", default=True):
                if sshsetup.copy_key(remote.target):
                    ok, err = health.remote_login(remote)
        if not ok:
            from . import errors
            ui.fail(errors.explain(err, pc=h.name) if err else "can't log in.")
            return None
    ui.ok("login works")

    if not health.remote_has(remote, "rsync"):
        ui.fail("rsync isn't installed on that pc.")
        cmd = distro.install_command(health.remote_distro(remote), "rsync")
        if cmd:
            ui.hint(f"on {h.name}, run:  {cmd}", 6)
        return None
    ui.ok("rsync on remote")

    if h.name == h.address:
        r = remote.run(["uname", "-n"])
        name = r.stdout.strip().lower()
        if r.returncode == 0 and name:
            h.name = name
            remote.name = name
    config.save_host(h)
    return remote


def remote_steam(remote: RemoteHost, h: config.SavedHost, mode: str) -> steam.SteamInstall | None:
    roots = steam.find_roots(remote, h.steam_paths)
    if not roots:
        ui.fail(f"couldn't find steam on {h.name} in the usual places.")
        roots = ask_steam_path(remote, "connect")
        if not roots:
            return None
        h.steam_paths = [roots[0].path]
        config.save_host(h)
    inst = steam.scan(remote, roots)
    for r in roots:
        ui.ok(f"steam ({r.kind})", f"· {health.plural(len([g for g in inst.copyable_games() if g.library.root == r]), 'game')}")
    if mode == "send":
        while steam.is_steam_running(remote):
            ui.error(f"steam is running on {h.name}. close it there, then try again.")
            ui.hint("on a steam deck: switch to desktop mode and quit steam.", 8)
            if ui.select("connect", "what now?", [ui.choice("try again", True), ui.choice("cancel", False)]) is False:
                return None
        ui.ok(f"steam is not running on {h.name}")
    return inst


# ---------- [games] + [target] ----------

def pick_games(src: Side, dst: Side, mode: str) -> list[engine.Plan]:
    here = "here" if mode == "receive" else f"on {dst.host.label}"
    choices = []
    for g in src.install.copyable_games():
        st, other = steam.compare(g, dst.install)
        size = health.human_size(g.size)
        label = f"{g.name.lower():<34} {size:>9}"
        if st is steam.Status.SAME:
            choices.append(ui.choice(label, None, disabled=f"already installed {here}, same version, nothing to copy"))
        elif st is steam.Status.NEWER_THERE:
            choices.append(ui.choice(label, None, disabled=f"newer version {here}, copying would downgrade it"))
        elif st is steam.Status.OLDER_THERE:
            choices.append(ui.choice(f"{label}   (installed {here}, older version · only changes are sent)", engine.Plan(g, other, st)))
        else:
            choices.append(ui.choice(label, engine.Plan(g, other, st)))
    if not any(not c.disabled for c in choices):
        ui.say("games", "nothing to copy: every game is already there (or there are no games).")
        return []
    q = "which games?" if mode == "receive" else "which of your games do you want to send?"
    while True:
        picked = ui.checkbox("games", q, choices)
        if picked:
            return picked
        ui.warn("pick at least one game with space, then press enter.")


def pick_target(dst: Side, mode: str) -> steam.Library | None:
    libs = [l for l in dst.install.libraries]
    if not libs:
        ui.error("no steam library folder found on the target.")
        return None
    if len(libs) == 1:
        return libs[0]
    where = "" if mode == "receive" else f" on {dst.host.label}"
    choices = [ui.choice(f"steam ({l.root.kind:<7}) {l.steamapps:<52} {health.human_size(l.free_bytes)} free", l) for l in libs]
    return ui.select("target", f"where{where} should the games go?", choices)


def space_ok(plans: list[engine.Plan], lib: steam.Library, dst: Side) -> bool:
    new = sum(p.game.size for p in plans if p.other is None)
    upd = sum(max(0, p.game.size - p.other.size) for p in plans if p.other is not None)
    need = new + upd
    free = lib.free_bytes
    extra = " + update changes" if any(p.other for p in plans) else ""
    where = "" if not dst.host.is_remote else f" on {dst.host.label}"
    if free is None:
        ui.say("check", f"space needed{where}: ~{health.human_size(need)}{extra} · free: unknown")
        return True
    good = free > need * 1.02
    mark = "[ok]✓[/]" if good else "[fail]✗[/]"
    console.print(f"{ui.tag('check')} space needed{where}: [num]~{health.human_size(need)}[/]{extra} · free: [num]{health.human_size(free)}[/] {mark}")
    if not good:
        ui.error(f"not enough disk space on {lib.path.lower()}. free some space or pick fewer games.")
    return good


# ---------- [transfer] reporter ----------

class TerminalReporter:
    """Engine callbacks → terminal output. Progress goes to a rich bar per game."""

    def __init__(self, dst_label: str, mode: str):
        self.dst_label = dst_label
        self.mode = mode
        self.bar: Progress | None = None
        self.task = None

    def _new_bar(self) -> Progress:
        return Progress(
            TextColumn("  "),
            BarColumn(bar_width=24, style="dim", complete_style="magenta", finished_style="green"),
            TextColumn("[num]{task.percentage:>3.0f}%[/]  [num]{task.fields[speed]}[/]  [hint]{task.fields[eta]}[/]"),
            console=console, transient=False,
        )

    def _stop(self):
        if self.bar:
            self.bar.stop()
            self.bar = None

    def game_start(self, index, total, game, updating):
        console.print()
        arrow = f" → {esc(low(self.dst_label))}" if self.mode == "send" else ""
        upd = "  [hint](updating from older version)[/]" if updating else ""
        console.print(f"{ui.tag('transfer')} [num]{index}/{total}[/]  [game]{esc(game.name.lower())}[/]{arrow}{upd}")
        self.bar = self._new_bar()
        self.bar.start()
        self.task = self.bar.add_task("", total=100, speed="", eta="")

    def progress(self, p: transfer.Progress):
        if self.bar and self.task is not None:
            self.bar.update(self.task, completed=p.percent, speed=health.human_speed(p.speed_bps), eta=f"{fmt_eta(p.eta)} left")

    def retrying(self, attempt, total, delay, reason):
        out = self.bar.console if self.bar else console
        out.print(f"  [warn]! {esc(low(reason))} retrying in {delay}s… ({attempt}/{total})[/]")

    def reconnected(self):
        out = self.bar.console if self.bar else console
        out.print("  [ok]✓[/] reconnected. continuing.")

    def game_done(self, game, seconds, sent):
        if self.bar and self.task is not None:
            self.bar.update(self.task, completed=100, speed="", eta=fmt_time(seconds))
        self._stop()
        ui.ok("files are all there")
        ui.ok("registered with steam" + (f" on {low(self.dst_label)}" if self.mode == "send" else ""))

    def game_failed(self, game, message):
        self._stop()

    def wait_for_steam_closed(self, host):
        self._stop()
        where = "" if not host.is_remote else f" on {low(host.label)}"
        ui.warn(f"steam is running{where}. the files are copied, but steam must be closed to register the game.")
        return ui.select("transfer", "what now?", [ui.choice("i closed steam, continue", True), ui.choice("stop", False)])


def fmt_eta(eta: str) -> str:
    try:
        h, m, s = (int(x) for x in eta.split(":"))
    except ValueError:
        return eta
    if h:
        return f"{h}h {m}m"
    if m:
        return f"{m}m {s}s"
    return f"{s}s"


def fmt_time(seconds: float) -> str:
    s = int(seconds)
    h, rem = divmod(s, 3600)
    m, s = divmod(rem, 60)
    return f"{h}h {m}m" if h else f"{m}m {s}s" if m else f"{s}s"


# ---------- transfer + verify + done ----------

def do_transfer(src: Side, dst: Side, lib: steam.Library, plans: list[engine.Plan], job: jobmod.Job, mode: str) -> None:
    rep = TerminalReporter(dst.host.label, mode)
    start = time.monotonic()
    pc = (src.host if src.host.is_remote else dst.host).label
    try:
        done = engine.run(src.host, dst.host, lib, plans, job, rep, pc)
    except engine.StopBatch as e:
        rep._stop()
        console.print()
        ui.error(e.message)
        summarize_failure(job)
        sys.exit(1)
    except transfer.Cancelled:
        rep._stop()
        console.print()
        ui.error("stopped.")
        summarize_failure(job)
        sys.exit(130)
    elapsed = time.monotonic() - start

    if done:
        verify_offer(src, dst, done, elapsed)
    console.print()
    n = len(done)
    verb = "copied" if mode == "receive" else f"sent to {low(dst.host.label)}"
    ui.say("done", f"{n} game{'s' if n != 1 else ''} {verb} in {fmt_time(elapsed)}.", "q")
    for p in done:
        ui.ok(p.game.name.lower() + (" (updated)" if p.other else ""))
    where = "" if mode == "receive" else f" on {low(dst.host.label)}"
    ui.hint(f"start steam{where} to play. steam may do a quick check on first launch, that's normal.", 2)


def summarize_failure(job: jobmod.Job) -> None:
    for g in job.games:
        name = g.name.lower()
        if g.status == jobmod.DONE:
            ui.ok(f"{name}: done, ready to play")
        elif g.status == jobmod.FAILED:
            ui.fail(f"{name}: stopped at {g.percent}%, not registered with steam (safe)")
        else:
            console.print(f"  [hint]- {esc(name)}: not started[/]")
    ui.hint("run mintadulesteam again to continue where it stopped.", 2)


def verify_offer(src: Side, dst: Side, done: list[engine.Plan], elapsed: float) -> None:
    console.print()
    n = len(done)
    what = "the whole game" if n == 1 else f"all {n} games"
    est = f"about {fmt_time(elapsed * 1.1)}" if elapsed > 5 else "only takes a moment"
    ui.say("verify", "copy completed. looks good. but do you want to recheck the integrity?", "q")
    ui.hint(f"(slower: reads {what} on both pcs, {est})", 9)
    if not ui.select("verify", "recheck?", [ui.choice("no, i'm good", False), ui.choice("yes, recheck", True)]):
        return
    for p in done:
        target_dir = _TARGET_DIRS[p.game.appid]
        with console.status(f"[phase.verify]\\[verify][/] rechecking {esc(p.game.name.lower())}…"):
            rsync_ok, diff = transfer.verify(src.host, p.game.files_dir, dst.host, target_dir)
        if rsync_ok and not diff:
            ui.say("verify", f"✓ {p.game.name.lower()}: every file matches the source.", "ok")
            continue
        if not rsync_ok:
            ui.error(f"couldn't recheck {p.game.name.lower()}.")
            continue
        ui.say("verify", f"✗ {p.game.name.lower()}: {len(diff)} file{'s' if len(diff) != 1 else ''} don't match the source:", "fail")
        for f in diff[:10]:
            ui.hint(f, 11)
        if len(diff) > 10:
            ui.hint(f"…and {len(diff) - 10} more", 11)
        if ui.select("verify", "what now?", [ui.choice(f"re-copy those {len(diff)} files", True), ui.choice("leave it", False)]):
            r = transfer.recopy_files(src.host, p.game.files_dir, dst.host, target_dir, diff)
            (ui.ok if r.ok else ui.fail)("re-copied" if r.ok else "re-copy failed")


# where each game ends up on the target (appid -> files dir), for [verify]
_TARGET_DIRS: dict[str, str] = {}


# ---------- flows ----------

def side_for_local(roots: list[steam.SteamRoot]) -> Side:
    return Side(LOCAL, steam.scan(LOCAL, roots))


def copy_flow(mode: str, roots: list[steam.SteamRoot], resume: jobmod.Job | None = None) -> None:
    if not roots:
        ui.error("steam wasn't found on this pc, so there's nothing to " + ("receive into." if mode == "receive" else "send."))
        return
    if mode == "receive" and steam.is_steam_running(LOCAL):
        ui.error("steam is running on this pc. close it before receiving games.")
        while steam.is_steam_running(LOCAL):
            if ui.select("check", "what now?", [ui.choice("i closed steam, try again", True), ui.choice("cancel", False)]) is False:
                return
        ui.ok("steam is not running")

    console.print()
    if resume:
        h = next((x for x in config.load_hosts() if x.name == resume.host), None)
        if h is None:
            ui.error(f"the pc \"{resume.host}\" isn't saved anymore. can't resume.")
            return
        iface = None
    else:
        iface = pick_iface()
        remind_network(iface)
        h = pick_pc(iface)
    remote = connect(h, mode)
    if remote is None:
        return
    rinst = remote_steam(remote, h, mode)
    if rinst is None:
        return
    local = side_for_local(roots)
    rside = Side(remote, rinst)
    src, dst = (rside, local) if mode == "receive" else (local, rside)
    console.print()

    if resume:
        by = src.install.by_appid()
        plans = []
        for jg in resume.unfinished:
            g = by.get(jg.appid)
            if g is None:
                ui.warn(f"{jg.name.lower()} isn't on the source anymore, skipping.")
                continue
            st, other = steam.compare(g, dst.install)
            plans.append(engine.Plan(g, other, st))
        lib = next((l for l in dst.install.libraries if l.path == resume.target_library), None)
        if lib is None:
            ui.error("the target library folder from last time is gone. starting fresh is needed.")
            return
        job = resume
    else:
        plans = pick_games(src, dst, mode)
        if not plans:
            return
        lib = pick_target(dst, mode) if any(p.other is None for p in plans) else (plans[0].other.library)
        if lib is None:
            return
        job = engine.make_job(mode, h.name, lib, plans)

    for p in plans:
        _TARGET_DIRS[p.game.appid] = p.other.files_dir if p.other else lib.common_dir(p.game.installdir)
    console.print()
    if not space_ok(plans, lib, dst):
        return
    do_transfer(src, dst, lib, plans, job, mode)
    remote.close()


def resume_flow(roots: list[steam.SteamRoot]) -> bool:
    """Returns True if the resume prompt handled this launch."""
    job = jobmod.load()
    if not job or not job.unfinished:
        return False
    names = ", ".join(g.name.lower() for g in job.unfinished)
    frm = "from" if job.mode == "receive" else "to"
    ui.say("resume", f"your last transfer didn't finish ({names} {frm} {job.host}).", "q")
    pick = ui.select("resume", "what do you want to do?", [
        ui.choice("continue it", "continue"),
        ui.choice("start fresh", "fresh"),
        ui.choice("discard it and clean up the leftover files", "discard"),
    ])
    if pick == "continue":
        copy_flow(job.mode, roots, resume=job)
        return True
    if pick == "discard":
        discard_job(job, roots)
        return False
    jobmod.clear()
    return False


def discard_job(job: jobmod.Job, roots: list[steam.SteamRoot]) -> None:
    if job.mode == "receive":
        dst_host: Host = LOCAL
        inst = steam.scan(LOCAL, roots)
    else:
        h = next((x for x in config.load_hosts() if x.name == job.host), None)
        remote = connect(h, "send") if h else None
        if remote is None:
            ui.error("can't reach that pc to clean up. try again later.")
            return
        dst_host = remote
        inst = steam.scan(remote, steam.find_roots(remote, h.steam_paths))
    lib = next((l for l in inst.libraries if l.path == job.target_library), None) \
        or steam.Library(job.target_library, steam.SteamRoot(job.target_library, "custom"))
    engine.discard(job, dst_host, lib)
    ui.ok("cleaned up. nothing that was there before was touched.")
    console.print()


def reachable_flow() -> None:
    d = distro.detect()
    console.print()
    ui.say("setup", "making this pc reachable…", "q")
    st = sshsetup.reachable_status(d)
    (ui.ok if st.sshd_installed else ui.fail)("ssh server installed" if st.sshd_installed else "ssh server not installed")
    (ui.ok if st.sshd_running else ui.fail)("ssh server running" if st.sshd_running else "ssh server not running")
    (ui.ok if st.rsync_installed else ui.fail)("rsync installed" if st.rsync_installed else "rsync not installed")
    if st.firewall:
        ui.warn(f"firewall ({st.firewall}) is on. port 22 needs to be open.")
    cmds = sshsetup.fix_commands(d, st)
    if cmds:
        ui.say("setup", "these commands fix it:")
        for c in cmds:
            ui.hint(c, 4)
        if ui.confirm("setup", "run them now? (needs sudo)", default=True):
            for c in cmds:
                if not sshsetup.run_interactive(c):
                    ui.error(f"that didn't work: {c}")
                    return
            ui.ok("done")
    if d.family == "steamos":
        ui.warn("steam deck: the 'deck' user has no password by default. run `passwd` once so the other pc can log in.")
    host, user, ifs = sshsetup.this_pc_info()
    console.print()
    ui.say("setup", "this pc is ready. type these on the other pc:", "q")
    console.print(f"  [hint]pc name:[/]   [game]{esc(host.lower())}[/]")
    for i in ifs:
        console.print(f"  [hint]address:[/]   [game]{i.address}[/]  [hint]({i.name})[/]")
    console.print(f"  [hint]username:[/]  [game]{esc(user.lower())}[/]")
    console.print()


def main() -> None:
    if not ui.isatty():
        print("mintadulesteam is interactive. run it in a terminal.", file=sys.stderr)
        sys.exit(2)
    try:
        ui.show_banner()
        d = distro.detect()
        roots = local_check(d)
        if resume_flow(roots):
            return
        while True:
            mode = ui.select("mode", "what do you want to do?", [
                ui.choice("get games from another pc      receive", "receive"),
                ui.choice("send games to another pc       send", "send"),
                ui.choice("make this pc reachable         set up ssh on this pc", "reachable"),
                ui.choice("quit", "quit"),
            ])
            if mode == "quit":
                return
            if mode == "reachable":
                reachable_flow()
                continue
            copy_flow(mode, roots)
            return
    except (ui.Quit, KeyboardInterrupt):
        console.print()
        console.print("[hint]bye.[/]")
        sys.exit(130)
