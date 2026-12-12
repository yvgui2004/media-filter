"""Batch processing dialog: fixed layout, task switching and advanced panel."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from mediafilter.config import Config
from mediafilter.core.models import FileRecord, MediaMetadata
from mediafilter.i18n import Translator
from mediafilter.ui.tokens import LIGHT
from mediafilter.ui.widgets.batch_process import BatchProcessDialog, BatchSettings

LOCALES = Path(__file__).parents[1] / "src" / "mediafilter" / "i18n" / "locales"


@pytest.fixture(scope="module")
def qt_app():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


@pytest.fixture
def dialog(qt_app, tmp_path, monkeypatch):
    # The encoder probe runs ffmpeg; layout tests do not need it.
    monkeypatch.setattr(BatchProcessDialog, "_start_probe", lambda self: None)
    tr = Translator(LOCALES)
    tr.set_language("zh")
    tr.set_fallback("en")
    records = []
    for index, ext in enumerate(("mp4", "mkv")):
        path = tmp_path / f"clip_{index}.{ext}"
        path.write_bytes(b"x" * 2048)
        meta = MediaMetadata()
        meta.duration = 60.0
        records.append(FileRecord(path, path.name, ext, 2048, metadata=meta))
    window = BatchProcessDialog(records, tr.tr, [], tokens=LIGHT, config=Config())
    yield window
    window.close()


def test_dialog_fits_the_screen(qt_app, dialog):
    available = qt_app.primaryScreen().availableGeometry()
    # Clamped to the work area, but never smaller than the declared minimum.
    assert dialog.width() == min(960, max(820, available.width() - 48))
    assert dialog.height() == min(760, max(576, available.height() - 48))
    assert set(dialog._cards) == {"remux", "compress", "custom"}
    assert dialog._rail_values["mode"].text() == "压缩转码"


def test_container_label_shares_the_quality_row(qt_app, dialog):
    dialog.show()
    qt_app.processEvents()
    assert dialog._quality_label is not None
    assert dialog._quality_segment is not None
    quality_top = dialog._quality_label.mapTo(dialog, QPoint(0, 0)).y()
    container_label = dialog._container_label
    container_top = container_label.mapTo(dialog, QPoint(0, 0)).y()
    assert abs(quality_top - container_top) <= 1

    container = dialog._fields["container"]
    segment_top = dialog._quality_segment.mapTo(dialog, QPoint(0, 0)).y()
    field_top = container.mapTo(dialog, QPoint(0, 0)).y()
    assert abs(segment_top - field_top) <= 1
    assert dialog._quality_segment.height() == container.height()


def test_custom_output_reveals_the_folder_field(qt_app, dialog):
    dialog.show()
    qt_app.processEvents()
    dialog._on_select("output", "custom")
    for _ in range(5):
        qt_app.processEvents()
    folder = dialog._fields["folder"]
    viewport = dialog._form_scroll.viewport()
    pos = folder.mapTo(viewport, QPoint(0, 0))
    assert folder.isVisible()
    assert pos.y() >= 0
    assert pos.y() + folder.height() <= viewport.height()


def test_picking_a_container_by_mouse_keeps_the_dialog_alive(qt_app, dialog):
    # Selecting a value rebuilds the form, which used to delete the field that
    # owned the open popup inside the popup's own click handler. Qt crashed
    # natively (access violation in Qt6Widgets) when MKV was picked.
    dialog.show()
    qt_app.processEvents()
    field = dialog._fields["container"]
    QTest.mouseClick(
        field, Qt.MouseButton.LeftButton,
        pos=field.rect().center(),
    )
    popup = field._popup
    assert popup is not None
    menu = popup._list
    assert menu is not None
    row = next(
        index for index in range(menu.count())
        if menu.item(index).text() == "MKV"
    )
    QTest.mouseClick(
        menu.viewport(), Qt.MouseButton.LeftButton,
        pos=menu.visualItemRect(menu.item(row)).center(),
    )
    assert field._popup is None
    for _ in range(5):
        qt_app.processEvents()
    assert dialog._settings.container == "mkv"
    assert dialog._fields["container"].currentText() == "MKV"


def test_task_switch_resets_the_form_to_the_top(qt_app, dialog):
    dialog.show()
    qt_app.processEvents()
    dialog._settings.advanced = True
    dialog._settings.output = "custom"
    dialog._settings.folder = str(Path(dialog._records[0].path).parent / "out")
    dialog._refresh_all(rebuild=True)
    qt_app.processEvents()
    dialog._scroll_to_bottom()
    for _ in range(3):
        qt_app.processEvents()
    bar = dialog._form_scroll.verticalScrollBar()
    assert bar.maximum() > 0

    dialog._on_task("remux")
    for _ in range(3):
        qt_app.processEvents()
    assert bar.value() == 0


def test_advanced_summary_hides_while_expanded(qt_app, dialog):
    dialog._settings.advanced = True
    dialog._refresh_all(rebuild=True)
    assert dialog._adv_summary.isHidden()

    dialog._toggle_advanced()
    assert dialog._settings.advanced is False
    assert not dialog._adv_summary.isHidden()


def test_advanced_row_opens_on_click(qt_app, dialog):
    # The disclosure used to be an empty row beside the real content, so it
    # had no size and never received a click.
    dialog.show()
    qt_app.processEvents()
    assert dialog._adv_toggle.isVisible()
    assert dialog._adv_toggle.height() > 0

    QTest.mouseClick(dialog._adv_summary, Qt.MouseButton.LeftButton)
    for _ in range(3):
        qt_app.processEvents()
    assert dialog._settings.advanced is True
    panel = dialog._adv_panel
    assert panel is not None
    # Expanding must lay the panel out before revealing it; otherwise it grows
    # below the fold and the click looks like it did nothing.
    viewport = dialog._form_scroll.viewport()
    top = panel.mapTo(viewport, QPoint(0, 0)).y()
    assert 0 <= top < viewport.height()
    assert top + panel.height() <= viewport.height()

    QTest.mouseClick(dialog._adv_toggle, Qt.MouseButton.LeftButton)
    qt_app.processEvents()
    assert dialog._settings.advanced is False
    assert dialog._adv_panel is None
    assert "audio" not in dialog._fields


def test_changing_container_does_not_rebuild_the_form(qt_app, dialog):
    dialog.show()
    qt_app.processEvents()
    field = dialog._fields["container"]
    field.setCurrentIndex(field.findData("mkv"))
    qt_app.processEvents()
    assert dialog._settings.container == "mkv"
    # A rebuild made every label flash; the field must survive the change.
    assert dialog._fields["container"] is field
    assert field.currentText() == "MKV"


def test_changing_encoder_does_not_rebuild_the_form(qt_app, dialog):
    dialog.show()
    qt_app.processEvents()
    encoder = dialog._fields["encoder"]
    container = dialog._fields["container"]
    encoder.setCurrentIndex(encoder.findData("x265"))
    qt_app.processEvents()
    assert dialog._settings.encoder == "x265"
    # Hardware/CPU switches refresh the dependent fields in place; rebuilding
    # the whole form made every label on the page blink.
    assert dialog._fields["encoder"] is encoder
    assert dialog._fields["container"] is container
    assert container.currentText() == "MP4"
    assert dialog._adv_panel is None


def test_encoder_change_keeps_the_scroll_position(qt_app, dialog):
    dialog.show()
    qt_app.processEvents()
    dialog._toggle_advanced()
    qt_app.processEvents()
    panel = dialog._adv_panel
    preset = dialog._fields["encoder_preset"]
    bar = dialog._form_scroll.verticalScrollBar()
    assert bar.maximum() > 0
    bar.setValue(min(120, bar.maximum()))
    before = bar.value()

    encoder = dialog._fields["encoder"]
    encoder.setCurrentIndex(encoder.findData("x265"))
    qt_app.processEvents()
    # Dependent fields update in place: the panel survives the switch, so the
    # form does not collapse and yank the scroll bar back to the top.
    assert dialog._adv_panel is panel
    assert dialog._fields["encoder_preset"] is preset
    assert "medium" in preset.currentText()
    assert bar.value() == before


def test_container_switch_relabels_the_audio_option(qt_app, dialog):
    dialog.show()
    qt_app.processEvents()
    # Only the AV1 encoders accept WebM on the compress page.
    encoder = dialog._fields["encoder"]
    encoder.setCurrentIndex(encoder.findData("nvenc_av1"))
    qt_app.processEvents()
    dialog._toggle_advanced()
    qt_app.processEvents()
    audio = dialog._fields["audio"]
    container = dialog._fields["container"]
    audio.setCurrentIndex(audio.findData("aac"))
    qt_app.processEvents()

    container.setCurrentIndex(container.findData("webm"))
    qt_app.processEvents()
    assert dialog._settings.container == "webm"
    assert dialog._fields["audio"] is audio
    assert "Opus" in audio.currentText()

    container.setCurrentIndex(container.findData("mp4"))
    qt_app.processEvents()
    assert dialog._fields["audio"] is audio
    assert "AAC" in audio.currentText()


def test_task_switch_removes_fields_inside_grid_layouts(qt_app, dialog):
    dialog.show()
    qt_app.processEvents()
    old_container = dialog._fields["container"]
    old_segment = dialog._quality_segment
    dialog._on_task("remux")
    qt_app.processEvents()
    # The compress page adds its quality/container row as a QGridLayout; the
    # old fields stayed parented to the form and kept painting under the fast
    # convert form (a stray white box beneath the stream strip).
    assert old_container.parent() is None
    assert old_segment.parent() is None


def test_fast_convert_advanced_has_no_cpu_fallback(qt_app, dialog):
    dialog._settings.advanced = True
    dialog._refresh_all(rebuild=True)
    dialog._on_task("remux")
    qt_app.processEvents()
    assert dialog._adv_panel is not None
    # Fast convert copies the video stream, so there is no encoder to fall
    # back from; a greyed-out tick there looked like a broken control.
    assert dialog._fallback_line is None
    assert "编码器预设" not in dialog._adv_summary.text()


def test_compress_hardware_encoder_offers_cpu_fallback(qt_app, dialog):
    dialog._settings.advanced = True
    dialog._settings.encoder = "nvenc_hevc"
    dialog._refresh_all(rebuild=True)
    qt_app.processEvents()
    line = dialog._fallback_line
    assert line is not None
    assert line.isEnabled()
    line.check.setChecked(not line.check.isChecked())
    assert dialog._settings.fallback == line.check.isChecked()


def test_changing_remux_container_updates_the_page_in_place(qt_app, dialog):
    dialog._on_task("remux")
    qt_app.processEvents()
    field = dialog._fields["container"]
    strip = dialog._stream_strip_widget
    hint = dialog._compat_hint
    assert strip is not None and hint is not None

    field.setCurrentIndex(field.findData("webm"))
    qt_app.processEvents()
    assert dialog._settings.container == "webm"
    # The compatibility note and stream strip repaint in place; rebuilding
    # the form made the whole fast-convert page flicker.
    assert dialog._fields["container"] is field
    assert dialog._stream_strip_widget is strip
    assert dialog._compat_hint is hint
    assert "WebM" in hint._label.text()
    assert any("WebVTT" in label.text() for _dot, label in strip._cells)


def test_changing_remux_audio_updates_the_stream_strip(qt_app, dialog):
    dialog._on_task("remux")
    dialog._settings.advanced = True
    dialog._refresh_all(rebuild=True)
    qt_app.processEvents()
    strip = dialog._stream_strip_widget
    audio = dialog._fields["audio"]
    audio.setCurrentIndex(audio.findData("remove"))
    qt_app.processEvents()
    assert dialog._settings.audio == "remove"
    assert dialog._fields["audio"] is audio
    assert dialog._stream_strip_widget is strip
    assert strip._cells[1][1].text() == "移除"


def test_save_bat_preserves_unicode_paths(qt_app, dialog, monkeypatch, tmp_path):
    target = tmp_path / "unicode.bat"
    monkeypatch.setattr(
        dialog, "_all_commands",
        lambda: ['ffmpeg -i "D:/媒体/🚀.mp4" "D:/输出/🚀.mp4"'],
    )
    monkeypatch.setattr(
        "mediafilter.ui.widgets.batch_process.QFileDialog.getSaveFileName",
        lambda *_args, **_kwargs: (str(target), "Batch (*.bat)"),
    )
    monkeypatch.setattr(
        "mediafilter.ui.widgets.batch_process.message_box",
        lambda *_args, **_kwargs: None,
    )

    dialog._save_bat()

    text = target.read_bytes().decode("utf-8")
    assert "chcp 65001 >nul\r\n" in text
    assert "D:/媒体/🚀.mp4" in text
    assert "D:/输出/🚀.mp4" in text


def test_settings_round_trip():
    original = BatchSettings(
        task="remux", container="mkv", suffix="_x", advanced=True,
        failure="stop", fallback=False,
    )
    restored = BatchSettings.from_dict(original.to_dict())
    assert restored == original
    assert BatchSettings.from_dict({"unknown": 1}).task == "compress"