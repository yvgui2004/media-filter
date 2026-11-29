"""Guardrails for ``docs/UI_SPEC.md`` (§1, §2, §3, §6.3, §13.2).

These tests read the UI source rather than widgets: a violation is a contract
breach even if the current theme happens to look fine. Allowed exceptions must
carry a ``# ui-spec: color-exception`` / ``# ui-spec: font-exception`` marker on
the same line.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
UI = ROOT / "src" / "mediafilter" / "ui"
SOURCES = sorted(UI.rglob("*.py"))

BARE_CONTROL = re.compile(r"\b(QComboBox|QCheckBox|QGroupBox|QRadioButton)\(")
MESSAGE_BOX = re.compile(r"\bQMessageBox\(")
COLOR_HEX = re.compile(r"#[0-9a-fA-F]{6}\b")
COLOR_SHORT_HEX = re.compile(r"#[0-9a-fA-F]{3,4}\b")
COLOR_RGBA = re.compile(r"rgba\(\s*\d")
COLOR_NAME = re.compile(
    r"""QColor\(\s*["'](white|black|red|green|blue|gray|grey)["']"""
)
FONT_SIZE = re.compile(r"font-size:\s*([0-9]+(?:\.[0-9]+)?)px")
FONT_WEIGHT = re.compile(r"font-weight:\s*(\d+)")
PIXEL_SIZE = re.compile(r"setPixelSize\((\d+)\)")
FIXED_SIZE = re.compile(r"setFixedSize\(\s*(\d+)\s*,\s*(\d+)\s*\)")
EXCEPTION = re.compile(r"#\s*ui-spec:\s*(color|font)-exception")

COLOR_ALLOWED = {"tokens.py", "icons.py"}
MESSAGE_BOX_ALLOWED = {"dialog_base.py"}
WEIGHTS = {400, 500, 600}


def _hits(pattern: re.Pattern[str], *,
          skip: set[str] | frozenset[str] = frozenset()):
    for path in SOURCES:
        if path.name in skip:
            continue
        for number, line in enumerate(
            path.read_text(encoding="utf-8").splitlines(), start=1
        ):
            if pattern.search(line):
                yield path, number, line.strip()


def test_no_bare_qt_controls():
    hits = list(_hits(BARE_CONTROL))
    assert not hits, "\n".join(
        f"{p.relative_to(ROOT)}:{n}: {line}" for p, n, line in hits
    )


def test_message_boxes_only_use_the_themed_helper():
    hits = list(_hits(MESSAGE_BOX, skip=MESSAGE_BOX_ALLOWED))
    assert not hits, "\n".join(
        f"{p.relative_to(ROOT)}:{n}: {line}" for p, n, line in hits
    )


def test_colors_trace_back_to_tokens():
    hits = []
    for path in SOURCES:
        if path.name in COLOR_ALLOWED:
            continue
        for number, line in enumerate(
            path.read_text(encoding="utf-8").splitlines(), start=1
        ):
            if EXCEPTION.search(line):
                continue
            if (COLOR_HEX.search(line) or COLOR_SHORT_HEX.search(line)
                    or COLOR_RGBA.search(line) or COLOR_NAME.search(line)):
                hits.append(f"{path.relative_to(ROOT)}:{number}: {line.strip()}")
    assert not hits, "\n".join(hits)


def test_font_sizes_stay_on_the_scale():
    hits = []
    for path in SOURCES:
        for number, line in enumerate(
            path.read_text(encoding="utf-8").splitlines(), start=1
        ):
            if EXCEPTION.search(line):
                continue
            for value in FONT_SIZE.findall(line):
                if float(value) < 10:
                    hits.append(
                        f"{path.relative_to(ROOT)}:{number}: {line.strip()}"
                    )
            for value in PIXEL_SIZE.findall(line):
                if int(value) < 10:
                    hits.append(
                        f"{path.relative_to(ROOT)}:{number}: {line.strip()}"
                    )
    assert not hits, "\n".join(hits)


def test_font_weights_stay_on_the_scale():
    hits = []
    for path in SOURCES:
        for number, line in enumerate(
            path.read_text(encoding="utf-8").splitlines(), start=1
        ):
            if EXCEPTION.search(line):
                continue
            for value in FONT_WEIGHT.findall(line):
                if int(value) not in WEIGHTS:
                    hits.append(
                        f"{path.relative_to(ROOT)}:{number}: {line.strip()}"
                    )
    assert not hits, "\n".join(hits)


def test_dialogs_are_not_pinned_to_a_large_fixed_size():
    hits = []
    for path in SOURCES:
        for number, line in enumerate(
            path.read_text(encoding="utf-8").splitlines(), start=1
        ):
            for width, height in FIXED_SIZE.findall(line):
                if int(width) >= 600 and int(height) >= 600:
                    hits.append(
                        f"{path.relative_to(ROOT)}:{number}: {line.strip()}"
                    )
    assert not hits, "\n".join(hits)


@pytest.mark.parametrize("name", ["tokens.py", "theme.py", "icons.py"])
def test_style_sources_exist(name):
    assert (UI / name).is_file()
