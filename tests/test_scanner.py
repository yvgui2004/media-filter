import threading
from pathlib import Path

from mediafilter.core.scanner import extension_of, scan_files


def test_scan_files_collects_only_media(tmp_path: Path):
    (tmp_path / "a.mp4").write_text("x")
    (tmp_path / "b.MKV").write_text("x")
    (tmp_path / "notes.txt").write_text("x")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "c.flac").write_text("x")
    (tmp_path / ".hidden").mkdir()
    (tmp_path / ".hidden" / "d.mp3").write_text("x")

    found = scan_files(tmp_path)
    names = {p.name for p in found}

    assert "a.mp4" in names
    assert "b.MKV" in names          # extension matching is case-insensitive
    assert "c.flac" in names
    assert "notes.txt" not in names
    assert "d.mp3" not in names      # hidden dir skipped
    assert len(found) == 3


def test_scan_files_respects_extension_override(tmp_path: Path):
    (tmp_path / "a.mp4").write_text("x")
    (tmp_path / "b.mp3").write_text("x")

    assert [p.name for p in scan_files(tmp_path, {"mp3"})] == ["b.mp3"]


def test_scan_files_missing_folder_returns_empty(tmp_path: Path):
    assert scan_files(tmp_path / "nope") == []


def test_scan_files_stops_during_traversal(tmp_path: Path, monkeypatch):
    cancel = threading.Event()
    import mediafilter.core.scanner as scanner

    def fake_walk(_root, onerror=None):
        yield (str(tmp_path), [], ["first.mp4"])
        cancel.set()
        yield (str(tmp_path), [], ["second.mp4"])

    monkeypatch.setattr(scanner.os, "walk", fake_walk)

    found = scanner.scan_files(tmp_path, cancel_event=cancel)

    assert [path.name for path in found] == ["first.mp4"]


def test_scan_files_reports_directory_errors(tmp_path: Path, monkeypatch):
    import mediafilter.core.scanner as scanner
    reported = []

    def fake_walk(_root, onerror=None):
        assert onerror is not None
        onerror(PermissionError(13, "denied", str(tmp_path / "blocked")))
        yield (str(tmp_path), [], ["kept.mp4"])

    monkeypatch.setattr(scanner.os, "walk", fake_walk)

    found = scanner.scan_files(tmp_path, on_error=reported.append)

    assert [path.name for path in found] == ["kept.mp4"]
    assert len(reported) == 1
    assert "blocked" in str(reported[0])


def test_extension_of():
    assert extension_of("C:/a/B.MKV") == "mkv"
    assert extension_of("noext") == ""