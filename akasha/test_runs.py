"""Collect fresh per-case evidence from a required check. Never accept files left by a prior run."""

from __future__ import annotations

import json
import os
import re
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

_EXE = r'(?:python(?:\d+(?:\.\d+)?)?|py)(?:\.exe)?'
_PYTHON = rf'(?:"(?:[^"]*[/\\])?{_EXE}"|(?:[^\s"&|;<>]*[/\\])?{_EXE})(?:\s+-(?:B|u|X\s+utf8|3(?:\.\d+)?))*\s+-m\s+'
_UNIT = re.compile(r"^(" + _PYTHON + r")unittest(?=\s|$)")
_PYTEST = re.compile(r"^(?:" + _PYTHON + r")?(?:[^\s]*[/\\])?pytest(?:\.exe)?(?=\s|$)")


def _junit(raw: bytes):
    if b"<!" in raw or b"\x00" in raw:
        return
    for node in ET.fromstring(raw).iter("testcase"):
        if any(item.tag in ("skipped", "failure", "error") for item in node):
            continue
        if node.get("status", "passed") not in ("run", "passed"):
            continue
        path, name = node.get("file"), node.get("name")
        if not path or not name:
            continue
        # pytest's xunit1 file plus classname distinguish same-named methods.
        if path.endswith(".py"):
            owner = node.get("classname", "").split(".")[-1]
            if owner and owner != Path(path).stem:
                name = owner + "." + name
            name = name.split("[", 1)[0]
        yield path, name


def _javascript(raw: bytes):
    for suite in json.loads(raw)["testResults"]:
        for case in suite.get("assertionResults", ()):
            if case.get("status") == "passed":
                yield suite["name"], case["title"]


def run(command: str, folder: Path, tree: Path, shell) -> tuple[str, str, set[str]]:
    """Use standard runner output from this invocation, outside the checkout. Unknown output proves nothing."""
    with tempfile.TemporaryDirectory(prefix="akasha-tests-") as tmp:
        report = Path(tmp).resolve() / "cases"
        env = {"AKASHA_TEST_REPORT": str(report)}
        unit = _UNIT.match(command)
        if unit:
            prefix = unit[1].rsplit("-m", 1)[0]
            runner = Path(__file__).resolve().with_name("unittest_report.py")
            command = prefix + f'"{runner}"' + command[unit.end():]
        elif _PYTEST.match(command):
            options = os.environ.get("PYTEST_ADDOPTS", "")
            env["PYTEST_ADDOPTS"] = f'{options} --junitxml="{report.as_posix()}" -o junit_family=xunit1'
        status, detail = shell(command, folder, env=env)
        if status != "PASS" or not report.is_file() or report.is_symlink() or report.stat().st_nlink != 1:
            return status, detail, set()
        try:
            if report.stat().st_size > 32_000_000:
                return status, detail, set()
            raw = report.read_bytes()
            rows = json.loads(raw) if unit else _junit(raw) if raw.lstrip().startswith(b"<") else _javascript(raw)
            passed = set()
            for path, name in rows:
                absolute = (folder / path).resolve()
                if absolute.is_relative_to(tree.resolve()) and isinstance(name, str):
                    passed.add(absolute.relative_to(tree.resolve()).as_posix() + "::" + name)
            return status, detail, passed
        except (OSError, KeyError, ValueError, AttributeError, TypeError, ET.ParseError, RecursionError):
            return status, detail, set()
