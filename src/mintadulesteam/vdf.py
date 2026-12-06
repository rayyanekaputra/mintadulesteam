"""Minimal parser/writer for Valve's text KeyValues format (.acf / .vdf).

Keys are kept in their original case and order. Lookups that should be
case-insensitive (Steam is inconsistent, e.g. "AppState" vs "appstate")
go through `get_ci`.
"""

from __future__ import annotations

from typing import Any

VdfDict = dict[str, Any]


class VdfError(ValueError):
    pass


def _tokens(text: str):
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c.isspace():
            i += 1
        elif c == "/" and text.startswith("//", i):
            nl = text.find("\n", i)
            i = n if nl == -1 else nl + 1
        elif c in "{}":
            yield c
            i += 1
        elif c == '"':
            i += 1
            buf = []
            while i < n and text[i] != '"':
                if text[i] == "\\" and i + 1 < n:
                    nxt = text[i + 1]
                    buf.append({"n": "\n", "t": "\t", "\\": "\\", '"': '"'}.get(nxt, "\\" + nxt))
                    i += 2
                else:
                    buf.append(text[i])
                    i += 1
            if i >= n:
                raise VdfError("unterminated string")
            i += 1
            yield ("str", "".join(buf))
        else:
            # unquoted token (rare, but allowed)
            j = i
            while j < n and not text[j].isspace() and text[j] not in '{}"':
                j += 1
            yield ("str", text[i:j])
            i = j


def loads(text: str) -> VdfDict:
    stack: list[VdfDict] = [{}]
    key: str | None = None
    for tok in _tokens(text):
        if tok == "{":
            if key is None:
                raise VdfError("'{' without a key")
            child: VdfDict = {}
            stack[-1][key] = child
            stack.append(child)
            key = None
        elif tok == "}":
            if key is not None or len(stack) == 1:
                raise VdfError("unexpected '}'")
            stack.pop()
        else:
            value = tok[1]
            if key is None:
                key = value
            else:
                stack[-1][key] = value
                key = None
    if key is not None or len(stack) != 1:
        raise VdfError("unexpected end of file")
    return stack[0]


def _quote(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def dumps(data: VdfDict, _depth: int = 0) -> str:
    out = []
    pad = "\t" * _depth
    for k, v in data.items():
        if isinstance(v, dict):
            out.append(f"{pad}{_quote(k)}\n{pad}{{\n{dumps(v, _depth + 1)}{pad}}}\n")
        else:
            out.append(f"{pad}{_quote(k)}\t\t{_quote(str(v))}\n")
    return "".join(out)


def get_ci(d: VdfDict, key: str, default: Any = None) -> Any:
    """Case-insensitive key lookup."""
    if key in d:
        return d[key]
    low = key.lower()
    for k, v in d.items():
        if k.lower() == low:
            return v
    return default


def set_ci(d: VdfDict, key: str, value: Any) -> None:
    """Set a key, reusing the existing key's case if present."""
    low = key.lower()
    for k in d:
        if k.lower() == low:
            d[k] = value
            return
    d[key] = value
