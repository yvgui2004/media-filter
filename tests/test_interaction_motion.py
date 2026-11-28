"""P1 interaction polish: filtered empty state, guide reveal, caret, toast."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from mediafilter.config import Config
from mediafilter.core.models import FileRecord
from mediafilter.i18n import Translator
from mediafilter.ui.empty_state import FilmStrip
from mediafilter.ui.main_window import MainWindow
from mediafilter.ui.select_field import SelectField
from mediafilter.ui.tokens import LIGHT
from mediafilter.ui.widgets.mode_switch import AiModeSwitch, ModePopover
from mediafilter.ui.widgets.settings_dialog import SettingsDialog

LOCALES = Path(__file__).parents[1] / "src" / "mediafilter" / "i18n" / "locales"


@pytest.fixture(scope="module")
def qt_app():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def _records() -> list[FileRecord]:
    return [
        FileRecord(Path("C:/media/a.mp4"), "a.mp4", "mp4", 1024),
        FileRecord(Path("C:/media/b.mkv"), "b.mkv", "mkv", 2048),
    ]


def _window(qt_app, tmp_path) -> MainWindow:
    assert qt_app is not None
    translator = Translator(LOCALES)
    translator.set_fallback("en")
    translator.set_language("zh")
    config = Config.load(tmp_path / "cfg.json")
    config.first_run_done = True
    config.first_run_prompted = True
    config.guide_dismissed = True
    win = MainWindow(translator, config)
    win.resize(1000, 700)
    win.show()
    qt_app.processEvents()
    return win


def test_empty_search_swaps_to_filtered_page_and_clear_filters_restores_it(
    qt_app, tmp_path
):
    win = _window(qt_app, tmp_path)
    try:
        records = _records()
        win._model.set_records(records)
        win._populate_filter_formats(records)
        win._rebuild_tag_combo()
        win._sync_empty_state()
        assert win._stack.currentWidget() is win._view

        win._search.setText("zzzz-no-match")
        assert win._proxy.rowCount() == 0
        assert win._stack.currentWidget() is win._empty_filter
        assert win._empty_filter._title.text() == win._tr("empty.filtered_title")
        assert win._empty_filter._primary_icon == "refresh"

        win._clear_filters()
        assert win._search.text() == ""
        assert win._filter_combo.currentIndex() == 0
        assert win._tag_combo.currentIndex() == 0
        assert win._proxy.rowCount() == len(records)
        assert win._stack.currentWidget() is win._view
        assert win._toast.isVisible()
        assert win._toast._label.text() == win._tr("toast.filters_cleared")
    finally:
        win.close()


def test_guide_bar_reveals_and_collapses_without_motion(qt_app, tmp_path, monkeypatch):
    monkeypatch.setattr("mediafilter.ui.motion.animations_enabled", lambda: False)
    win = _window(qt_app, tmp_path)
    try:
        win._config.first_run_done = False
        win._config.first_run_prompted = True
        win._config.guide_dismissed = False
        win._update_guide_bar()
        assert win._guide.isVisible()
        assert win._guide.height() == 40

        win._dismiss_guide()
        assert not win._guide.isVisible()
        assert win._config.guide_dismissed is True
        # Restored so the next reveal can start from the full height again.
        assert win._guide.minimumHeight() == 40
    finally:
        win.close()


def test_popover_flips_caret_while_open(qt_app, tmp_path):
    win = _window(qt_app, tmp_path)
    try:
        assert win._ai.caret._open is False
        win._ai.caret.click()
        qt_app.processEvents()
        assert win._ai._popover is not None
        assert win._ai.caret._open is True

        win._ai._popover.close()
        qt_app.processEvents()
        assert win._ai.caret._open is False
    finally:
        win.close()


def test_busy_button_pulses_and_stops(qt_app, tmp_path, monkeypatch):
    monkeypatch.setattr(
        "mediafilter.ui.widgets.mode_switch.animations_enabled", lambda: True
    )
    win = _window(qt_app, tmp_path)
    try:
        win._ai.set_busy(True)
        assert win._ai._pulse is not None
        assert win._ai.main.text_label.text() == win._tr("toolbar.ai_stop")

        win._ai.set_busy(False)
        assert win._ai._pulse is None
        effect = win._ai.main.icon_label.graphicsEffect()
        assert effect is None or effect.opacity() == 1.0
    finally:
        win.close()


def test_switching_mode_shows_a_toast(qt_app, tmp_path):
    win = _window(qt_app, tmp_path)
    try:
        win._on_mode_changed("cloud")
        assert win._toast.isVisible()
        expected = win._tr(
            "toast.mode_switched", mode=win._tr("mode.cloud.name")
        )
        assert win._toast._label.text() == expected
    finally:
        win.close()


def test_popover_explains_empty_tags_in_hybrid_mode(qt_app):
    pop = ModePopover(lambda key, **_: key, LIGHT, tags_count=0)
    try:
        assert pop.width() == 360
        assert pop.cards["hybrid"].scope.text() == "mode.scope_hybrid"
        assert pop.cards["cloud"].strip._uploaded == 8
        pop.set_mode("hybrid")
        assert pop.warning.text() == "mode.popover_need_labels"
        assert not pop.warning.isHidden()
        pop.set_tags_count(2)
        assert pop.warning.isHidden()
        pop.set_tags_count(0)
        pop.set_mode("cloud")
        assert pop.warning.isHidden()
        pop.set_mode("local")
        assert pop.warning.isHidden()
    finally:
        pop.close()


def test_popover_stays_open_only_for_hybrid_without_labels(qt_app, monkeypatch):
    assert qt_app is not None
    # Keep the retract immediate: this test is about which picks close the
    # menu, not the confirmation beat before it animates away.
    monkeypatch.setattr(
        "mediafilter.ui.widgets.mode_switch.animations_enabled", lambda: False
    )
    switch = AiModeSwitch(lambda key, **_: key, LIGHT)
    switch.set_custom_count(0)
    switch._toggle_popover()
    pop = switch._popover
    assert pop is not None
    try:
        pop.cards["hybrid"].click()
        assert switch.mode() == "hybrid"
        assert pop.isVisible()
        assert pop.warning.isVisible()

        pop.cards["cloud"].click()
        assert switch.mode() == "cloud"
        assert not pop.isVisible()
        assert not pop.warning.isVisible()
    finally:
        pop.close()


def _press(widget) -> None:
    pos = QPointF(5, 5)
    event = QMouseEvent(
        QEvent.Type.MouseButtonPress, pos, pos,
        Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    widget.mousePressEvent(event)


def test_second_click_on_select_field_arrow_retracts(qt_app):
    assert qt_app is not None
    field = SelectField("格式")
    field.addItems(["全部", "MP4"])
    field._popup_closed()          # what Qt does when the popup closes
    assert field._suppress_open
    _press(field)                  # replayed press from the closing click
    assert field._popup is None
    assert field._suppress_open is False


def test_clicking_a_select_option_picks_it(qt_app):
    assert qt_app is not None
    field = SelectField("格式")
    field.addItems(["全部", "MP4", "MKV"])
    field.open_popup()
    assert field._popup is not None
    menu = field._popup._list
    assert menu is not None
    target = menu.item(2)
    QTest.mouseClick(
        menu.viewport(), Qt.MouseButton.LeftButton,
        pos=menu.visualItemRect(target).center(),
    )
    assert field.currentText() == "MKV"
    assert field._popup is None


def test_film_strip_frames_keep_clear_of_the_widget_edge(qt_app):
    # The first-paint opacity pixmap rounds down at 125%/150% scaling; any
    # frame border touching the widget edge loses its outer row.
    assert qt_app is not None
    film = FilmStrip()
    try:
        for index in range(5):
            rect = film._frame_rect(index)
            assert rect.top() >= 1
            assert rect.left() >= 1
            assert rect.bottom() <= film.height() - 1
            assert rect.right() <= film.width() - 1
    finally:
        film.deleteLater()


def test_second_click_on_mode_caret_retracts(qt_app):
    assert qt_app is not None
    switch = AiModeSwitch(lambda key, **_: key, LIGHT)
    switch._on_popover_closed()    # popup closed by the first caret click
    switch._toggle_popover()       # replayed click must not reopen
    assert switch._popover is None


def test_settings_dialog_matches_main_window_proportion(qt_app):
    assert qt_app is not None

    def tr(key, **_kwargs):
        return key

    settings = SettingsDialog(Config(), tr, None, tokens=LIGHT)
    welcome = SettingsDialog(Config(), tr, None, tokens=LIGHT, variant="first_run")
    try:
        assert settings.width() == 1035
        assert 598 <= settings.height() <= 656
        if settings.height() == 656:
            # 1200:760 main window, at 75% scale, enlarged 1.15x.
            assert abs(settings.width() / settings.height() - 1200 / 760) < 0.01
        assert welcome.width() == 760
        assert 620 <= welcome.height() <= 815
    finally:
        settings.close()
        welcome.close()