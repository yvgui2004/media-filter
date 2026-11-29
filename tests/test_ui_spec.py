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
from PySide6.QtGui import QColor

from mediafilter.ui.tokens import DARK, LIGHT, parse_color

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


TEXT_TOKENS = ("ink", "ink_2", "ink_3", "accent", "amber", "red", "green")
SOFT_PAIRS = (
    ("accent", "accent_soft"),
    ("amber", "amber_soft"),
    ("red", "red_soft"),
)


def _luminance(color: QColor) -> float:
    def channel(value: float) -> float:
        return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4

    return (
        0.2126 * channel(color.redF())
        + 0.7152 * channel(color.greenF())
        + 0.0722 * channel(color.blueF())
    )


def _contrast(fg: QColor, bg: QColor) -> float:
    light, dark = sorted((_luminance(fg), _luminance(bg)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def _over(fg: QColor, bg: QColor) -> QColor:
    alpha = fg.alphaF()
    return QColor(
        round(fg.red() * alpha + bg.red() * (1 - alpha)),
        round(fg.green() * alpha + bg.green() * (1 - alpha)),
        round(fg.blue() * alpha + bg.blue() * (1 - alpha)),
    )


def test_text_tokens_meet_contrast_on_their_backgrounds():
    """§2.2: body text ≥ 4.5:1 on canvas/surface/sunken/header and the soft tints."""
    failures = []
    for name, tokens in (("light", LIGHT), ("dark", DARK)):
        surfaces = {
            key: parse_color(tokens[key])
            for key in ("canvas", "surface", "sunken", "header")
        }
        for fg_name in TEXT_TOKENS:
            fg = parse_color(tokens[fg_name])
            for bg_name, bg in surfaces.items():
                value = _contrast(fg, bg)
                if value < 4.5:
                    failures.append(f"{name}: {fg_name} on {bg_name} = {value:.2f}")
        on_accent = parse_color(tokens["on_accent"])
        accent = parse_color(tokens["accent"])
        value = _contrast(on_accent, accent)
        if value < 4.5:
            failures.append(f"{name}: on_accent on accent = {value:.2f}")
        for fg_name, soft_name in SOFT_PAIRS:
            soft = _over(parse_color(tokens[soft_name]), surfaces["surface"])
            value = _contrast(parse_color(tokens[fg_name]), soft)
            if value < 4.5:
                failures.append(f"{name}: {fg_name} on {soft_name} = {value:.2f}")
    assert not failures, "\n".join(failures)
