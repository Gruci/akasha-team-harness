"""What a comment is, in the language of a file.

A rule of one line (the rule `tls` of ops.py, a rule of the team in lines.py) passes a line that is only a comment:
a text about a problem is not the problem. The start of a line does not tell what the line is:

    /* the old client */ send(url, {rejectUnauthorized: false})     the code after the comment runs
    *rows() {                                                        a method of JavaScript
    *total = 0                                                       Go: a value through a pointer
     * rejectUnauthorized: false                                     a comment only between /* and */
    ## The rules of the day                                          Python: a line of a prompt, in a text

So `only` reads the whole text of the file once. A line is only a comment when it has a comment and no code outside
it. Python tells where its comments are (tokenize). For each other language `only` is no parser, and a comment that
it takes for one by mistake hides code from a rule. So it trusts little:

- A comment of more lines counts only when its mark is the first thing of its line. After code on the same line the
  mark can be in a pattern or in a text that Akasha does not know (`if (x) /[/*]/.test(y)`): the lines after it
  count as code.
- A mark inside a text is no mark. `only` keeps where a text is open that can run over lines: a text between two
  ` of JavaScript, with the code of each `${…}` in it, a text of SQL, a text that goes on after a `\\` at the end of
  the line, an example between two ``` of a document, the lines under `|` or `>` of YAML, and the lines between
  `<<` and its word in a shell script.
- A comment of more lines that never ends is none, and neither is one that holds the start of a comment as the
  first thing of a line: the mark that opened it was in a text. Each of its lines counts as code.

Where it cannot tell, the line is code: a rule then reads a line too many, and not one too few. In a file of a
language that LANGUAGES does not name, no line is a comment.

One limit stays. `only` does not know each text of each language. A line that starts with the mark of a comment
inside a text that it does not know counts as a comment: a text of more lines in Ruby or in Rust."""

from __future__ import annotations

import io
import posixpath
import re
import tokenize
from dataclasses import dataclass, field, replace

from akasha import core


@dataclass(frozen=True)
class Marks:
    """How a language writes a comment, and the texts that can hold the marks of one."""
    line: tuple[str, ...] = ()                 # a comment from the mark to the end of the line
    block: tuple[str, str] | None = None       # the two ends of a comment that can run over more lines
    quotes: str = ""                           # a text on one line starts and ends with one of these
    long: tuple[str, ...] = ()                 # a text between two of these can run over more lines
    script: bool = False                       # JavaScript: /…/ is a pattern, and ${…} inside `…` is code
    fence: tuple[str, ...] = ()                # a document: the lines between two of these are an example
    under: bool = False                        # YAML: the lines that stand further in under `|` or `>` are a text
    until: bool = False                        # a shell script: the lines between `<<WORD` and WORD are a text


@dataclass
class Place:
    """Where the reading is at the end of a line."""
    inside: bool = False                           # in a comment of more lines
    text: str = ""                                 # the mark of the text that is open
    held: list[int] = field(default_factory=list)  # JavaScript: for each ${ that is open, the { open inside it


PYTHON = core.PY + (".pyi",)
HASH = Marks(line=("#",))
SLASH = Marks(("//",), ("/*", "*/"), "\"'")
LANGUAGES: dict[tuple[str, ...], Marks] = {
    PYTHON + (".rb", ".r", ".pl", ".ps1", ".cfg", ".ini", ".conf", ".properties"): HASH,
    (".sh", ".bash", ".zsh", ".tf"): replace(HASH, until=True),
    (".yml", ".yaml"): replace(HASH, under=True),
    (".toml",): Marks(("#",), None, "\"'", ('"""', "'''")),
    core.JS: replace(SLASH, long=("`",), script=True),
    (".go",): replace(SLASH, long=("`",)),
    (".java", ".kt", ".kts", ".scala", ".swift", ".groovy", ".gradle", ".dart"): replace(SLASH, long=('"""',)),
    (".c", ".h", ".cc", ".cpp", ".hpp", ".cs", ".rs", ".php", ".scss", ".less", ".proto"): SLASH,
    (".css",): Marks(block=("/*", "*/"), quotes="\"'"),
    (".sql",): Marks(("--",), ("/*", "*/"), "\"", ("'",)),
    (".html", ".htm", ".xml", ".svg"): Marks(block=("<!--", "-->")),
    (".md",): Marks(block=("<!--", "-->"), fence=("```", "~~~")),
}
NAMES = {"Dockerfile": replace(HASH, until=True), "Makefile": HASH}       # a file that its name tells, not its end
YAML_TEXT = re.compile(r"(?:^|[\s:-])[|>][+-]?[1-9]?[+-]?[ \t]*(?:#.*)?$")
SHELL_TEXT = re.compile(r"""(?<!<)<<-?[ \t]*(['"]?)([A-Za-z_]\w*)\1(?!<)""")
MARK = "﻿"                                      # the mark of the byte order at the start of a file: no code
# JavaScript: a / after one of these, or at the start of a line, starts a pattern and is no division
BEFORE_PATTERN = "(,=:[!&|?{};+-*%~^>"
WORD_BEFORE_PATTERN = re.compile(r"(?:^|[^\w$.])(?:return|typeof|case|in|of|void|yield|await|throw|else|do)$")


def of(path: str) -> Marks | None:
    """The marks of the language of the file, or None for a language that Akasha does not know."""
    known = next((marks for ends, marks in LANGUAGES.items() if path.endswith(ends)), None)
    return known or NAMES.get(posixpath.basename(path))


def _pattern(line: str, at: int) -> int:
    """Where the pattern of JavaScript ends that starts at the slash `at`, or `at` when none starts there."""
    head = line[:at].rstrip()
    if head and head[-1] not in BEFORE_PATTERN and not WORD_BEFORE_PATTERN.search(head):
        return at
    end, group = at + 1, False
    while end < len(line):
        char = line[end]
        if char == "\\":
            end += 1
        elif char in "[]":
            group = char == "["
        elif char == "/" and not group:
            return end
        end += 1
    return at


def _code(marks: Marks, line: str, at: int, place: Place) -> int:
    """Read the letter of code at `at`: it can open a text, and in JavaScript it can be a pattern or the end of a
    `${…}`. Gives the place of the next letter."""
    long = next((mark for mark in marks.long if line.startswith(mark, at)), "")
    if long:
        place.text = long
        return at + len(long)
    char = line[at]
    if char in marks.quotes:
        place.text = char
    elif marks.script and char == "/":
        at = _pattern(line, at)
    elif place.held and char == "{":
        place.held[-1] += 1
    elif place.held and char == "}":
        if place.held[-1]:
            place.held[-1] -= 1
        else:
            place.held.pop()
            place.text = "`"                           # the code of the ${…} ends: the text around it goes on
    return at + 1


def _line(marks: Marks, line: str, place: Place) -> tuple[bool, bool]:
    """(the line has code, it has a comment). `place` is where the line before ended, and then where this one
    ends."""
    code = said = False
    at = 0
    while at < len(line):
        char = line[at]
        if place.inside:
            said = True
            end = line.find(marks.block[1], at)
            if end < 0:
                break
            place.inside, at = False, end + len(marks.block[1])
        elif place.text:
            code = True
            if char == "\\":
                at += 2
            elif line.startswith(place.text, at):
                at, place.text = at + len(place.text), ""
            elif marks.script and place.text == "`" and line.startswith("${", at):
                at, place.text = at + 2, ""
                place.held.append(0)
            else:
                at += 1
        elif char.isspace():
            at += 1
        elif marks.block and line.startswith(marks.block[0], at):
            said = True
            end = line.find(marks.block[1], at + len(marks.block[0]))
            if end >= 0:
                at = end + len(marks.block[1])
                continue
            # It does not end on this line. As the first thing of the line it is a comment of more lines. After
            # code its mark can be in a text that Akasha does not know: the lines after it then count as code
            place.inside = not code
            break
        elif line.startswith(marks.line, at):
            said = True
            break
        else:
            code = True
            at = _code(marks, line, at, place)
    if place.text and place.text not in marks.long and not line.rstrip("\r").endswith("\\"):
        place.text = ""                                # a text of one line ends with its line
    return code, said


def _python(text: str) -> dict[int, str]:
    """The lines of a Python file that are only a comment, as Python reads them. After a place that Python cannot
    read, each line counts as code: the rule `parse` of code.py names such a file."""
    found: dict[int, str] = {}
    try:
        for token in tokenize.generate_tokens(io.StringIO(text).readline):
            if token.type == tokenize.COMMENT and not token.line[:token.start[1]].strip():
                found[token.start[0]] = token.line.strip()
    except (tokenize.TokenError, SyntaxError, ValueError):
        pass
    return found


def _depth(line: str) -> int | None:
    """YAML: when the line opens a text (`key: |`), the depth of its key. The text is each line after it that
    stands further in. A text that is an item of a list itself (`- |`) stands under its dash."""
    bare = line.lstrip(" ")
    if bare.startswith("#") or not YAML_TEXT.search(bare):
        return None
    depth = len(line) - len(bare)
    while bare.startswith("- ") and bare[2:].lstrip(" ")[:1] not in ("|", ">"):
        depth, bare = depth + len(bare) - len(bare[2:].lstrip(" ")), bare[2:].lstrip(" ")
    return depth


def _texts(marks: Marks, lines: list[str]) -> set[int]:
    """The numbers of the lines that are inside a text which the lines themselves tell: an example of a document,
    a text of YAML, and a text of a shell script. No line of them is a comment."""
    found: set[int] = set()
    fenced, depth, word = False, None, ""
    for number, line in enumerate(lines, 1):
        bare = line.strip()
        if marks.fence:
            fence = bare.startswith(marks.fence)
            fenced = fenced != fence
            if fenced or fence:
                found.add(number)
        elif marks.under:
            if depth is not None and (not bare or len(line) - len(line.lstrip(" ")) > depth):
                found.add(number)
            else:
                depth = _depth(line)
        elif marks.until:
            if word:
                found.add(number)
                word = "" if bare == word else word
            elif not bare.startswith("#") and "((" not in line and (opened := SHELL_TEXT.search(line)):
                word = opened.group(2)             # not `$(( 1 << n ))`: that moves the bits of a number
    return found


def _marked(marks: Marks, text: str) -> dict[int, str]:
    """The lines that are only a comment, in a language with the marks."""
    found: dict[int, str] = {}
    starts = marks.line + ((marks.block[0],) if marks.block else ()) + marks.long
    place = Place()
    open_lines: list[int] = []                         # the lines of the comment of more lines that is open
    lines = text.split("\n")
    texts = _texts(marks, lines) if marks.fence or marks.under or marks.until else set()
    for number, line in enumerate(lines, 1):
        if number == 1 and line.startswith("#!"):
            found[1] = line.strip()                    # the first line of a script names its program: no code
            continue
        if number in texts:
            continue                                   # a line of a text: no comment
        if place.inside and line.lstrip().startswith(marks.block[0]):
            for old in open_lines:                     # a comment holds no start of a comment: it was none
                del found[old]
            place.inside, open_lines = False, []
        quiet = not (place.inside or place.text or place.held)
        if quiet and not any(mark in line for mark in starts) and not line.rstrip("\r").endswith("\\"):
            continue                                   # nothing starts on this line: it is code, or empty
        code, said = _line(marks, line, place)
        if said and not code:
            found[number] = line.strip()
            if place.inside:
                open_lines.append(number)
        if not place.inside:
            open_lines = []
    for old in open_lines if place.inside else ():     # a comment that never ends is none
        del found[old]
    return found


def only(path: str, text: str) -> dict[int, str]:
    """The number of each line that is only a comment -> the line without the space around it."""
    text = text.removeprefix(MARK)
    if path.endswith(PYTHON):
        return _python(text)
    marks = of(path)
    return _marked(marks, text) if marks else {}


def passes(found: dict[int, str], at: int, line: str) -> bool:
    """True when line `at` is only a comment: `found` is what `only` read. The line has to be the one that `only`
    read: when the lines of the two do not agree, the line counts as code."""
    return found.get(at) == line.removeprefix(MARK).strip()
