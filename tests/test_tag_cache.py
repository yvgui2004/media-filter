from pathlib import Path

import os

from mediafilter.core.tag_cache import TagCache, cache_key
from mediafilter.core.tagger import model_identity


def test_cache_key_depends_on_identity_and_model():
    a = cache_key("C:/v/a.mp4", 100.0, 10, "m.onnx:1")
    assert a == cache_key("C:/v/a.mp4", 100.0, 10, "m.onnx:1")
    assert a != cache_key("C:/v/a.mp4", 101.0, 10, "m.onnx:1")
    assert a != cache_key("C:/v/a.mp4", 100.0, 11, "m.onnx:1")
    assert a != cache_key("C:/v/a.mp4", 100.0, 10, "m.onnx:2")


def test_model_identity_covers_path_mtime_and_content(tmp_path: Path):
    first_dir = tmp_path / "one"
    second_dir = tmp_path / "two"
    first_dir.mkdir()
    second_dir.mkdir()
    first = first_dir / "model.onnx"
    second = second_dir / "model.onnx"
    first.write_bytes(b"AAAA")
    second.write_bytes(b"AAAA")

    original = model_identity(first)
    assert model_identity(first) != model_identity(second)

    first.write_bytes(b"BBBB")
    os.utime(first, ns=(1_700_000_000_000_000_000, 1_700_000_000_000_000_000))
    changed = model_identity(first)

    assert changed != original
    assert str(first.resolve()) in changed
    assert str(first.stat().st_mtime_ns) in changed


def test_cache_roundtrip(tmp_path: Path):
    path = tmp_path / "tags.json"
    cache = TagCache(path)
    cache.put("k1", ["人物", "屏幕"])
    cache.save()

    again = TagCache(path)
    assert again.get("k1") == ["人物", "屏幕"]
    assert again.get("missing") is None


def test_cache_survives_broken_file(tmp_path: Path):
    path = tmp_path / "tags.json"
    path.write_text("{not json", encoding="utf-8")
    cache = TagCache(path)
    assert cache.get("anything") is None
    cache.put("k", ["猫"])
    cache.save()