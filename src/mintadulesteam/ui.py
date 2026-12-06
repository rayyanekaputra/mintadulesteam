"""Look and feel: theme, banner, phase tags, prompts. All user-facing text is lowercase."""

from __future__ import annotations

import re
import sys
from importlib import resources

import questionary
from questionary import Choice, Separator, Style
from rich.console import Console
from rich.theme import Theme

from . import __version__

PHASE_COLOR = {
    "check": "blue", "network": "blue", "remote": "blue", "connect": "blue", "setup": "blue",
    "mode": "magenta", "games": "magenta", "target": "magenta",
    "transfer": "cyan", "verify": "cyan",
    "done": "green", "resume": "yellow", "error": "red",
}

THEME = Theme({
    **{f"phase.{k}": f"bold {v}" for k, v in PHASE_COLOR.items()},
    "ok": "green",
    "fail": "bold red",
    "warn": "yellow",
    "hint": "dim",
    "game": "bold",
    "num": "cyan",
    "q": "bold",
    "logo": "bold magenta",
    "tagline": "dim",
})

console = Console(theme=THEME, highlight=False)

_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def esc(text: str) -> str:
    """Escape rich markup in dynamic text (paths, names)."""
    return text.replace("[", "\\[")


def low(text: str) -> str:
    return text.lower()


# ---------- banner ----------

# keep this true: see "privacy" in TECHNICAL.md
PRIVACY_LINES = ("we dont touch your steam account. no login, no passwords, no internet.",
                 "we only read steams local game list and copy files between your own pcs.")
PRIVACY_NOTE = " ".join(PRIVACY_LINES)

def banner_text() -> str:
    raw = resources.files("mintadulesteam").joinpath("assets/ascii.txt").read_text(encoding="utf-8")
    return "\n".join(l.rstrip() for l in _ANSI.sub("", raw).splitlines() if l.strip())


def show_banner() -> None:
    art = banner_text()
    width = max(len(l) for l in art.splitlines())
    tagline = f"copy steam games between pcs. created by rayyanekaputra and opus 5.5  v{__version__}"
    console.print()
    if console.width >= width + 2:
        console.print(art, style="logo")
    else:
        console.print("minta dong steam", style="logo")
    console.print(f"  {tagline}", style="tagline")
    console.print(f"  [ok]🔒[/] [tagline]{PRIVACY_LINES[0]}[/]")
    console.print(f"     [tagline]{PRIVACY_LINES[1]}[/]")
    console.print()


# ---------- output helpers ----------

def tag(phase: str) -> str:
    return f"[phase.{phase}]\\[{phase}][/]"


def say(phase: str, text: str, style: str = "") -> None:
    body = f"[{style}]{low(text)}[/]" if style else low(text)
    console.print(f"{tag(phase)} {body}")


def ok(text: str, hint: str = "") -> None:
    h = f"  [hint]{esc(low(hint))}[/]" if hint else ""
    console.print(f"  [ok]✓[/] {low(text)}{h}")


def fail(text: str, hint: str = "") -> None:
    h = f"  [hint]{esc(low(hint))}[/]" if hint else ""
    console.print(f"  [fail]✗ {low(text)}[/]{h}")


def warn(text: str) -> None:
    console.print(f"  [warn]! {low(text)}[/]")


def hint(text: str, indent: int = 4) -> None:
    console.print(" " * indent + f"[hint]{low(text)}[/]")


def error(text: str) -> None:
    console.print(f"{tag('error')} [fail]{low(text)}[/]")


# ---------- prompts ----------

def _style(phase: str) -> Style:
    color = PHASE_COLOR.get(phase, "magenta")
    return Style([
        ("qmark", f"fg:ansi{color} bold"),
        ("question", "bold"),
        ("answer", "fg:ansimagenta bold"),
        ("pointer", "fg:ansimagenta bold"),
        ("highlighted", "fg:ansimagenta bold"),
        ("selected", "fg:ansimagenta"),
        ("separator", "fg:ansibrightblack"),
        ("instruction", "fg:ansibrightblack"),
        ("text", ""),
        ("disabled", "fg:ansibrightblack italic"),
    ])


class Quit(Exception):
    """User pressed ctrl+c / esc at a prompt."""


def _ask(q):
    ans = q.ask()
    if ans is None:
        raise Quit()
    return ans


def select(phase: str, question: str, choices: list, instruction: str = "(↑↓ to move, enter to pick)"):
    return _ask(questionary.select(
        low(question), choices=choices, qmark=f"[{phase}]", pointer="›",
        instruction=low(instruction), style=_style(phase), use_shortcuts=False,
    ))


def checkbox(phase: str, question: str, choices: list, instruction: str = "(space to select, type to search, enter to confirm)"):
    return _ask(questionary.checkbox(
        low(question), choices=choices, qmark=f"[{phase}]", pointer="›",
        instruction=low(instruction), style=_style(phase), use_search_filter=True, use_jk_keys=False,
    ))


def text(phase: str, question: str, default: str = "", validate=None) -> str:
    return _ask(questionary.text(low(question), default=default, qmark=f"[{phase}]", style=_style(phase), validate=validate)).strip()


def path(phase: str, question: str) -> str:
    return _ask(questionary.path(low(question), qmark=f"[{phase}]", style=_style(phase), only_directories=True)).strip()


def confirm(phase: str, question: str, default: bool = False) -> bool:
    return _ask(questionary.confirm(low(question), default=default, qmark=f"[{phase}]", style=_style(phase)))


def choice(title: str, value=None, disabled: str | None = None) -> Choice:
    return Choice(title=low(title), value=value if value is not None else title, disabled=low(disabled) if disabled else None)


def separator(text: str = "") -> Separator:
    return Separator(low(text)) if text else Separator()


def isatty() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()
