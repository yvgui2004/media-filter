"""Delegate helpers: units and the tag-chip overflow plan."""

from __future__ import annotations

from mediafilter.ui.delegates import RecordDelegate


def test_bitrate_text_always_carries_a_unit():
    assert RecordDelegate._bitrate_text(2_600_000) == "2.60 Mbps"
    assert RecordDelegate._bitrate_text(128_000) == "128 kbps"
    assert RecordDelegate._bitrate_text(900) == "900 bps"
    assert RecordDelegate._bitrate_text(0) == "—"


def test_tag_plan_keeps_all_when_they_fit():
    widths = {"a": 40, "b": 40, "c": 40}
    visible, hidden = RecordDelegate._tag_plan(
        ["a", "b", "c"], widths.__getitem__, available=140,
    )
    assert (visible, hidden) == (3, 0)


def test_tag_plan_reserves_room_for_the_counter():
    widths = {
        "a": 40, "b": 40, "c": 40, "d": 40,
        "+1": 30, "+2": 30, "+3": 30, "+4": 30,
    }
    visible, hidden = RecordDelegate._tag_plan(
        ["a", "b", "c", "d"], widths.__getitem__, available=140,
    )
    assert (visible, hidden) == (2, 2)


def test_tag_plan_falls_back_to_the_counter_alone():
    widths = {"a": 200, "b": 200, "+1": 30, "+2": 30}
    visible, hidden = RecordDelegate._tag_plan(
        ["a", "b"], widths.__getitem__, available=100,
    )
    assert (visible, hidden) == (0, 2)
