"""Portable release input validation."""

import importlib.util
import json
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).parents[1] / "packaging" / "build.py"
_SPEC = importlib.util.spec_from_file_location("mediafilter_portable_build", _SCRIPT)
assert _SPEC is not None and _SPEC.loader is not None
build = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(build)


def test_formal_portable_build_requires_the_local_model(monkeypatch, tmp_path: Path):
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nversion = "0.2.3"\n', encoding="utf-8"
    )
    monkeypatch.setattr(build, "ROOT", tmp_path)
    monkeypatch.setattr(build, "DIST", tmp_path / "dist")
    monkeypatch.setattr(build, "BUILD", tmp_path / "build")
    monkeypatch.setattr(build, "RELEASE", tmp_path / "release")
    monkeypatch.setattr(
        build.sys, "argv", ["build.py", "--skip-build", "--no-zip"]
    )

    with pytest.raises(SystemExit) as caught:
        build.main()

    assert "yolov8n_fp32.onnx" in str(caught.value)


def test_scoop_manifest_matches_the_official_023_release():
    root = Path(__file__).parents[1]
    manifest = json.loads(
        (root / "packaging" / "scoop" / "media-filter.json").read_text(
            encoding="utf-8"
        )
    )

    assert manifest["version"] == "0.2.3"
    assert manifest["url"] == (
        "https://github.com/yvgui2004/media-filter/releases/download/"
        "v0.2.3/MediaFilter-0.2.3-win64.zip"
    )
    assert manifest["extract_dir"] == "MediaFilter-0.2.3-win64"
    # GitHub Release asset 807004970, returned by the official assets API.
    assert manifest["hash"] == (
        "9852aab73eb56963ea63aaa618644ee31403f1290a8b343a9e6a5797bbe8e594"
    )
