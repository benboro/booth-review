"""cfp_slots.csv loader and the open-slot rule (user 2026-12-17)."""

from __future__ import annotations

from pathlib import Path

import pytest

from booth_review.build.cfp_slots import (
    AT_BOWL_ROUNDS,
    CFP_SLOT_COLUMNS,
    SLOT_ROUNDS,
    load_cfp_slots,
    open_slots,
)
from booth_review.build.games import CFP_ROUNDS
from booth_review.errors import ReferenceTableError

_PR = "https://espnpressroom.com/press-release/synthetic/"
_SCHED = "https://example.com/schedule/"
_GOOD = {
    "season": "2026",
    "slot": "lakeside",
    "playoff_round": "quarterfinal",
    "date_et": "2026-12-30",
    "kickoff_et": "19:30",
    "network_id": "net-a",
    "outlets": "net-a|net-b",
    "cfbd_venue_id": "900",
    "official_name": "Acme Lakeside Bowl",
    "core_name": "Lakeside Bowl",
    "franchise": "lakeside-bowl",
    "home_team": "North",
    "away_team": "",
    "pbp_person_id": "pat-caller",
    "analyst_person_id": "sam-color",
    "crew_source_url": _PR,
    "crew_source_label": "ESPN Press Room",
    "source_url": _SCHED,
}


def _write(tmp_path: Path, *rows: dict[str, str]) -> Path:
    lines = [",".join(CFP_SLOT_COLUMNS)]
    lines += [",".join(row[c] for c in CFP_SLOT_COLUMNS) for row in rows]
    (tmp_path / "cfp_slots.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return tmp_path


def test_missing_file_is_no_slots(tmp_path: Path) -> None:
    assert load_cfp_slots(tmp_path) == []


def test_good_row_loads(tmp_path: Path) -> None:
    (slot,) = load_cfp_slots(_write(tmp_path, _GOOD))
    assert slot.kickoff_et == "2026-12-30T19:30:00-05:00"
    assert slot.outlets == ("net-a", "net-b")
    assert slot.bowl.at_bowl and slot.bowl.core_name == "Lakeside Bowl"
    assert slot.home_team == "North" and slot.away_team is None


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"playoff_round": "first_round"}, "playoff_round"),
        ({"network_id": "net-c"}, "network_id"),
        ({"core_name": "", "official_name": "", "franchise": ""}, "bowl names"),
        ({"playoff_round": "championship"}, "empty for the championship"),
        ({"core_name": "Gulfport Bowl"}, "core_name"),
        ({"analyst_person_id": ""}, "together"),
        ({"crew_source_url": ""}, "crew_source_url"),
        ({"crew_source_label": ""}, "crew_source_label"),
        ({"crew_source_url": "https://506sports.com/ncaaf.php"}, "506"),
        ({"source_url": "http://example.com/"}, "https"),
        ({"kickoff_et": "7:30 pm"}, "HH:MM"),
        ({"slot": "Lake Side"}, "slot"),
    ],
)
def test_bad_rows_fail_with_the_line(tmp_path: Path, change: dict[str, str], message: str) -> None:
    with pytest.raises(ReferenceTableError, match=rf"line 2: .*{message}"):
        load_cfp_slots(_write(tmp_path, {**_GOOD, **change}))


def test_duplicate_slot_fails(tmp_path: Path) -> None:
    with pytest.raises(ReferenceTableError, match="line 3: duplicate slot"):
        load_cfp_slots(_write(tmp_path, _GOOD, _GOOD))


def test_open_slots_drop_a_listed_game_and_other_seasons(tmp_path: Path) -> None:
    title = {
        **_GOOD,
        "slot": "title",
        "playoff_round": "championship",
        "cfbd_venue_id": "902",
        "official_name": "",
        "core_name": "",
        "franchise": "",
    }
    old = {**title, "season": "2025", "slot": "old"}
    slots = load_cfp_slots(_write(tmp_path, _GOOD, title, old))
    listed = [
        # Same round and venue: the quarterfinal is listed.
        {"season": 2026, "game_type": "playoff", "playoff_round": "quarterfinal", "venue_id": 900},
        # Same venue, another round (a first-round game there) leaves the title open.
        {"season": 2026, "game_type": "playoff", "playoff_round": "first_round", "venue_id": 902},
        {"season": 2026, "game_type": "bowl", "playoff_round": None, "venue_id": 902},
    ]
    assert [(gid, s.slot) for gid, s in open_slots(slots, 2026, listed)] == [(-2, "title")]
    assert [s.slot for _, s in open_slots(slots, 2026, [])] == ["lakeside", "title"]


def test_slot_rounds_use_the_games_round_names() -> None:
    # The drop rule matches games.parquet's playoff_round, so a slot round must be one of its
    # names; the at-bowl rounds match site_data's.
    assert SLOT_ROUNDS <= CFP_ROUNDS
    assert AT_BOWL_ROUNDS <= SLOT_ROUNDS
