"""The MCP tools a JavaScript or TypeScript file declares (t-44d9a62fb5), read
from its words and brackets: an object holding a name and an inputSchema, or a
registerTool call. Nothing is run, and no JavaScript parser is needed: only
literals are understood, and everything else is stepped over by its brackets.
Matching the text alone is not enough - it lost a tool whose schema also had a
property called name (t-85d5d95e87).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

_TOKEN = re.compile(r"""(?P<skip>\s+|//[^\n]*|/\*.*?\*/)|(?P<word>[A-Za-z_$][\w$]*|\d[\w.]*)"""
                    r"""|(?P<str>"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*')|(?P<punct>=>|\.\.\.|.)""", re.S)
_REGEX = re.compile(r"/(?![*/])(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\[\n])+/[a-z]*")
_BEFORE_REGEX = {"return", "typeof", "case", "in", "of", "do", "else", "void", "delete", "throw", "new", "await", "yield"}
_ENDS = (",", "}", "]", ")", ";")


@dataclass
class Tool:
    name: str
    line: int
    does: str = ""
    shape: dict = field(default_factory=dict)   # its input schema, as written: JSON schema, or zod's checks by name
    maybe: bool = False                         # declared inside an if


class Code(str):
    """A value that is code and not a literal."""


def _unquote(s: str) -> str:
    s = re.sub(r"\\u\{?([0-9a-fA-F]{4,6})\}?", lambda m: chr(int(m[1], 16)), s)
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t", "r": "", "\n": ""}.get(m[1], m[1]), s, flags=re.S)


def _template(text: str, i: int) -> tuple[str, int]:
    """A template from its backtick: its words, a value put into it as an ellipsis, and where it ends."""
    out, i = [], i + 1
    while i < len(text) and text[i] != "`":
        if text[i] == "\\":
            out.append(_unquote(text[i:i + 2]))
            i += 2
        elif text.startswith("${", i):
            deep, i = 1, i + 2
            while i < len(text) and deep:
                if text[i] == "`":
                    i = _template(text, i)[1]
                    continue
                deep += {"{": 1, "}": -1}.get(text[i], 0)
                i += 1
            out.append("…")
        else:
            out.append(text[i])
            i += 1
    return "".join(out), i + 1


def tokens(text: str) -> list[tuple[str, str, int]]:
    """Each word, string and bracket, with where it starts. Comments and spaces are gone."""
    out: list[tuple[str, str, int]] = []
    i = 0
    while i < len(text):
        if text[i] == "`":
            s, end = _template(text, i)
            out.append(("str", s, i))
            i = end
            continue
        if text[i] == "/" and (not out or out[-1][0] == "punct" and out[-1][1] not in (")", "]", "}") or out[-1][0] == "word" and out[-1][1] in _BEFORE_REGEX):
            m = _REGEX.match(text, i)
            if m:
                out.append(("regex", m[0], i))
                i = m.end()
                continue
        m = _TOKEN.match(text, i)
        if m.lastgroup == "str":
            out.append(("str", _unquote(m[0][1:-1]), i))
        elif m.lastgroup != "skip":
            out.append((m.lastgroup, m[0], i))
        i = m.end()
    return out


def _literal(T: list, i: int):
    """The value starting at token i, and the token after it: an object as a
    dict, a list as a list, strings joined with + as one; anything else as Code."""
    start, n = i, len(T)
    if i < n and T[i][0] == "str":
        s, i = T[i][1], i + 1
        while i + 1 < n and T[i][1] == "+" and T[i + 1][0] == "str":
            s, i = s + T[i + 1][1], i + 2
        if i >= n or T[i][0] == "punct" and T[i][1] in _ENDS:
            return s, i
        i = start
    elif i < n and T[i][0] == "punct" and T[i][1] in "{[":
        got = _object(T, i) if T[i][1] == "{" else _list(T, i)
        if got and (got[1] >= n or T[got[1]][1] in _ENDS):
            return got
    deep = 0
    while i < n:
        c = T[i][1] if T[i][0] == "punct" else ""
        if c in ("(", "[", "{"):
            deep += 1
        elif c in (")", "]", "}"):
            if not deep:
                break
            deep -= 1
        elif c in (",", ";") and not deep:
            break
        i += 1
    return Code(" ".join(t[1] for t in T[start:i])), i


def _object(T: list, i: int):
    """The object whose bracket is token i, or None when it is a block of code."""
    out, i, n = {}, i + 1, len(T)
    while i < n and T[i][1] != "}":
        if T[i][1] == ",":
            i += 1
        elif T[i][0] in ("word", "str") and i + 1 < n and T[i + 1][0] == "punct" and T[i + 1][1] == ":":
            out[T[i][1]], i = _literal(T, i + 2)
        elif T[i][0] in ("word", "str") or T[i][1] in ("...", "["):   # a shorthand, a method, a spread: nothing to read
            _, i = _literal(T, i)
        else:
            return None
        if i < n and T[i][1] not in (",", "}") and T[i - 1][1] != ",":
            return None
    return (out, i + 1) if i < n else None


def _list(T: list, i: int):
    out, i, n = [], i + 1, len(T)
    while i < n and T[i][1] != "]":
        if T[i][1] == ",":
            i += 1
            continue
        was = i
        v, i = _literal(T, i)
        if i == was:
            return None
        out.append(v)
    return (out, i + 1) if i < n else None


def zod(shape: dict) -> dict[str, tuple[str, bool]]:
    """What zod's checks ask for by name: each one's kind, and whether it is needed."""
    out = {}
    for k, v in shape.items():
        v = v if isinstance(v, Code) else ""
        kind = re.search(r"\. (\w+)", v)
        out[k] = (kind[1] if kind else "", not re.search(r"\. (optional|default)\b", v))
    return out


def _words(v) -> str:
    return v if isinstance(v, str) and not isinstance(v, Code) else ""


def _shape_of(v) -> dict:
    return v if isinstance(v, dict) else {}


def tools(text: str) -> tuple[list[Tool], list[int]]:
    """The tools a file declares, and the lines that register one whose name is not written there."""
    T = tokens(text)
    found: list[Tool] = []
    unread: list[int] = []
    ifs: list[bool] = []       # for each open block, whether it is an if's
    parens: list[bool] = []    # for each open bracket, whether it is an if's
    mcp, closed_if, i = "modelcontextprotocol" in text, False, 0

    def line(at: int) -> int:
        return text.count("\n", 0, T[at][2]) + 1

    def word(at: int) -> str:
        return T[at][1] if 0 <= at < len(T) else ""
    while i < len(T):
        kind, c, _ = T[i]
        if kind == "punct" and c == "(":
            parens.append(word(i - 1) == "if")
        elif kind == "punct" and c == ")":
            closed_if = parens.pop() if parens else False
        elif kind == "punct" and c == "{":
            got = _object(T, i) if word(i + 2) == ":" else None
            if got and _words(got[0].get("name")) and "inputSchema" in got[0]:
                o = got[0]
                found.append(Tool(o["name"], line(i), _words(o.get("description")), _shape_of(o["inputSchema"]), any(ifs)))
                i = got[1]
                continue
            ifs.append(word(i - 1) == ")" and closed_if or word(i - 1) == "else")
        elif kind == "punct" and c == "}" and ifs:
            ifs.pop()
        elif kind == "word" and word(i + 1) == "(" and word(i - 1) == "." and (c == "registerTool" or c == "tool" and mcp):
            if i + 2 < len(T) and T[i + 2][0] == "str":
                args, j = [], i + 3
                while len(args) < 2 and word(j) == ",":
                    v, j = _literal(T, j + 1)
                    args.append(v)
                if c == "registerTool":
                    o = _shape_of(args[0]) if args else {}
                    found.append(Tool(T[i + 2][1], line(i), _words(o.get("description")), _shape_of(o.get("inputSchema")), any(ifs)))
                else:
                    found.append(Tool(T[i + 2][1], line(i), _words(args[0]) if args else "", next((a for a in args if isinstance(a, dict)), {}), any(ifs)))
            else:
                unread.append(line(i))
        i += 1
    return found, unread
