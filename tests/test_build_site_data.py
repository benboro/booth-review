"""Tests for build/site_data.py: the D-13/D-14 site-data.json contract
built from small, controlled in-memory BuildTables/CoverageReport (Plan 08-10
schemas), exercising every documented behavior deterministically.
"""

from __future__ import annotations

import ast
import dataclasses
import json
import shutil
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, Literal
from zoneinfo import ZoneInfo

import polars as pl
import pytest
from test_site_conf_logos import FBS_CONFERENCES, _js_eras

from booth_review.build import site_data as site_data_module
from booth_review.build.booths import BOOTH_TIERS_SCHEMA
from booth_review.build.bowls import BowlEntry
from booth_review.build.coverage import build_coverage
from booth_review.build.crew_backup import ScheduledCrew
from booth_review.build.games import GAMES_SCHEMA
from booth_review.build.people_links import PEOPLE_SCHEMA, TELECAST_PEOPLE_SCHEMA
from booth_review.build.site_data import build_site_data, time_slot, write_site_data
from booth_review.build.tables import BuildDiagnostics, BuildTables
from booth_review.build.telecasts import LISTING_LINKS_SCHEMA, TELECASTS_SCHEMA
from booth_review.build.venues import VENUES_SCHEMA
from booth_review.build.viewership import TELECAST_FLAGS_SCHEMA, VIEWERSHIP_SCHEMA
from booth_review.build.weekend import ScheduleInputs, week_labels, week_refs
from booth_review.config import DataPaths
from booth_review.contract.models import SITE_DATA_FIELDS, validate_site_data
from booth_review.errors import ReferenceTableError
from booth_review.resolve.names import normalize_team
from booth_review.sources.cfbd.parser import CfbdGame

_GENERATED_AT = datetime(2026, 9, 27, 12, 0, 0, tzinfo=UTC)


# -- time_slot boundaries (docs/site-data.md) -----------------------------------------------


def test_time_slot_before_14_is_noon() -> None:
    assert time_slot("2025-01-01T13:59:00-05:00") == "noon"


def test_time_slot_at_14_is_afternoon() -> None:
    assert time_slot("2025-01-01T14:00:00-05:00") == "afternoon"


def test_time_slot_at_17_59_is_afternoon() -> None:
    assert time_slot("2025-01-01T17:59:00-05:00") == "afternoon"


def test_time_slot_at_18_is_prime() -> None:
    assert time_slot("2025-01-01T18:00:00-05:00") == "prime"


def test_time_slot_at_21_59_is_prime() -> None:
    assert time_slot("2025-01-01T21:59:00-05:00") == "prime"


def test_time_slot_at_22_is_late() -> None:
    assert time_slot("2025-01-01T22:00:00-05:00") == "late"


def test_time_slot_at_23_30_is_late() -> None:
    assert time_slot("2025-01-01T23:30:00-05:00") == "late"


def test_time_slot_after_midnight_is_late() -> None:
    assert time_slot("2025-01-01T00:30:00-05:00") == "late"


def test_time_slot_at_5_is_noon() -> None:
    assert time_slot("2025-01-01T05:00:00-05:00") == "noon"


def test_time_slot_null_kickoff_is_null() -> None:
    assert time_slot(None) is None


# -- small in-memory BuildTables ------------------------------------------------------------


def _game_row(**overrides: object) -> dict[str, object]:
    defaults: dict[str, object] = {
        "game_id": 1,
        "season": 2024,
        "week": 2,
        "season_type": "regular",
        "start_utc": datetime(2024, 9, 14, 17, 30, tzinfo=UTC),
        "date_et": date(2024, 9, 14),
        "kickoff_et": "2024-09-14T13:30:00-04:00",
        "neutral_site": False,
        "conference_game": False,
        "home_id": 100,
        "home_team": "Fixture Home",
        "home_classification": "fbs",
        "home_conference": "Fixture Conference",
        "home_points": 20,
        "away_id": 200,
        "away_team": "Fixture Away",
        "away_classification": "fbs",
        "away_conference": "Fixture Conference",
        "away_points": 10,
        "excitement": 7.2,
        "closing_spread": -3.0,
        "spread_provider": "consensus",
        "pregame_x": -3.0,
        "home_win_prob": 0.65,
        "home_rank": 5,
        "away_rank": None,
        "rank_poll": "AP Top 25",
        "game_type": "regular",
        "playoff_round": None,
    }
    defaults.update(overrides)
    return defaults


def _games_frame(rows: list[dict[str, object]]) -> pl.DataFrame:
    return pl.DataFrame(rows, schema=GAMES_SCHEMA)


def _telecast_row(**overrides: object) -> dict[str, object]:
    defaults: dict[str, object] = {
        "telecast_id": "1-net-a",
        "game_id": 1,
        "season": 2024,
        "date_et": date(2024, 9, 14),
        "network_id": "net-a",
        "feed_type": "main",
        "outlets": ["net-a"],
        "rated": True,
        "rr_telecast_ids": ["cfb-example-1"],
        "rr_record_urls": ["https://example.com/r1"],
        "duplicate_merges": 0,
        "rr_match_confidence": "exact",
        "s506_match_confidence": "exact",
        "match_confidence": "exact",
        "s506_pointer": "1:0",
        "s506_week": "1",
        "s506_url": "https://506sports.com/ncaaf.php?yr=2024&wk=1",
        "kickoff_et": "2024-09-14T13:30:00-04:00",
        "crew_matched": True,
        "crew_network_mismatch": False,
        "crew_patched": False,  # the build always writes a bool here
        "combined_feeds": None,
        "plotted": True,
        "headline_claim_id": "claim-1",
        "headline_value": 1_234_567.4,
        "headline_publisher": "Wire Service Example",
        "headline_source": "rr",
        "headline_source_url": "https://example.com/story1",
        "measurement_type": "nielsen",
        "era_id": "rr-fixture-era-2",
        "rr_current_check": "agree",
        "model_break": False,
    }
    defaults.update(overrides)
    return defaults


def _telecasts_frame(rows: list[dict[str, object]]) -> pl.DataFrame:
    return pl.DataFrame(rows, schema=TELECASTS_SCHEMA)


def _flags_frame(rows: list[dict[str, object]]) -> pl.DataFrame:
    return pl.DataFrame(rows, schema=TELECAST_FLAGS_SCHEMA)


def _people_frame(rows: list[dict[str, object]]) -> pl.DataFrame:
    return pl.DataFrame(rows, schema=PEOPLE_SCHEMA)


def _telecast_people_frame(rows: list[dict[str, object]]) -> pl.DataFrame:
    return pl.DataFrame(rows, schema=TELECAST_PEOPLE_SCHEMA)


def _empty(schema: dict[str, pl.DataType]) -> pl.DataFrame:
    return pl.DataFrame(schema=schema)


def _diagnostics(per_season: dict[int, dict[str, int]]) -> BuildDiagnostics:
    join08_by_season = {season: None for season in per_season}
    return BuildDiagnostics(
        per_season=per_season, totals={}, join08_rate=None, join08_by_season=join08_by_season
    )


def _build_tables(
    *,
    games_rows: list[dict[str, object]],
    telecast_rows: list[dict[str, object]],
    flag_rows: list[dict[str, object]],
    people_rows: list[dict[str, object]],
    telecast_people_rows: list[dict[str, object]],
) -> BuildTables:
    diagnostics = _diagnostics(
        {
            2024: {
                "rr_records": 3,
                "rr_excluded": 0,
                "rr_out_of_scope": 0,
                "rr_unmatched": 0,
                "records_with_crew": 3,
            }
        }
    )
    return BuildTables(
        games=_games_frame(games_rows),
        telecasts=_telecasts_frame(telecast_rows),
        viewership=_empty(VIEWERSHIP_SCHEMA),
        telecast_flags=_flags_frame(flag_rows),
        listing_links=_empty(LISTING_LINKS_SCHEMA),
        people=_people_frame(people_rows),
        telecast_people=_telecast_people_frame(telecast_people_rows),
        diagnostics=diagnostics,
        review_rows={"review_era_disagreements": ((), [])},
    )


def _people_rows() -> list[dict[str, object]]:
    return [
        {
            "person_id": "mike-golic-jr",
            "canonical_name": "Mike Golic Jr.",
            "variants": ["Mike Golic Jr."],
            "usual_role": "pbp",
            "registered": True,
        },
        {
            "person_id": "mike-golic",
            "canonical_name": "Mike Golic",
            "variants": ["Mike Golic"],
            "usual_role": "analyst",
            "registered": True,
        },
        {
            "person_id": "dale-harlow",
            "canonical_name": "Dale Harlow",
            "variants": ["Dale Harlow"],
            "usual_role": "unknown",
            "registered": True,
        },
        {
            "person_id": "dale-harlow-jr",
            "canonical_name": "Dale Harlow Jr.",
            "variants": ["Dale Harlow Jr."],
            "usual_role": "unknown",
            "registered": True,
        },
        {
            "person_id": "kris-venn",
            "canonical_name": "Kris Venn",
            "variants": ["Kris Venn", "Chris Venn"],
            "usual_role": "unknown",
            "registered": True,
        },
    ]


@pytest.fixture
def small_tables() -> BuildTables:
    games = [
        _game_row(game_id=1),
        _game_row(
            game_id=2,
            week=3,
            date_et=date(2024, 9, 21),
            kickoff_et=None,
            home_team="Fixture Home 2",
            away_team="Fixture Away 2",
            neutral_site=True,
            home_points=None,
            away_points=None,
            home_rank=None,
            away_rank=None,
            excitement=None,
            pregame_x=None,
            closing_spread=None,
        ),
        _game_row(
            game_id=3,
            week=1,
            season_type="postseason",
            date_et=date(2024, 12, 30),
            kickoff_et="2024-12-30T18:30:00-05:00",
            home_team="Fixture Bowl Home",
            away_team="Fixture Bowl Away",
            neutral_site=True,
            home_points=30,
            away_points=27,
            home_rank=None,
            away_rank=None,
            excitement=9.9,
            pregame_x=-1.0,
            closing_spread=-1.0,
            game_type="bowl",
        ),
        # One game per shipped telecast (04.13 WR-01): the unrated rows below
        # each sit on their own game, copies of games 1-3 with distinct teams.
        _game_row(game_id=4, home_team="Fixture Home 4", away_team="Fixture Away 4"),
        _game_row(game_id=5, home_team="Fixture Home 5", away_team="Fixture Away 5"),
        _game_row(
            game_id=6,
            week=3,
            date_et=date(2024, 9, 21),
            kickoff_et=None,
            home_team="Fixture Home 6",
            away_team="Fixture Away 6",
            neutral_site=True,
            home_points=None,
            away_points=None,
            home_rank=None,
            away_rank=None,
            excitement=None,
            pregame_x=None,
            closing_spread=None,
        ),
        _game_row(
            game_id=500007,
            week=1,
            season_type="postseason",
            date_et=date(2024, 12, 30),
            kickoff_et="2024-12-30T18:30:00-05:00",
            home_team="Fixture Bowl Home 7",
            away_team="Fixture Bowl Away 7",
            neutral_site=True,
            home_points=30,
            away_points=27,
            home_rank=None,
            away_rank=None,
            excitement=9.9,
            pregame_x=-1.0,
            closing_spread=-1.0,
            game_type="bowl",
        ),
    ]
    telecasts = [
        _telecast_row(
            telecast_id="1-net-a",
            game_id=1,
            network_id="net-a",
            outlets=["net-a", "net-b"],
        ),
        _telecast_row(
            telecast_id="2-net-b",
            game_id=2,
            network_id="net-b",
            outlets=["net-b"],
            date_et=date(2024, 9, 21),
            kickoff_et=None,
            combined_feeds=2,
            headline_claim_id="claim-2",
            headline_value=54321.0,
            headline_publisher=None,
            headline_source_url=None,
            measurement_type="nielsen_adobe",
            rr_current_check=None,
            model_break=True,
            rr_telecast_ids=["cfb-example-2"],
            rr_record_urls=["https://example.com/r2"],
        ),
        _telecast_row(
            telecast_id="3-net-c",
            game_id=3,
            network_id="net-c",
            outlets=["net-c"],
            date_et=date(2024, 12, 30),
            kickoff_et="2024-12-30T18:30:00-05:00",
            headline_claim_id="claim-3",
            headline_value=2_000_000.0,
            headline_publisher="Wire Service Example",
            headline_source_url="https://example.com/story3",
            measurement_type="unknown",
            rr_telecast_ids=["cfb-example-3"],
            rr_record_urls=["https://example.com/r3"],
        ),
        # Not plotted: never referenced anywhere in the output (network net-d
        # must never appear in lookups.networks either).
        _telecast_row(
            telecast_id="4-net-d",
            game_id=4,
            network_id="net-d",
            outlets=["net-d"],
            rated=True,
            crew_matched=False,
            plotted=False,
            headline_claim_id=None,
            headline_value=None,
            headline_publisher=None,
            headline_source_url=None,
            measurement_type="unknown",
            rr_current_check=None,
            rr_telecast_ids=[],
            rr_record_urls=[],
        ),
        # Unrated, shipped in telecasts_unrated (04.13 D-13): a crewed game on a
        # rarely-rated network, a crewless one in the Ratings Reference dip, and
        # an unrated postseason game.
        _telecast_row(
            telecast_id="5-net-c",
            game_id=5,
            network_id="net-c",
            outlets=["net-c"],
            rated=False,
            plotted=False,
            headline_claim_id=None,
            headline_value=None,
            headline_publisher=None,
            headline_source_url=None,
            measurement_type="unknown",
            rr_current_check=None,
            rr_telecast_ids=[],
            rr_record_urls=[],
        ),
        _telecast_row(
            telecast_id="6-net-b",
            game_id=6,
            network_id="net-b",
            outlets=["net-b"],
            date_et=date(2024, 9, 21),
            kickoff_et=None,
            rated=False,
            crew_matched=False,
            plotted=False,
            headline_claim_id=None,
            headline_value=None,
            headline_publisher=None,
            headline_source_url=None,
            measurement_type="unknown",
            rr_current_check=None,
            rr_telecast_ids=[],
            rr_record_urls=[],
        ),
        _telecast_row(
            telecast_id="7-net-d",
            game_id=500007,
            network_id="net-d",
            outlets=["net-d"],
            date_et=date(2024, 12, 30),
            kickoff_et="2024-12-30T18:30:00-05:00",
            rated=False,
            crew_matched=False,
            plotted=False,
            headline_claim_id=None,
            headline_value=None,
            headline_publisher=None,
            headline_source_url=None,
            measurement_type="unknown",
            rr_current_check=None,
            rr_telecast_ids=[],
            rr_record_urls=[],
        ),
        # Unrated with no resolved network: stays out, counted.
        _telecast_row(
            telecast_id="8-none",
            game_id=1,
            network_id=None,
            outlets=[],
            rated=False,
            plotted=False,
            headline_claim_id=None,
            headline_value=None,
            headline_publisher=None,
            headline_source_url=None,
            measurement_type="unknown",
            rr_current_check=None,
            rr_telecast_ids=[],
            rr_record_urls=[],
        ),
    ]
    flags = [
        {"telecast_id": "1-net-a", "flag_id": "rr-fixture-era-2", "kind": "era"},
        {"telecast_id": "2-net-b", "flag_id": "rr-fixture-era-2", "kind": "era"},
        # Deliberately out of feed/kind order to prove the module re-sorts.
        {"telecast_id": "2-net-b", "flag_id": "fixture-event-1", "kind": "event"},
        {"telecast_id": "2-net-b", "flag_id": "combined", "kind": "combined"},
        {"telecast_id": "2-net-b", "flag_id": "nielsen_adobe", "kind": "measurement"},
        {"telecast_id": "2-net-b", "flag_id": "fixture-model-break", "kind": "model_break"},
        {"telecast_id": "3-net-c", "flag_id": "rr-fixture-era-2", "kind": "era"},
        {"telecast_id": "4-net-d", "flag_id": "rr-fixture-era-2", "kind": "era"},
    ]
    telecast_people = [
        # Inserted out of feed order (spanish, alt, main) to prove the
        # module reorders to main -> alt -> spanish regardless of frame order.
        {
            "telecast_id": "2-net-b",
            "person_id": "dale-harlow-jr",
            "role": "unknown",
            "feed_type": "spanish",
            "crew_position": 0,
            "s506_pointer": "3:0",
            "source": "registered",
        },
        {
            "telecast_id": "2-net-b",
            "person_id": "dale-harlow",
            "role": "unknown",
            "feed_type": "alt",
            "crew_position": 0,
            "s506_pointer": "3:0",
            "source": "registered",
        },
        {
            "telecast_id": "2-net-b",
            "person_id": "mike-golic",
            "role": "analyst",
            "feed_type": "main",
            "crew_position": 1,
            "s506_pointer": "3:0",
            "source": "registered",
        },
        {
            "telecast_id": "2-net-b",
            "person_id": "mike-golic-jr",
            "role": "pbp",
            "feed_type": "main",
            "crew_position": 0,
            "s506_pointer": "3:0",
            "source": "registered",
        },
        {
            "telecast_id": "1-net-a",
            "person_id": "kris-venn",
            "role": "unknown",
            "feed_type": "main",
            "crew_position": 0,
            "s506_pointer": "1:0",
            "source": "registered",
        },
        {
            "telecast_id": "5-net-c",
            "person_id": "mike-golic",
            "role": "analyst",
            "feed_type": "main",
            "crew_position": 0,
            "s506_pointer": "1:0",
            "source": "registered",
        },
    ]
    return _build_tables(
        games_rows=games,
        telecast_rows=telecasts,
        flag_rows=flags,
        people_rows=_people_rows(),
        telecast_people_rows=telecast_people,
    )


def _site(tables: BuildTables, reference_directory: Path) -> dict[str, object]:
    coverage = build_coverage(tables)
    site = build_site_data(tables, coverage, reference_directory, _GENERATED_AT)
    return site.model_dump(mode="json")


# -- behavior --------------------------------------------------------------------------------


def test_only_plotted_telecasts_appear_ordered_by_date(
    small_tables: BuildTables, build_reference: Path
) -> None:
    payload = _site(small_tables, build_reference)
    assert payload["telecasts"]["season"] == [2024, 2024, 2024]
    assert payload["telecasts"]["date"] == ["2024-09-14", "2024-09-21", "2024-12-30"]


def test_null_excitement_stays_null_never_zero(
    small_tables: BuildTables, build_reference: Path
) -> None:
    payload = _site(small_tables, build_reference)
    assert payload["telecasts"]["excitement"] == [7.2, None, 9.9]


def test_time_slot_column_matches_kickoff(small_tables: BuildTables, build_reference: Path) -> None:
    payload = _site(small_tables, build_reference)
    assert payload["telecasts"]["time_slot"] == ["noon", None, "prime"]
    assert payload["telecasts"]["kickoff"][1] is None


def test_viewers_is_rounded_int(small_tables: BuildTables, build_reference: Path) -> None:
    payload = _site(small_tables, build_reference)
    assert payload["telecasts"]["viewers"][0] == 1_234_567


def test_figure_source_follows_headline_source(
    small_tables: BuildTables, build_reference: Path
) -> None:
    rr_payload = _site(small_tables, build_reference)
    assert rr_payload["telecasts"]["figure_source"] == ["rr", "rr", "rr"]

    smw_url = "https://www.sportsmediawatch.com/college-football-tv-ratings/2024-season/"
    is_target = pl.col("telecast_id") == "3-net-c"
    frame = small_tables.telecasts.with_columns(
        pl.when(is_target)
        .then(pl.lit("smw"))
        .otherwise(pl.col("headline_source"))
        .alias("headline_source"),
        pl.when(is_target)
        .then(pl.lit("Sports Media Watch"))
        .otherwise(pl.col("headline_publisher"))
        .alias("headline_publisher"),
        pl.when(is_target)
        .then(pl.lit(smw_url))
        .otherwise(pl.col("headline_source_url"))
        .alias("headline_source_url"),
        pl.when(is_target)
        .then(pl.lit([], dtype=pl.List(pl.String)))
        .otherwise(pl.col("rr_record_urls"))
        .alias("rr_record_urls"),
    )
    payload = _site(dataclasses.replace(small_tables, telecasts=frame), build_reference)
    columns = payload["telecasts"]
    assert columns["figure_source"] == ["rr", "rr", "smw"]
    assert columns["rr_urls"][2] == []
    assert columns["source_url"][2] == smw_url
    assert payload["lookups"]["publishers"][columns["publisher"][2]] == "Sports Media Watch"


def test_second_source_headline_drops_rr_record_links(
    small_tables: BuildTables, build_reference: Path
) -> None:
    # An RR record holding only a peak figure leaves the SMW average as the
    # headline; the record link must not ship next to a non-RR figure.
    smw_url = "https://www.sportsmediawatch.com/college-football-tv-ratings/2024-season/"
    is_target = pl.col("telecast_id") == "3-net-c"
    frame = small_tables.telecasts.with_columns(
        pl.when(is_target)
        .then(pl.lit("smw"))
        .otherwise(pl.col("headline_source"))
        .alias("headline_source"),
        pl.when(is_target)
        .then(pl.lit("Sports Media Watch"))
        .otherwise(pl.col("headline_publisher"))
        .alias("headline_publisher"),
        pl.when(is_target)
        .then(pl.lit(smw_url))
        .otherwise(pl.col("headline_source_url"))
        .alias("headline_source_url"),
    )
    assert frame.filter(is_target)["rr_record_urls"].list.len().item() > 0
    payload = _site(dataclasses.replace(small_tables, telecasts=frame), build_reference)
    columns = payload["telecasts"]
    assert columns["figure_source"] == ["rr", "rr", "smw"]
    assert columns["rr_urls"][2] == []
    assert all(columns["rr_urls"][i] for i in (0, 1))


def test_plotted_telecast_without_headline_source_is_a_build_error(
    small_tables: BuildTables, build_reference: Path
) -> None:
    frame = small_tables.telecasts.with_columns(
        pl.when(pl.col("telecast_id") == "1-net-a")
        .then(None)
        .otherwise(pl.col("headline_source"))
        .alias("headline_source")
    )
    with pytest.raises(ValueError, match="no headline_source"):
        _site(dataclasses.replace(small_tables, telecasts=frame), build_reference)


def test_publisher_null_when_not_known(small_tables: BuildTables, build_reference: Path) -> None:
    payload = _site(small_tables, build_reference)
    assert payload["telecasts"]["publisher"][1] is None
    assert payload["telecasts"]["publisher"][0] == payload["telecasts"]["publisher"][2]


def test_coverage_only_network_still_enters_lookups_but_not_outlets(
    small_tables: BuildTables, build_reference: Path
) -> None:
    """net-d is never plotted (telecast 4 isn't a dot; it ships in
    telecasts_unrated), but it is a rated main telecast's network, so the
    coverage table (AUDIT-01) still reports it -- it must appear in
    lookups.networks without ever appearing in any plotted telecast's own
    network/outlets columns.
    """
    payload = _site(small_tables, build_reference)
    network_ids_by_index = [n["id"] for n in payload["lookups"]["networks"]]
    assert "net-d" in network_ids_by_index
    assert {"net-a", "net-b", "net-c"} <= set(network_ids_by_index)

    referenced_by_telecasts: set[str] = set()
    for i, outlets in zip(
        payload["telecasts"]["network"], payload["telecasts"]["outlets"], strict=True
    ):
        referenced_by_telecasts.add(network_ids_by_index[i])
        referenced_by_telecasts.update(network_ids_by_index[j] for j in outlets)
    assert "net-d" not in referenced_by_telecasts


def test_crew_ordered_main_then_alt_then_spanish_by_position(
    small_tables: BuildTables, build_reference: Path
) -> None:
    payload = _site(small_tables, build_reference)
    people = payload["lookups"]["people"]
    crew = payload["telecasts"]["crew"][1]
    names = [people[entry["person"]]["name"] for entry in crew]
    feeds = [entry["feed"] for entry in crew]
    assert names == ["Mike Golic Jr.", "Mike Golic", "Dale Harlow", "Dale Harlow Jr."]
    assert feeds == ["main", "main", "alt", "spanish"]


def test_flags_include_era_measurement_combined_event_model_break_labels(
    small_tables: BuildTables, build_reference: Path
) -> None:
    payload = _site(small_tables, build_reference)
    flags_lookup = {f["id"]: f for f in payload["lookups"]["flags"]}
    assert flags_lookup["nielsen_adobe"]["label"] == "Nielsen+Adobe"
    assert flags_lookup["nielsen_adobe"]["kind"] == "measurement"
    assert flags_lookup["nielsen_adobe"]["source_url"] is None
    assert flags_lookup["combined"]["label"] == "Combined across feeds"
    assert flags_lookup["combined"]["source_url"] is None
    assert flags_lookup["rr-fixture-era-2"]["label"] == "Fixture Out-of-Home Era"
    assert flags_lookup["rr-fixture-era-2"]["source_url"] == "https://example.com/era2"
    assert flags_lookup["fixture-event-1"]["kind"] == "event"
    assert flags_lookup["fixture-model-break"]["kind"] == "model_break"

    flag_ids_by_index = [f["id"] for f in payload["lookups"]["flags"]]
    telecast_2_flags = {flag_ids_by_index[i] for i in payload["telecasts"]["flags"][1]}
    assert telecast_2_flags == {
        "rr-fixture-era-2",
        "fixture-event-1",
        "combined",
        "nielsen_adobe",
        "fixture-model-break",
    }


def test_combined_feeds_passthrough(small_tables: BuildTables, build_reference: Path) -> None:
    payload = _site(small_tables, build_reference)
    assert payload["telecasts"]["combined_feeds"] == [None, 2, None]


def test_coverage_all_row_aggregates_publisher_counts_across_networks(
    small_tables: BuildTables, build_reference: Path
) -> None:
    payload = _site(small_tables, build_reference)
    all_row = next(
        row for row in payload["coverage"] if row["season"] == 2024 and row["network"] is None
    )
    # telecast 2's headline has no known publisher: coverage.py's own
    # "(none)" marker (build.coverage._NO_PUBLISHER) still counts it.
    assert all_row["publisher_counts"] == {"Wire Service Example": 2, "(none)": 1}
    assert all_row["rated_telecasts"] == all_row["matched_game"]


def test_freshness_reports_postseason_when_present(
    small_tables: BuildTables, build_reference: Path
) -> None:
    payload = _site(small_tables, build_reference)
    assert payload["freshness"]["season"] == 2024
    assert payload["freshness"]["crews_through_week"] == "postseason"
    assert payload["freshness"]["viewership_through_week"] == "postseason"


def test_freshness_reports_max_regular_week_without_postseason(build_reference: Path) -> None:
    games = [_game_row(game_id=1, week=2), _game_row(game_id=2, week=3, date_et=date(2024, 9, 21))]
    telecasts = [
        _telecast_row(telecast_id="1-net-a", game_id=1),
        _telecast_row(
            telecast_id="2-net-a",
            game_id=2,
            date_et=date(2024, 9, 21),
            headline_claim_id="claim-2",
            headline_value=100.0,
            rr_telecast_ids=["cfb-example-2"],
            rr_record_urls=["https://example.com/r2"],
        ),
    ]
    tables = _build_tables(
        games_rows=games,
        telecast_rows=telecasts,
        flag_rows=[
            {"telecast_id": "1-net-a", "flag_id": "rr-fixture-era-2", "kind": "era"},
            {"telecast_id": "2-net-a", "flag_id": "rr-fixture-era-2", "kind": "era"},
        ],
        people_rows=_people_rows(),
        telecast_people_rows=[],
    )
    payload = _site(tables, build_reference)
    assert payload["freshness"]["crews_through_week"] == "3"
    assert payload["freshness"]["viewership_through_week"] == "3"


def test_site_data_column_keys_equal_site_data_fields(
    small_tables: BuildTables, build_reference: Path
) -> None:
    payload = _site(small_tables, build_reference)
    assert set(payload["telecasts"].keys()) == set(SITE_DATA_FIELDS)


def test_written_file_validates_against_the_contract(
    small_tables: BuildTables, build_reference: Path, tmp_path: Path
) -> None:
    coverage = build_coverage(small_tables)
    site = build_site_data(small_tables, coverage, build_reference, _GENERATED_AT)

    paths = DataPaths(vault=tmp_path / "vault")
    written = write_site_data(paths, site)

    assert written == ["processed/site-data.json"]
    written_path = paths.vault / "processed/site-data.json"
    assert written_path.is_file()
    body = json.loads(written_path.read_text(encoding="utf-8"))
    validate_site_data(body)


def test_written_file_is_compact_and_sorted(
    small_tables: BuildTables, build_reference: Path, tmp_path: Path
) -> None:
    coverage = build_coverage(small_tables)
    site = build_site_data(small_tables, coverage, build_reference, _GENERATED_AT)
    paths = DataPaths(vault=tmp_path / "vault")
    write_site_data(paths, site)

    text = (paths.vault / "processed/site-data.json").read_text(encoding="utf-8")
    assert "\n" not in text
    assert ", " not in text
    assert ": " not in text


def test_two_builds_with_same_generated_at_are_byte_identical(
    small_tables: BuildTables, build_reference: Path, tmp_path: Path
) -> None:
    coverage = build_coverage(small_tables)
    site_a = build_site_data(small_tables, coverage, build_reference, _GENERATED_AT)
    site_b = build_site_data(small_tables, coverage, build_reference, _GENERATED_AT)

    paths_a = DataPaths(vault=tmp_path / "vault_a")
    paths_b = DataPaths(vault=tmp_path / "vault_b")
    write_site_data(paths_a, site_a)
    write_site_data(paths_b, site_b)

    bytes_a = (paths_a.vault / "processed/site-data.json").read_bytes()
    bytes_b = (paths_b.vault / "processed/site-data.json").read_bytes()
    assert bytes_a == bytes_b


def test_written_file_never_contains_the_cfbd_key(
    small_tables: BuildTables,
    build_reference: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CFBD_API_KEY", "fake-test-key-should-never-appear")
    coverage = build_coverage(small_tables)
    site = build_site_data(small_tables, coverage, build_reference, _GENERATED_AT)
    paths = DataPaths(vault=tmp_path / "vault")
    write_site_data(paths, site)

    text = (paths.vault / "processed/site-data.json").read_text(encoding="utf-8")
    assert "fake-test-key-should-never-appear" not in text


# build/site_assembly.py is the one deliberate exception (T-04-13/SITE-19):
# its key-leak guard needs the key to grep the assembled dist/site output,
# covered by tests/test_cli_site.py's key-leak tests.
_KEY_READER_ALLOWLIST = {"site_assembly.py": "check_no_key_leak"}


def test_no_build_module_reads_the_cfbd_key() -> None:
    """WR-10: no module anywhere under build/ (current or future) may read
    the CFBD key, except the allowlisted key-leak guard."""
    offenders = [
        path.relative_to("src/booth_review/build").as_posix()
        for path in sorted(Path("src/booth_review/build").rglob("*.py"))
        if path.name not in _KEY_READER_ALLOWLIST
        and "load_cfbd_key" in path.read_text(encoding="utf-8")
    ]
    assert offenders == []


def test_site_assembly_reads_the_key_only_inside_its_leak_guard() -> None:
    """WR-10: the allowlisted module calls `load_cfbd_key` only from its
    guard function, never anywhere else in the module."""
    tree = ast.parse(Path("src/booth_review/build/site_assembly.py").read_text(encoding="utf-8"))
    callers: set[str] = set()
    for func in ast.walk(tree):
        if not isinstance(func, ast.FunctionDef):
            continue
        for node in ast.walk(func):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "load_cfbd_key"
            ):
                callers.add(func.name)
    all_calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "load_cfbd_key"
    ]
    assert callers == {_KEY_READER_ALLOWLIST["site_assembly.py"]}
    assert len(all_calls) == 1


# -- conferences / game_type / playoff_round (D-09/D-17) -------------------------------------


def test_conferences_lookup_sorted_and_is_fbs_from_classification(build_reference: Path) -> None:
    games = [
        _game_row(
            game_id=10,
            home_team="Team A",
            home_classification="fbs",
            home_conference="Zulu Conference",
            away_team="Team B",
            away_classification="fbs",
            away_conference="Alpha Conference",
        ),
        _game_row(
            game_id=11,
            date_et=date(2024, 9, 21),
            home_team="Team C",
            home_classification="fcs",
            home_conference="Echo Conference",
            away_team="Team D",
            away_classification="fbs",
            away_conference="Alpha Conference",
        ),
    ]
    telecasts = [
        _telecast_row(telecast_id="10-net-a", game_id=10),
        _telecast_row(
            telecast_id="11-net-a",
            game_id=11,
            date_et=date(2024, 9, 21),
            headline_claim_id="claim-11",
            headline_value=100.0,
            rr_telecast_ids=["cfb-example-11"],
            rr_record_urls=["https://example.com/r11"],
        ),
    ]
    tables = _build_tables(
        games_rows=games,
        telecast_rows=telecasts,
        flag_rows=[],
        people_rows=_people_rows(),
        telecast_people_rows=[],
    )
    payload = _site(tables, build_reference)
    conferences = payload["lookups"]["conferences"]
    assert [c["name"] for c in conferences] == [
        "Alpha Conference",
        "Echo Conference",
        "Zulu Conference",
    ]
    by_name = {c["name"]: c["is_fbs"] for c in conferences}
    assert by_name["Alpha Conference"] is True
    assert by_name["Zulu Conference"] is True
    assert by_name["Echo Conference"] is False


def test_every_fbs_conference_the_build_emits_has_a_logo_era(build_reference: Path) -> None:
    """Phase 28 review LOW: the build passes CFBD's conference names through unchanged and has
    no list of its own, so this feeds it every FBS name CFBD uses for 2014-2026
    (`FBS_CONFERENCES` in test_site_conf_logos.py, checked against a real build on
    2026-11-03) on synthetic games, and checks that every conference the build then flags
    FBS, other than FBS Independents (no logo, D-11), is a key of `ERAS` in conf-logos.js. A
    name the build rewrote, or a conference missing from ERAS, would show as text only."""
    names = [*sorted(FBS_CONFERENCES), "FBS Independents"]
    games = []
    telecasts = []
    for k, name in enumerate(names):
        game_id = 100 + k
        day = date(2024, 9, 14 + k)
        games.append(
            _game_row(
                game_id=game_id,
                date_et=day,
                home_id=1000 + k,
                home_team=f"Home {k}",
                home_conference=name,
                away_id=2000 + k,
                away_team=f"Away {k}",
                away_classification="fcs",
                away_conference="Fixture FCS Conference",
            )
        )
        telecasts.append(
            _telecast_row(
                telecast_id=f"{game_id}-net-a",
                game_id=game_id,
                date_et=day,
                headline_claim_id=f"claim-{game_id}",
                rr_telecast_ids=[f"cfb-example-{game_id}"],
                rr_record_urls=[f"https://example.com/r{game_id}"],
            )
        )
    tables = _build_tables(
        games_rows=games,
        telecast_rows=telecasts,
        flag_rows=[],
        people_rows=_people_rows(),
        telecast_people_rows=[],
    )
    conferences = _site(tables, build_reference)["lookups"]["conferences"]
    fbs = {c["name"] for c in conferences if c["is_fbs"]}
    assert fbs == set(names)
    missing = sorted(fbs - {"FBS Independents"} - set(_js_eras()))
    assert missing == []


def test_fbs_conference_without_a_logo_is_reported_and_the_build_still_succeeds(
    build_reference: Path,
) -> None:
    """Phase 28 (user decision 2026-11-03): an FBS conference with no logo entry is handed back
    with its seasons for a build warning; known names, FBS Independents and conferences only
    FCS teams play in are not, and the build still returns valid site data."""
    sides = [
        ("New League", "fbs", "SEC", "fbs", 2024),
        ("New League", "fbs", "Big Sky", "fcs", 2025),
        ("FBS Independents", "fbs", "Unlisted FCS League", "fcs", 2024),
        ("Sun Belt", "fbs", "Second League", "fbs", 2023),
    ]
    games = []
    telecasts = []
    for k, (home_conf, home_class, away_conf, away_class, season) in enumerate(sides):
        game_id = 300 + k
        day = date(season, 9, 14 + k)
        games.append(
            _game_row(
                game_id=game_id,
                season=season,
                date_et=day,
                home_id=3000 + k,
                home_team=f"Home {k}",
                home_classification=home_class,
                home_conference=home_conf,
                away_id=4000 + k,
                away_team=f"Away {k}",
                away_classification=away_class,
                away_conference=away_conf,
            )
        )
        telecasts.append(
            _telecast_row(
                telecast_id=f"{game_id}-net-a",
                game_id=game_id,
                season=season,
                date_et=day,
                headline_claim_id=f"claim-{game_id}",
                rr_telecast_ids=[f"cfb-example-{game_id}"],
                rr_record_urls=[f"https://example.com/r{game_id}"],
            )
        )
    tables = _build_tables(
        games_rows=games,
        telecast_rows=telecasts,
        flag_rows=[],
        people_rows=_people_rows(),
        telecast_people_rows=[],
    )
    gaps: list[tuple[str, tuple[int, ...]]] = []
    site = build_site_data(
        tables, build_coverage(tables), build_reference, _GENERATED_AT, logo_gaps=gaps
    )
    assert gaps == [("New League", (2024, 2025)), ("Second League", (2023,))]
    names = {c.name for c in site.lookups.conferences}
    assert {"New League", "Second League", "Big Sky", "Unlisted FCS League"} <= names


def test_same_team_different_conference_across_seasons_gets_different_index(
    build_reference: Path,
) -> None:
    games = [
        _game_row(
            game_id=20,
            home_team="Wandering State",
            home_conference="Old Conference",
        ),
        _game_row(
            game_id=21,
            date_et=date(2024, 9, 21),
            home_team="Wandering State",
            home_conference="New Conference",
        ),
    ]
    telecasts = [
        _telecast_row(telecast_id="20-net-a", game_id=20),
        _telecast_row(
            telecast_id="21-net-a",
            game_id=21,
            date_et=date(2024, 9, 21),
            headline_claim_id="claim-21",
            headline_value=100.0,
            rr_telecast_ids=["cfb-example-21"],
            rr_record_urls=["https://example.com/r21"],
        ),
    ]
    tables = _build_tables(
        games_rows=games,
        telecast_rows=telecasts,
        flag_rows=[],
        people_rows=_people_rows(),
        telecast_people_rows=[],
    )
    payload = _site(tables, build_reference)
    conference_index = {c["name"]: i for i, c in enumerate(payload["lookups"]["conferences"])}
    home_conference = payload["telecasts"]["home_conference"]
    assert home_conference[0] == conference_index["Old Conference"]
    assert home_conference[1] == conference_index["New Conference"]
    assert home_conference[0] != home_conference[1]


def test_alphabetically_first_conference_emits_index_zero_not_none(
    small_tables: BuildTables, build_reference: Path
) -> None:
    payload = _site(small_tables, build_reference)
    assert payload["lookups"]["conferences"][0]["name"] == "Fixture Conference"
    assert payload["telecasts"]["home_conference"][0] == 0
    assert payload["telecasts"]["away_conference"][0] == 0


def test_null_conference_on_fcs_side_yields_none_and_does_not_raise(build_reference: Path) -> None:
    games = [_game_row(game_id=30, away_classification="fcs", away_conference=None)]
    telecasts = [_telecast_row(telecast_id="30-net-a", game_id=30)]
    tables = _build_tables(
        games_rows=games,
        telecast_rows=telecasts,
        flag_rows=[],
        people_rows=_people_rows(),
        telecast_people_rows=[],
    )
    payload = _site(tables, build_reference)
    assert payload["telecasts"]["away_conference"][0] is None


def test_game_type_and_playoff_round_passthrough_for_a_bowl(
    small_tables: BuildTables, build_reference: Path
) -> None:
    payload = _site(small_tables, build_reference)
    assert payload["telecasts"]["game_type"][2] == "bowl"
    assert payload["telecasts"]["playoff_round"][2] is None


def test_game_type_and_playoff_round_passthrough_for_a_cfp_quarterfinal(
    build_reference: Path,
) -> None:
    games = [
        _game_row(
            game_id=40,
            season_type="postseason",
            game_type="playoff",
            playoff_round="quarterfinal",
        )
    ]
    telecasts = [_telecast_row(telecast_id="40-net-a", game_id=40)]
    tables = _build_tables(
        games_rows=games,
        telecast_rows=telecasts,
        flag_rows=[],
        people_rows=_people_rows(),
        telecast_people_rows=[],
    )
    payload = _site(tables, build_reference)
    assert payload["telecasts"]["game_type"][0] == "playoff"
    assert payload["telecasts"]["playoff_round"][0] == "quarterfinal"


def test_plotted_row_without_game_type_raises_vault_state_error(build_reference: Path) -> None:
    from booth_review.errors import VaultStateError

    games = [_game_row(game_id=50, game_type=None)]
    telecasts = [_telecast_row(telecast_id="50-net-a", game_id=50)]
    tables = _build_tables(
        games_rows=games,
        telecast_rows=telecasts,
        flag_rows=[],
        people_rows=_people_rows(),
        telecast_people_rows=[],
    )

    with pytest.raises(VaultStateError, match="without a game_type"):
        _site(tables, build_reference)


def test_fbs_home_side_with_no_conference_raises_vault_state_error(build_reference: Path) -> None:
    from booth_review.errors import VaultStateError

    games = [_game_row(game_id=60, home_conference=None)]
    telecasts = [_telecast_row(telecast_id="60-net-a", game_id=60)]
    tables = _build_tables(
        games_rows=games,
        telecast_rows=telecasts,
        flag_rows=[],
        people_rows=_people_rows(),
        telecast_people_rows=[],
    )

    with pytest.raises(VaultStateError) as excinfo:
        _site(tables, build_reference)

    message = str(excinfo.value)
    assert "with an FBS side but no conference" in message
    assert "Fixture Home" not in message


def test_fbs_away_side_with_no_conference_raises_vault_state_error(build_reference: Path) -> None:
    from booth_review.errors import VaultStateError

    games = [_game_row(game_id=61, away_conference=None)]
    telecasts = [_telecast_row(telecast_id="61-net-a", game_id=61)]
    tables = _build_tables(
        games_rows=games,
        telecast_rows=telecasts,
        flag_rows=[],
        people_rows=_people_rows(),
        telecast_people_rows=[],
    )

    with pytest.raises(VaultStateError) as excinfo:
        _site(tables, build_reference)

    message = str(excinfo.value)
    assert "with an FBS side but no conference" in message
    assert "Fixture Away" not in message


# -- CR-02: a plotted row with no usable headline value fails cleanly --------------------------


@pytest.mark.parametrize("bad_value", [None, 0.0, 0.4, -3.0])
def test_plotted_row_without_usable_headline_value_raises_vault_state_error(
    small_tables: BuildTables, build_reference: Path, bad_value: float | None
) -> None:
    from dataclasses import replace

    from booth_review.errors import VaultStateError

    first_id = small_tables.telecasts.sort("date_et")["telecast_id"][0]
    telecasts = small_tables.telecasts.with_columns(
        pl.when(pl.col("telecast_id") == first_id)
        .then(pl.lit(bad_value, dtype=pl.Float64()))
        .otherwise(pl.col("headline_value"))
        .alias("headline_value")
    )
    tables = replace(small_tables, telecasts=telecasts)

    with pytest.raises(VaultStateError, match="headline_value"):
        _site(tables, build_reference)


# -- CR-04: a crew person_id missing from the people table fails cleanly -----------------------


def test_crew_person_missing_from_people_table_raises_vault_state_error(
    small_tables: BuildTables, build_reference: Path
) -> None:
    from dataclasses import replace

    from booth_review.errors import VaultStateError

    assert small_tables.telecast_people.height > 0
    tables = replace(small_tables, people=small_tables.people.head(0))

    with pytest.raises(VaultStateError, match="person_id"):
        _site(tables, build_reference)


# -- WR-03: a contract failure never echoes a cell value -------------------------------------


def test_contract_failure_reports_location_and_type_but_never_the_cell_value(
    small_tables: BuildTables, build_reference: Path
) -> None:
    from dataclasses import replace

    from booth_review.errors import VaultStateError

    people = small_tables.people.with_columns(pl.lit("zz-sentinel-role").alias("usual_role"))
    tables = replace(small_tables, people=people)

    with pytest.raises(VaultStateError) as excinfo:
        _site(tables, build_reference)

    message = str(excinfo.value)
    assert "usual_role" in message
    assert "zz-sentinel-role" not in message
    assert excinfo.value.__cause__ is None
    assert excinfo.value.__suppress_context__ is True


# -- WR-07: the unmapped-network coverage row is not a second "ALL" row -----------------------


def test_unmapped_network_coverage_row_points_at_the_unmapped_lookup(
    small_tables: BuildTables, build_reference: Path
) -> None:
    from dataclasses import replace

    first = small_tables.telecasts.sort("date_et").row(0, named=True)
    unmapped_row = {
        **first,
        "telecast_id": f"{first['game_id']}-unmapped",
        "game_id": 8,
        "network_id": None,
        "outlets": [],
        "headline_publisher": "Unmapped Publisher Example",
    }
    telecasts = pl.concat(
        [small_tables.telecasts, pl.DataFrame([unmapped_row], schema=small_tables.telecasts.schema)]
    )
    # Its own game, so no game ships twice (04.13 WR-01).
    extra_game = _games_frame(
        [_game_row(game_id=8, home_team="Fixture Home 8", away_team="Fixture Away 8")]
    )
    games = pl.concat([small_tables.games, extra_game], how="diagonal_relaxed")
    tables = replace(small_tables, telecasts=telecasts, games=games)

    payload = _site(tables, build_reference)

    network_ids = [n["id"] for n in payload["lookups"]["networks"]]
    unmapped_index = network_ids.index("unmapped")
    season = first["season"]
    season_rows = [r for r in payload["coverage"] if r["season"] == season]
    all_rows = [r for r in season_rows if r["network"] is None]
    unmapped_rows = [r for r in season_rows if r["network"] == unmapped_index]
    assert len(all_rows) == 1
    assert len(unmapped_rows) == 1
    assert unmapped_rows[0]["publisher_counts"] == {"Unmapped Publisher Example": 1}


# -- bowl-name crosswalk (04.2-04) -----------------------------------------------------------

_BOWL_HEADER = "cfbd_game_id,official_name,core_name,at_bowl,franchise\n"


def _bowl_reference(tmp_path: Path, build_reference: Path, rows: str) -> Path:
    import shutil

    reference = tmp_path / "reference"
    shutil.copytree(build_reference, reference)
    (reference / "bowls.csv").write_text(_BOWL_HEADER + rows, encoding="utf-8")
    return reference


def _postseason_tables(specs: list[tuple[int, str, str | None]], **extra: object) -> BuildTables:
    """One plotted telecast per (game_id, game_type, playoff_round) spec."""
    games = [
        _game_row(
            game_id=gid,
            season_type="postseason" if gtype != "regular" else "regular",
            game_type=gtype,
            playoff_round=rnd,
            # Distinct teams: a game is one (date, away, home) in the contract.
            **{
                "home_team": f"Fixture Home {gid}",
                "away_team": f"Fixture Away {gid}",
                **extra,
            },
        )
        for gid, gtype, rnd in specs
    ]
    telecasts = [_telecast_row(telecast_id=f"{gid}-net-a", game_id=gid) for gid, _, _ in specs]
    return _build_tables(
        games_rows=games,
        telecast_rows=telecasts,
        flag_rows=[],
        people_rows=_people_rows(),
        telecast_people_rows=[],
    )


def test_named_bowl_resolves_into_lookup(tmp_path: Path, build_reference: Path) -> None:
    ref = _bowl_reference(
        tmp_path, build_reference, "70,Zebra Harbor Bowl,Harbor Bowl,true,harbor-bowl\n"
    )
    payload = _site(_postseason_tables([(70, "bowl", None)]), ref)
    assert payload["lookups"]["bowls"] == [
        {"name": "Zebra Harbor Bowl", "core": "Harbor Bowl", "franchise": 0}
    ]
    assert payload["lookups"]["bowl_franchises"] == [
        {"slug": "harbor-bowl", "name": "Harbor Bowl", "former": []}
    ]
    assert payload["telecasts"]["bowl"] == [0]


def test_bowl_lookup_is_deduplicated_and_sorted(tmp_path: Path, build_reference: Path) -> None:
    ref = _bowl_reference(
        tmp_path,
        build_reference,
        "70,Zeta Bowl,Zeta Bowl,true,zeta-bowl\n"
        "71,Alpha Bowl,Alpha Bowl,true,alpha-bowl\n"
        "72,Zeta Bowl,Zeta Bowl,true,zeta-bowl\n",
    )
    payload = _site(
        _two_game_tables([_bowl_game(70, 2022), _bowl_game(71, 2022), _bowl_game(72, 2023)]), ref
    )
    assert [b["name"] for b in payload["lookups"]["bowls"]] == ["Alpha Bowl", "Zeta Bowl"]
    assert payload["telecasts"]["bowl"] == [1, 0, 1]


def test_cfp_quarterfinal_at_bowl_and_first_round_not(
    tmp_path: Path, build_reference: Path
) -> None:
    ref = _bowl_reference(
        tmp_path,
        build_reference,
        "80,Fixture Quarter Bowl,Quarter Bowl,true,quarter-bowl\n81,,,false,\n",
    )
    payload = _site(
        _postseason_tables([(80, "playoff", "quarterfinal"), (81, "playoff", "first_round")]),
        ref,
    )
    assert payload["telecasts"]["bowl"] == [0, None]


def test_unknown_name_row_is_null(tmp_path: Path, build_reference: Path) -> None:
    ref = _bowl_reference(tmp_path, build_reference, "70,,,true,\n")
    payload = _site(_postseason_tables([(70, "bowl", None)]), ref)
    assert payload["lookups"]["bowls"] == []
    assert payload["telecasts"]["bowl"] == [None]


def test_regular_game_ignores_a_crosswalk_row(tmp_path: Path, build_reference: Path) -> None:
    ref = _bowl_reference(
        tmp_path, build_reference, "70,Zebra Harbor Bowl,Harbor Bowl,true,harbor-bowl\n"
    )
    payload = _site(_postseason_tables([(70, "regular", None)]), ref)
    assert payload["telecasts"]["bowl"] == [None]
    assert payload["lookups"]["bowls"] == []


def test_missing_crosswalk_row_raises_count_only(tmp_path: Path, build_reference: Path) -> None:
    from booth_review.errors import BowlCrosswalkError

    ref = _bowl_reference(tmp_path, build_reference, "")
    tables = _postseason_tables([(70, "bowl", None)], home_team="SENTINEL ZEBRA HARBOR BOWL NOTE")
    with pytest.raises(BowlCrosswalkError, match="1 shipped postseason row") as info:
        _site(tables, ref)
    assert "SENTINEL" not in str(info.value)
    assert "see interim/review_bowls.csv" in str(info.value)


@pytest.mark.parametrize(
    ("spec", "row"),
    [
        ((70, "bowl", None), "70,,,false,\n"),
        ((70, "playoff", "quarterfinal"), "70,,,false,\n"),
        ((70, "playoff", "semifinal"), "70,,,false,\n"),
        ((70, "playoff", "first_round"), "70,Zebra Bowl,Zebra Bowl,true,zebra-bowl\n"),
        ((70, "playoff", "championship"), "70,,,true,\n"),
    ],
)
def test_at_bowl_disagreement_raises(
    tmp_path: Path, build_reference: Path, spec: tuple[int, str, str | None], row: str
) -> None:
    from booth_review.errors import VaultStateError

    ref = _bowl_reference(tmp_path, build_reference, row)
    with pytest.raises(VaultStateError, match=r"1 row\(s\) disagree with the game's type"):
        _site(_postseason_tables([spec]), ref)


def _lenient_site(tables: BuildTables, reference: Path) -> tuple[dict[str, object], dict[str, int]]:
    counts: dict[str, int] = {}
    site = build_site_data(
        tables, build_coverage(tables), reference, _GENERATED_AT,
        counts=counts, bowl_crosswalk="lenient",
    )  # fmt: skip
    return site.model_dump(mode="json"), counts


def test_lenient_missing_crosswalk_row_builds_with_null_bowl(
    tmp_path: Path, build_reference: Path
) -> None:
    ref = _bowl_reference(tmp_path, build_reference, "")
    payload, counts = _lenient_site(_postseason_tables([(70, "bowl", None)]), ref)
    assert payload["telecasts"]["bowl"] == [None]
    assert payload["lookups"]["bowls"] == []
    assert payload["lookups"]["bowl_franchises"] == []
    assert counts["bowls_no_franchise"] == 0


def _franchiseless_bowls(game_id: int) -> dict[int, BowlEntry]:
    # bowls.csv's loader rejects a core name without a franchise, so this state
    # only arises from a caller handing build_site_data an entry directly.
    return {game_id: BowlEntry("Zebra Bowl", "Zebra Bowl", True, None)}


def test_lenient_at_bowl_row_without_franchise_builds_with_null_bowl(
    tmp_path: Path, build_reference: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ref = _bowl_reference(tmp_path, build_reference, "")
    monkeypatch.setattr(site_data_module, "load_bowls", lambda _ref: _franchiseless_bowls(70))
    payload, counts = _lenient_site(_postseason_tables([(70, "bowl", None)]), ref)
    assert payload["telecasts"]["bowl"] == [None]
    assert payload["lookups"]["bowl_franchises"] == []
    assert counts["bowls_no_franchise"] == 1


def test_strict_at_bowl_row_without_franchise_still_raises(
    tmp_path: Path, build_reference: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from booth_review.errors import BowlCrosswalkError

    ref = _bowl_reference(tmp_path, build_reference, "")
    monkeypatch.setattr(site_data_module, "load_bowls", lambda _ref: _franchiseless_bowls(70))
    with pytest.raises(BowlCrosswalkError, match="without a franchise"):
        _site(_postseason_tables([(70, "bowl", None)]), ref)


def test_lenient_at_bowl_disagreement_still_raises(tmp_path: Path, build_reference: Path) -> None:
    from booth_review.errors import VaultStateError

    ref = _bowl_reference(tmp_path, build_reference, "70,,,false,\n")
    with pytest.raises(VaultStateError, match="disagree with the game's type"):
        _lenient_site(_postseason_tables([(70, "bowl", None)]), ref)


def test_notes_sentinel_never_ships(tmp_path: Path, build_reference: Path) -> None:
    ref = _bowl_reference(
        tmp_path, build_reference, "70,Zebra Harbor Bowl,Harbor Bowl,true,harbor-bowl\n"
    )
    tables = _postseason_tables([(70, "bowl", None)], notes="SENTINEL ZEBRA HARBOR BOWL NOTE")
    site = build_site_data(tables, build_coverage(tables), ref, _GENERATED_AT)
    paths = DataPaths(vault=tmp_path / "vault")
    write_site_data(paths, site)
    text = (paths.vault / "processed/site-data.json").read_text(encoding="utf-8")
    assert "Zebra Harbor Bowl" in text
    assert "SENTINEL" not in text


def _patched_freshness_tables(
    *,
    second_season_type: str,
    second_week: int,
    second_patched: bool,
    second_backup: bool = False,
    second_aa: bool = False,
) -> BuildTables:
    games = [
        _game_row(game_id=1, week=2),
        _game_row(
            game_id=2,
            week=second_week,
            season_type=second_season_type,
            date_et=date(2024, 9, 21),
        ),
    ]
    telecasts = [
        _telecast_row(telecast_id="1-net-a", game_id=1),
        _telecast_row(
            telecast_id="2-net-a",
            game_id=2,
            date_et=date(2024, 9, 21),
            headline_claim_id="claim-2",
            headline_value=100.0,
            rr_telecast_ids=["cfb-example-2"],
            rr_record_urls=["https://example.com/r2"],
            crew_patched=second_patched,
            crew_backup=second_backup,
            crew_aa=second_aa,
        ),
    ]
    return _build_tables(
        games_rows=games,
        telecast_rows=telecasts,
        flag_rows=[
            {"telecast_id": "1-net-a", "flag_id": "rr-fixture-era-2", "kind": "era"},
            {"telecast_id": "2-net-a", "flag_id": "rr-fixture-era-2", "kind": "era"},
        ],
        people_rows=_people_rows(),
        telecast_people_rows=[],
    )


def test_freshness_crews_stamp_ignores_patched_crews(build_reference: Path) -> None:
    tables = _patched_freshness_tables(
        second_season_type="regular", second_week=3, second_patched=True
    )
    payload = _site(tables, build_reference)
    assert payload["freshness"]["crews_through_week"] == "2"
    assert payload["freshness"]["viewership_through_week"] == "3"


def test_freshness_patched_postseason_crew_is_not_postseason(build_reference: Path) -> None:
    tables = _patched_freshness_tables(
        second_season_type="postseason", second_week=1, second_patched=True
    )
    payload = _site(tables, build_reference)
    assert payload["freshness"]["crews_through_week"] == "2"


def test_freshness_crews_stamp_ignores_backup_crews(build_reference: Path) -> None:
    # D-14: an ESPN Press Room backup crew (crew_matched, not patched) never
    # moves the 506 stamp, though its week is plotted.
    tables = _patched_freshness_tables(
        second_season_type="regular", second_week=3, second_patched=False, second_backup=True
    )
    payload = _site(tables, build_reference)
    assert payload["freshness"]["crews_through_week"] == "2"
    assert payload["freshness"]["viewership_through_week"] == "3"


def test_freshness_crews_stamp_ignores_aa_crews(build_reference: Path) -> None:
    # Phase 27: an AA fill (506 listed no crew) never moves the 506 stamp, though its
    # week is plotted.
    from dataclasses import replace

    tables = _patched_freshness_tables(
        second_season_type="regular", second_week=3, second_patched=False, second_aa=True
    )
    tables = replace(tables, aa_filled_ids=frozenset({"2-net-a"}))
    payload = _site(tables, build_reference)
    assert payload["freshness"]["crews_through_week"] == "2"
    assert payload["freshness"]["viewership_through_week"] == "3"
    plain = _patched_freshness_tables(
        second_season_type="regular", second_week=3, second_patched=False
    )
    assert _site(plain, build_reference)["freshness"]["crews_through_week"] == "3"


def test_freshness_crews_stamp_counts_a_506_crew_aa_replaced(build_reference: Path) -> None:
    """Adversarial panel F4: 506 listed the latest week's crew and AA's booth replaced
    it (aa_won or superset); 506 still supplied a crew, so the stamp stays at 3."""
    tables = _patched_freshness_tables(
        second_season_type="regular", second_week=3, second_patched=False, second_aa=True
    )
    assert tables.aa_filled_ids == frozenset()
    payload = _site(tables, build_reference)
    assert payload["freshness"]["crews_through_week"] == "3"


def test_coverage_emits_matched_crew_backup_per_network_and_season(
    build_reference: Path,
) -> None:
    # 04.19 D-13: the backup crew counts in matched_crew and matched_crew_backup only.
    tables = _patched_freshness_tables(
        second_season_type="regular", second_week=3, second_patched=False, second_backup=True
    )
    payload = _site(tables, build_reference)
    rows = payload["coverage"]
    assert isinstance(rows, list)
    assert {row["network"] is None for row in rows} == {True, False}
    for row in rows:
        assert row["matched_crew"] == 2
        assert row["matched_crew_backup"] == 1
        assert row["matched_crew_patched"] == 0


def test_coverage_emits_matched_crew_aa_per_network_and_season(
    build_reference: Path,
) -> None:
    """Phase 27 review WR-05: an Awful Announcing crew counts in matched_crew and
    matched_crew_aa only, never as a 506 match."""
    tables = _patched_freshness_tables(
        second_season_type="regular", second_week=3, second_patched=False, second_aa=True
    )
    payload = _site(tables, build_reference)
    rows = payload["coverage"]
    assert isinstance(rows, list)
    assert {row["network"] is None for row in rows} == {True, False}
    for row in rows:
        assert row["matched_crew"] == 2
        assert row["matched_crew_aa"] == 1
        assert row["matched_crew_backup"] == 0
        assert row["matched_crew_patched"] == 0


def test_freshness_unpatched_crew_advances_stamp(build_reference: Path) -> None:
    tables = _patched_freshness_tables(
        second_season_type="regular", second_week=3, second_patched=False
    )
    payload = _site(tables, build_reference)
    assert payload["freshness"]["crews_through_week"] == "3"


@pytest.mark.parametrize(
    ("reason", "status"), [("no-506-crew", "differs"), ("correction", "correction")]
)
def test_freshness_counts_an_override_on_a_crew_506_listed(reason: str, status: str) -> None:
    from dataclasses import replace

    from booth_review.build.crew_overrides import CrewOverride, apply_crew_overrides
    from booth_review.build.site_data import _build_freshness
    from booth_review.people.registry import PeopleRegistry, Person

    tables = _patched_freshness_tables(
        second_season_type="regular", second_week=3, second_patched=False
    )
    override = CrewOverride(
        2, "net-a", (("p-a", "pbp"),), reason, "press-release", "Example PR", "https://example.com/"
    )
    registry = PeopleRegistry({"p-a": Person("p-a", "P A", ("p-a",), "unknown", None)})
    result = apply_crew_overrides(
        tables.telecasts, tables.telecast_people, {(2, "net-a"): override}, registry, {}
    )
    assert result.statuses == {"2-net-a": status}
    overridden = replace(tables, telecasts=result.telecasts, telecast_people=result.telecast_people)
    assert _build_freshness(overridden)["crews_through_week"] == "3"


def test_crew_source_fields_emit_at_their_index_and_null_otherwise(build_reference: Path) -> None:
    games = [_game_row(game_id=1), _game_row(game_id=2, week=3, date_et=date(2024, 9, 21))]
    telecasts = [
        _telecast_row(telecast_id="1-net-a", game_id=1),
        _telecast_row(
            telecast_id="2-net-a",
            game_id=2,
            date_et=date(2024, 9, 21),
            headline_claim_id="claim-2",
            headline_value=100.0,
            rr_telecast_ids=["cfb-example-2"],
            rr_record_urls=["https://example.com/r2"],
            crew_patched=True,
            crew_source_url="https://example.com/crew-source",
            crew_source_label="Example Network PR",
        ),
    ]
    tables = _build_tables(
        games_rows=games,
        telecast_rows=telecasts,
        flag_rows=[
            {"telecast_id": "1-net-a", "flag_id": "rr-fixture-era-2", "kind": "era"},
            {"telecast_id": "2-net-a", "flag_id": "rr-fixture-era-2", "kind": "era"},
        ],
        people_rows=_people_rows(),
        # A patched telecast always carries the override's main-feed booth.
        telecast_people_rows=[
            {
                "telecast_id": "2-net-a",
                "person_id": "mike-golic-jr",
                "role": "pbp",
                "feed_type": "main",
                "crew_position": 0,
                "s506_pointer": None,
                "source": "crew_override",
            }
        ],
    )
    payload = _site(tables, build_reference)
    columns = payload["telecasts"]
    assert columns["crew_source_url"] == [None, "https://example.com/crew-source"]
    assert columns["crew_source_label"] == [None, "Example Network PR"]
    assert columns["s506_url"][0] == "https://506sports.com/ncaaf.php?yr=2024&wk=1"
    all_row = next(r for r in payload["coverage"] if r["network"] is None)
    assert all_row["matched_crew"] == 2
    assert all_row["matched_crew_patched"] == 1


def test_backup_crew_ships_espn_press_room_credit_and_main_crew(build_reference: Path) -> None:
    """04.19 D-13 (04.3 D-11): a telecast filled from an ESPN Press Room page
    ships its label, its espnpressroom.com page and its main-feed booth, and
    the payload validates under the 2.6.0 contract."""
    release = "https://espnpressroom.com/press-release/synthetic-week-release/"
    games = [_game_row(game_id=1), _game_row(game_id=2, week=3, date_et=date(2024, 9, 21))]
    telecasts = [
        _telecast_row(telecast_id="1-net-a", game_id=1),
        _telecast_row(
            telecast_id="2-net-a",
            game_id=2,
            date_et=date(2024, 9, 21),
            headline_claim_id="claim-2",
            headline_value=100.0,
            rr_telecast_ids=["cfb-example-2"],
            rr_record_urls=["https://example.com/r2"],
            s506_pointer=None,
            crew_patched=False,
            crew_backup=True,
            crew_source_url=release,
            crew_source_label="ESPN Press Room",
        ),
    ]
    tables = _build_tables(
        games_rows=games,
        telecast_rows=telecasts,
        flag_rows=[
            {"telecast_id": "1-net-a", "flag_id": "rr-fixture-era-2", "kind": "era"},
            {"telecast_id": "2-net-a", "flag_id": "rr-fixture-era-2", "kind": "era"},
        ],
        people_rows=_people_rows(),
        # apply_crew_backup's row shape: main feed, a position, no 506 pointer.
        telecast_people_rows=[
            {
                "telecast_id": "2-net-a",
                "person_id": person_id,
                "role": role,
                "feed_type": "main",
                "crew_position": position,
                "s506_pointer": None,
                "source": "crew_backup",
            }
            for position, (person_id, role) in enumerate(
                (("mike-golic-jr", "pbp"), ("mike-golic", "analyst"))
            )
        ],
    )
    payload = _site(tables, build_reference)

    assert payload["schema_version"] == "2.12.0"
    columns = payload["telecasts"]
    assert columns["crew_source_label"] == [None, "ESPN Press Room"]
    assert columns["crew_source_url"] == [None, release]
    people = payload["lookups"]["people"]
    crew = columns["crew"][1]
    assert [people[entry["person"]]["name"] for entry in crew] == ["Mike Golic Jr.", "Mike Golic"]
    assert {entry["feed"] for entry in crew} == {"main"}
    all_row = next(r for r in payload["coverage"] if r["network"] is None)
    assert (all_row["matched_crew"], all_row["matched_crew_patched"]) == (2, 0)
    assert all_row["matched_crew_backup"] == 1
    validate_site_data(payload)


def test_home_spread_emits_closing_spread_and_no_pregame_column(
    build_reference: Path,
) -> None:
    games = [
        _game_row(game_id=1, closing_spread=-6.5, pregame_x=-6.5),
        _game_row(game_id=2, week=3, date_et=date(2024, 9, 21), closing_spread=3.0, pregame_x=-3.0),
        _game_row(
            game_id=3,
            week=4,
            date_et=date(2024, 9, 28),
            closing_spread=None,
            pregame_x=None,
            spread_provider=None,
        ),
    ]
    telecasts = [
        _telecast_row(telecast_id="1-net-a", game_id=1),
        _telecast_row(telecast_id="2-net-a", game_id=2, date_et=date(2024, 9, 21)),
        _telecast_row(telecast_id="3-net-a", game_id=3, date_et=date(2024, 9, 28)),
    ]
    tables = _build_tables(
        games_rows=games,
        telecast_rows=telecasts,
        flag_rows=[],
        people_rows=_people_rows(),
        telecast_people_rows=[],
    )
    columns = _site(tables, build_reference)["telecasts"]
    assert columns["home_spread"] == [-6.5, 3.0, None]
    assert "pregame" not in columns


def test_overtimes_ship_in_both_blocks(build_reference: Path) -> None:
    """The games table's overtime count reaches telecasts and telecasts_unrated unchanged."""
    games = [
        _game_row(game_id=1, overtimes=2),
        _game_row(game_id=2, week=3, date_et=date(2024, 9, 21), overtimes=0),
        _game_row(game_id=3, week=4, date_et=date(2024, 9, 28), overtimes=1),
    ]
    telecasts = [
        _telecast_row(telecast_id="1-net-a", game_id=1),
        _telecast_row(telecast_id="2-net-a", game_id=2, date_et=date(2024, 9, 21)),
        _unrated_row(telecast_id="3-net-a", game_id=3, date_et=date(2024, 9, 28)),
    ]
    tables = _build_tables(
        games_rows=games,
        telecast_rows=telecasts,
        flag_rows=[],
        people_rows=_people_rows(),
        telecast_people_rows=[],
    )
    payload = _site(tables, build_reference)
    assert payload["telecasts"]["overtimes"] == [2, 0]
    assert payload["telecasts_unrated"]["overtimes"] == [1]


# -- bowl franchises and curated rivalries (04.9-05) ----------------------------------------


def _two_game_tables(rows: list[dict[str, object]]) -> BuildTables:
    telecasts = [
        _telecast_row(
            telecast_id=f"{r['game_id']}-net-a",
            game_id=r["game_id"],
            season=r["season"],
            date_et=r["date_et"],
        )
        for r in rows
    ]
    return _build_tables(
        games_rows=rows,
        telecast_rows=telecasts,
        flag_rows=[],
        people_rows=_people_rows(),
        telecast_people_rows=[],
    )


def _bowl_game(game_id: int, season: int) -> dict[str, object]:
    return _game_row(
        game_id=game_id,
        season=season,
        season_type="postseason",
        game_type="bowl",
        start_utc=datetime(season, 12, 28, 17, 0, tzinfo=UTC),
        date_et=date(season, 12, 28),
        # Distinct teams: a game is one (date, away, home) in the contract.
        home_team=f"Fixture Home {game_id}",
        away_team=f"Fixture Away {game_id}",
    )


def test_renamed_bowl_is_one_franchise_with_former_name(
    tmp_path: Path, build_reference: Path
) -> None:
    ref = _bowl_reference(
        tmp_path,
        build_reference,
        "70,Acme Bayside Bowl,Bayside Bowl,true,harbor-bowl\n"
        "71,Acme Harbor Bowl,Harbor Bowl,true,harbor-bowl\n",
    )
    tables = _two_game_tables([_bowl_game(70, 2018), _bowl_game(71, 2021)])
    payload = _site(tables, ref)
    assert payload["lookups"]["bowl_franchises"] == [
        {"slug": "harbor-bowl", "name": "Harbor Bowl", "former": ["Bayside Bowl"]}
    ]
    assert [b["franchise"] for b in payload["lookups"]["bowls"]] == [0, 0]
    assert len(payload["lookups"]["bowls"]) == 2


def test_same_names_in_different_franchises_stay_apart(
    tmp_path: Path, build_reference: Path
) -> None:
    # Both franchises once used one name; the second was renamed later, so their
    # latest names (the labels) differ while the shared-name bowls stay apart.
    ref = _bowl_reference(
        tmp_path,
        build_reference,
        "70,Twin Bowl,Twin Bowl,true,twin-bowl-a\n71,Twin Bowl,Twin Bowl,true,twin-bowl-b\n"
        "72,Later Bowl,Later Bowl,true,twin-bowl-b\n",
    )
    games = [_bowl_game(70, 2018), _bowl_game(71, 2018), _bowl_game(72, 2021)]
    payload = _site(_two_game_tables(games), ref)
    assert len(payload["lookups"]["bowls"]) == 3
    assert [b["franchise"] for b in payload["lookups"]["bowls"]] == [1, 0, 1]
    assert [f["name"] for f in payload["lookups"]["bowl_franchises"]] == [
        "Twin Bowl",
        "Later Bowl",
    ]
    assert len(set(payload["telecasts"]["bowl"])) == 3


def test_two_franchises_with_one_latest_name_fail_count_only(
    tmp_path: Path, build_reference: Path
) -> None:
    from booth_review.errors import VaultStateError

    ref = _bowl_reference(
        tmp_path,
        build_reference,
        "70,Twin Bowl,Twin Bowl,true,twin-bowl-a\n71,Twin Bowl,Twin Bowl,true,twin-bowl-b\n",
    )
    with pytest.raises(VaultStateError) as info:
        _site(_two_game_tables([_bowl_game(70, 2018), _bowl_game(71, 2018)]), ref)
    assert "1 named game(s) repeat another's display name" in str(info.value)
    assert "Twin" not in str(info.value)


def _rivalry_reference(tmp_path: Path, build_reference: Path, rows: str) -> Path:
    import shutil

    reference = tmp_path / "reference"
    shutil.copytree(build_reference, reference)
    (reference / "rivalries.csv").write_text(
        "rivalry_id,name,article,team_a,team_b,season_from,season_to\n" + rows, encoding="utf-8"
    )
    return reference


def _meeting(
    game_id: int, day: int, home: str = "Fixture Home", away: str = "Fixture Away"
) -> dict[str, object]:
    return _game_row(
        game_id=game_id,
        start_utc=datetime(2024, 9, day, 17, 30, tzinfo=UTC),
        date_et=date(2024, 9, day),
        home_team=home,
        away_team=away,
    )


def test_rivalry_tags_first_regular_meeting_only(tmp_path: Path, build_reference: Path) -> None:
    ref = _rivalry_reference(
        tmp_path, build_reference, "the-game,The Game,,Fixture Home,Fixture Away,,\n"
    )
    payload = _site(_two_game_tables([_meeting(1, 14), _meeting(2, 28)]), ref)
    assert payload["telecasts"]["rivalry"] == [0, None]
    assert payload["lookups"]["rivalries"] == [
        {"slug": "the-game", "name": "The Game", "article": None, "teams": [0, 1]}
    ]


def test_rivalry_article_ships_in_lookup(tmp_path: Path, build_reference: Path) -> None:
    ref = _rivalry_reference(
        tmp_path, build_reference, "lake-cup,Lake Cup,the,Fixture Home,Fixture Away,,\n"
    )
    payload = _site(_two_game_tables([_meeting(1, 14)]), ref)
    assert payload["lookups"]["rivalries"] == [
        {"slug": "lake-cup", "name": "Lake Cup", "article": "the", "teams": [0, 1]}
    ]


def test_title_game_before_rivalry_game_is_untagged_and_counted(
    tmp_path: Path, build_reference: Path
) -> None:
    ref = _rivalry_reference(
        tmp_path, build_reference, "the-game,The Game,,Fixture Home,Fixture Away,,\n"
    )
    title = {**_meeting(1, 14), "notes": "SENTINEL ZEBRA Championship"}
    tables = _two_game_tables([title, _meeting(2, 28)])
    counts: dict[str, int] = {}
    site = build_site_data(tables, build_coverage(tables), ref, _GENERATED_AT, counts=counts)
    payload = site.model_dump(mode="json")
    assert payload["telecasts"]["rivalry"] == [None, 0]
    assert counts == {
        "scheduled_games": 0,
        "scheduled_network_unmapped": 0,
        "cfp_slots_shipped": 0,
        "cfp_slot_crews_dropped": 0,
        "cfp_slots_invalid": 0,
        "bowls_no_franchise": 0,
        "rivalry_games_tagged": 1,
        "rivalry_telecasts_tagged": 1,
        "rivalry_title_games_excluded": 1,
        "rivalry_rematches_demoted": 0,
        "unrated_shipped": 0,
        "unrated_left_out": 0,
        "unrated_duplicates_dropped": 0,
        "plotted_duplicates_dropped": 0,
        "rarely_rated_but_mostly_rated": 0,
        "not_rarely_rated_but_mostly_unrated": 0,
        "venue_games_no_id": 2,
        "venue_games_unlocated": 0,
        "venues_shipped": 0,
        "venues_abroad": 0,
        "venue_games_alaska": 0,
        "venue_games_hawaii": 0,
    }
    assert "SENTINEL" not in json.dumps(payload)


def test_rivalry_without_shipped_telecast_is_dropped(tmp_path: Path, build_reference: Path) -> None:
    ref = _rivalry_reference(
        tmp_path,
        build_reference,
        "the-game,The Game,,Fixture Home,Fixture Away,,\n"
        "other,Other,the,Fixture Home,Third Team,,\n",
    )
    games = [_meeting(1, 14), {**_meeting(2, 21, away="Third Team"), "away_id": 300}]
    tables = _build_tables(
        games_rows=games,
        telecast_rows=[_telecast_row()],
        flag_rows=[],
        people_rows=_people_rows(),
        telecast_people_rows=[],
    )
    payload = _site(tables, ref)
    assert [r["slug"] for r in payload["lookups"]["rivalries"]] == ["the-game"]


def test_rivalry_team_missing_from_games_raises_count_only(
    tmp_path: Path, build_reference: Path
) -> None:
    from booth_review.errors import VaultStateError

    ref = _rivalry_reference(
        tmp_path, build_reference, "the-game,The Game,,SENTINEL ZEBRA,Fixture Away,,\n"
    )
    with pytest.raises(VaultStateError, match="1 team name") as info:
        _site(_two_game_tables([_meeting(1, 14)]), ref)
    assert "SENTINEL" not in str(info.value)


def test_header_only_rivalries_emit_empty_lookup(
    small_tables: BuildTables, build_reference: Path
) -> None:
    payload = _site(small_tables, build_reference)
    assert payload["lookups"]["rivalries"] == []
    assert set(payload["telecasts"]["rivalry"]) == {None}


# -- 04.13: telecasts_unrated ----------------------------------------------------------------


def _unrated_row(**overrides: object) -> dict[str, object]:
    defaults: dict[str, object] = {
        "rated": False,
        "plotted": False,
        "crew_matched": False,
        "headline_claim_id": None,
        "headline_value": None,
        "headline_publisher": None,
        "headline_source_url": None,
        "measurement_type": "unknown",
        "rr_current_check": None,
        "rr_telecast_ids": [],
        "rr_record_urls": [],
    }
    defaults.update(overrides)
    return _telecast_row(**defaults)


def _site_with_counts(
    tables: BuildTables, reference_directory: Path, **kwargs: Any
) -> tuple[dict[str, Any], dict[str, int]]:
    counts: dict[str, int] = {}
    site = build_site_data(
        tables, build_coverage(tables), reference_directory, _GENERATED_AT, counts=counts, **kwargs
    )
    return site.model_dump(mode="json"), counts


def test_unrated_block_ships_every_main_feed_game_with_a_network(
    small_tables: BuildTables, build_reference: Path
) -> None:
    from booth_review.contract.models import UNRATED_FIELDS

    payload, counts = _site_with_counts(small_tables, build_reference)
    block = payload["telecasts_unrated"]
    assert set(block) == set(UNRATED_FIELDS)
    # Sorted by date, kickoff, telecast_id: 4-net-d (rated, alt-only figure),
    # 5-net-c, 6-net-b, 7-net-d.
    assert block["date"] == ["2024-09-14", "2024-09-14", "2024-09-21", "2024-12-30"]
    assert block["cause"] == ["none", "rarely_rated", "rr_dip", "rarely_rated"]
    assert [len(c) for c in block["crew"]] == [0, 1, 0, 0]
    assert counts["unrated_shipped"] == len(block["season"]) == 4
    # Main-feed, not plotted, not shipped: only the one with no network.
    assert counts["unrated_left_out"] == 1
    assert counts["unrated_duplicates_dropped"] == 0
    assert counts["plotted_duplicates_dropped"] == 0
    assert isinstance(counts["rarely_rated_but_mostly_rated"], int)
    assert isinstance(counts["not_rarely_rated_but_mostly_unrated"], int)


def test_duplicate_unrated_rows_for_one_game_ship_once(
    small_tables: BuildTables, build_reference: Path
) -> None:
    # WR-01: a second unrated telecast on an already-shipped game is dropped.
    from booth_review.build.shipped import unrated_shipped_expr

    unrated = small_tables.telecasts.filter(unrated_shipped_expr())
    extra = unrated.head(1).with_columns(pl.lit("zz-dup").alias("telecast_id"))
    tables = dataclasses.replace(
        small_tables, telecasts=pl.concat([small_tables.telecasts, extra], how="diagonal_relaxed")
    )
    payload, counts = _site_with_counts(tables, build_reference)
    assert len(payload["telecasts_unrated"]["season"]) == 4
    assert counts["unrated_shipped"] == 4
    assert counts["unrated_duplicates_dropped"] == 1


def test_rated_block_repeating_a_game_keeps_the_first_and_counts_the_rest(
    small_tables: BuildTables, build_reference: Path
) -> None:
    # R2-WR-01: a second plotted telecast on one game is dropped, not fatal.
    baseline, _ = _site_with_counts(small_tables, build_reference)
    plotted = small_tables.telecasts.filter(pl.col("plotted")).sort(
        ["date_et", "kickoff_et", "telecast_id"], nulls_last=True
    )
    # A later telecast (sorts after every original) on the same game.
    extra = plotted.head(1).with_columns(
        pl.lit("zzz-dup").alias("telecast_id"),
        (pl.col("headline_value") + 1).alias("headline_value"),
    )
    tables = dataclasses.replace(
        small_tables, telecasts=pl.concat([small_tables.telecasts, extra], how="diagonal_relaxed")
    )
    payload, counts = _site_with_counts(tables, build_reference)
    assert counts["plotted_duplicates_dropped"] == 1
    assert payload["telecasts"] == baseline["telecasts"]


def test_rated_block_is_unchanged_by_unrated_rows(
    small_tables: BuildTables, build_reference: Path
) -> None:
    rated_only = dataclasses.replace(
        small_tables, telecasts=small_tables.telecasts.filter(pl.col("plotted"))
    )
    with_unrated = _site(small_tables, build_reference)["telecasts"]
    without = _site(rated_only, build_reference)["telecasts"]
    for name in (
        "season",
        "date",
        "kickoff",
        "viewers",
        "measurement_type",
        "source_url",
        "rr_urls",
        "combined_feeds",
        "away_points",
        "home_points",
        "excitement",
        "home_spread",
        "game_type",
    ):
        assert with_unrated[name] == without[name], name


def test_unrated_postseason_without_bowl_row_strict_raises_lenient_builds(
    tmp_path: Path, build_reference: Path
) -> None:
    from booth_review.errors import BowlCrosswalkError

    ref = _bowl_reference(tmp_path, build_reference, "")
    tables = _build_tables(
        games_rows=[_bowl_game(70, 2022)],
        telecast_rows=[_unrated_row(telecast_id="70-net-a", game_id=70, season=2022)],
        flag_rows=[],
        people_rows=_people_rows(),
        telecast_people_rows=[],
    )
    with pytest.raises(BowlCrosswalkError, match="1 shipped postseason row"):
        _site(tables, ref)
    payload, counts = _site_with_counts(tables, ref, bowl_crosswalk="lenient")
    assert payload["telecasts_unrated"]["bowl"] == [None]
    assert counts["bowls_no_franchise"] == 0


def test_unrated_bowl_sets_the_franchise_name_and_moves_the_rated_core_to_former(
    tmp_path: Path, build_reference: Path
) -> None:
    ref = _bowl_reference(
        tmp_path,
        build_reference,
        "70,Acme Bayside Bowl,Bayside Bowl,true,harbor-bowl\n"
        "71,Acme Harbor Bowl,Harbor Bowl,true,harbor-bowl\n",
    )
    tables = _build_tables(
        games_rows=[_bowl_game(70, 2018), _bowl_game(71, 2021)],
        telecast_rows=[
            _telecast_row(telecast_id="70-net-a", game_id=70, season=2018),
            _unrated_row(telecast_id="71-net-a", game_id=71, season=2021),
        ],
        flag_rows=[],
        people_rows=_people_rows(),
        telecast_people_rows=[],
    )
    payload = _site(tables, ref)
    assert payload["lookups"]["bowl_franchises"] == [
        {"slug": "harbor-bowl", "name": "Harbor Bowl", "former": ["Bayside Bowl"]}
    ]
    assert payload["telecasts_unrated"]["bowl"] == [1]


def test_rivalry_whose_only_meeting_is_unrated_is_kept_and_tagged(
    tmp_path: Path, build_reference: Path
) -> None:
    ref = _rivalry_reference(
        tmp_path, build_reference, "the-game,The Game,,Fixture Home,Fixture Away,,\n"
    )
    tables = _build_tables(
        games_rows=[_meeting(1, 14)],
        telecast_rows=[_unrated_row(telecast_id="1-net-a", game_id=1)],
        flag_rows=[],
        people_rows=_people_rows(),
        telecast_people_rows=[],
    )
    payload, counts = _site_with_counts(tables, ref)
    assert [r["slug"] for r in payload["lookups"]["rivalries"]] == ["the-game"]
    assert payload["telecasts_unrated"]["rivalry"] == [0]
    assert payload["telecasts"]["season"] == []
    assert counts["rivalry_telecasts_tagged"] == 1


def test_unrated_games_feed_the_lookups(tmp_path: Path, build_reference: Path) -> None:
    tables = _build_tables(
        games_rows=[_meeting(1, 14)],
        telecast_rows=[_unrated_row(telecast_id="1-net-c", game_id=1, network_id="net-c")],
        flag_rows=[],
        people_rows=_people_rows(),
        telecast_people_rows=[],
    )
    payload = _site(tables, build_reference)
    assert [t["name"] for t in payload["lookups"]["teams"]] == ["Fixture Away", "Fixture Home"]
    assert "net-c" in [n["id"] for n in payload["lookups"]["networks"]]


def _with_venues(
    tables: BuildTables, venue_by_game: dict[int, int | None], venues: list[dict[str, object]]
) -> BuildTables:
    ids = [venue_by_game.get(int(g)) for g in tables.games["game_id"].to_list()]
    games = tables.games.with_columns(pl.Series("venue_id", ids, dtype=pl.Int64))
    venue_frame = pl.DataFrame(venues, schema=VENUES_SCHEMA)
    return dataclasses.replace(tables, games=games, venues=venue_frame)


_TEST_VENUES: list[dict[str, object]] = [
    {
        "venue_id": 10,
        "name": "Test Isle Stadium",
        "city": "Testolulu",
        "state": "HI",
        "country": "US",
        "lat": 21.37291234,
        "lon": -157.93011234,
    },
    {
        "venue_id": 20,
        "name": "Test Harbour Park",
        "city": "Testlin",
        "state": "",
        "country": "IE",
        "lat": 53.3352,
        "lon": -6.2285,
    },
    {
        "venue_id": 30,
        "name": "Test No Coordinates",
        "city": "Nowhere",
        "state": "TS",
        "country": "US",
        "lat": None,
        "lon": None,
    },
    {
        "venue_id": 40,
        "name": "Test Unused Field",
        "city": "Unused",
        "state": "TS",
        "country": "US",
        "lat": 40.0,
        "lon": -100.0,
    },
]
_TEST_VENUE_BY_GAME: dict[int, int | None] = {
    1: 10,
    2: 20,  # neutral site: the venue's own location, not the home team's
    3: 30,  # venue without coordinates
    4: 10,
    5: 99,  # venue id missing from the venue list
    6: None,  # no venue id
    500007: 10,
}


def test_place_uses_the_games_own_venue_including_neutral_sites(
    small_tables: BuildTables, build_reference: Path
) -> None:
    tables = _with_venues(small_tables, _TEST_VENUE_BY_GAME, _TEST_VENUES)
    payload = _site(tables, build_reference)
    venues = payload["lookups"]["venues"]
    assert [v["name"] for v in venues] == ["Test Isle Stadium", "Test Harbour Park"]
    assert venues[0]["lat"] == 21.3729
    assert venues[0]["lon"] == -157.9301
    assert venues[1]["state"] is None
    rated = payload["telecasts"]
    neutral_index = rated["neutral"].index(True)
    assert venues[rated["place"][neutral_index]]["country"] == "IE"
    assert rated["place"].count(None) == 1  # game 3: venue without coordinates


def test_venue_counts_are_numbers_and_follow_d16(
    small_tables: BuildTables, build_reference: Path
) -> None:
    tables = _with_venues(small_tables, _TEST_VENUE_BY_GAME, _TEST_VENUES)
    counts: dict[str, int] = {}
    build_site_data(tables, build_coverage(tables), build_reference, _GENERATED_AT, counts=counts)
    assert counts["venue_games_no_id"] == 1
    assert counts["venue_games_unlocated"] == 2
    assert counts["venues_shipped"] == 2
    assert counts["venues_abroad"] == 1
    assert counts["venue_games_hawaii"] == 3
    assert counts["venue_games_alaska"] == 0


def test_unused_venue_is_not_shipped(small_tables: BuildTables, build_reference: Path) -> None:
    tables = _with_venues(small_tables, _TEST_VENUE_BY_GAME, _TEST_VENUES)
    names = [v["name"] for v in _site(tables, build_reference)["lookups"]["venues"]]
    assert "Test Unused Field" not in names


def test_empty_venue_list_places_nothing_and_counts_unlocated(
    small_tables: BuildTables, build_reference: Path
) -> None:
    tables = _with_venues(small_tables, _TEST_VENUE_BY_GAME, [])
    counts: dict[str, int] = {}
    payload = build_site_data(
        tables, build_coverage(tables), build_reference, _GENERATED_AT, counts=counts
    ).model_dump(mode="json")
    assert payload["lookups"]["venues"] == []
    assert set(payload["telecasts"]["place"]) == {None}
    assert set(payload["telecasts_unrated"]["place"]) == {None}
    assert counts["venue_games_unlocated"] == 6
    assert counts["venue_games_no_id"] == 1


def test_venue_build_is_deterministic(small_tables: BuildTables, build_reference: Path) -> None:
    tables = _with_venues(small_tables, _TEST_VENUE_BY_GAME, _TEST_VENUES)
    assert _site(tables, build_reference) == _site(tables, build_reference)


# -- Phase 10: booth tiers ---------------------------------------------------------------------


def _booth_row(telecast_id: str, **overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "telecast_id": telecast_id,
        "family": "fox",
        "season": 2024,
        "pbp_person_id": "dale-harlow",
        "analyst_person_id": "regular-analyst",
        "game_analyst_person_id": "regular-analyst",
        "is_fill_in": False,
        "rank": 2,
        "tier": "b",
        "lead_network_id": None,
    }
    row.update(overrides)
    return row


def _booth_reference(tmp_path: Path, build_reference: Path) -> Path:
    """The synthetic reference with real network families, so booths can name them."""
    target = tmp_path / "booth-reference"
    shutil.copytree(build_reference, target)
    networks = target / "networks.csv"
    networks.write_text(
        networks.read_text().replace("family-a", "disney").replace("family-b", "fox")
    )
    return target


def _booth_tables(small_tables: BuildTables, rows: list[dict[str, object]]) -> BuildTables:
    extra = pl.DataFrame(
        [
            {
                "person_id": "regular-analyst",
                "canonical_name": "Regular Analyst",
                "variants": ["Regular Analyst"],
                "usual_role": "analyst",
                "registered": True,
            }
        ],
        schema=PEOPLE_SCHEMA,
    )
    return dataclasses.replace(
        small_tables,
        people=pl.concat([small_tables.people, extra]),
        booth_tiers=pl.DataFrame(rows, schema=BOOTH_TIERS_SCHEMA),
    )


def test_default_booth_tiers_ship_no_booths(
    small_tables: BuildTables, build_reference: Path
) -> None:
    payload = _site(small_tables, build_reference)
    assert payload["lookups"]["booths"] == []
    assert payload["telecasts"]["booth"] == [None] * len(payload["telecasts"]["season"])
    assert payload["telecasts_unrated"]["booth"] == [None] * len(
        payload["telecasts_unrated"]["season"]
    )


def test_booth_tiers_ship_sorted_and_indexed_in_both_blocks(
    small_tables: BuildTables, build_reference: Path, tmp_path: Path
) -> None:
    rows = [
        _booth_row("2-net-b"),
        _booth_row("6-net-b"),  # the unrated telecast of the same booth
        _booth_row(
            "1-net-a",
            family="disney",
            pbp_person_id="mike-golic-jr",
            analyst_person_id=None,
            rank=3,
            tier="other",
            lead_network_id="net-e",
        ),
    ]
    payload = _site(_booth_tables(small_tables, rows), _booth_reference(tmp_path, build_reference))
    lookups = payload["lookups"]
    people = [p["id"] for p in lookups["people"]]
    networks = [n["id"] for n in lookups["networks"]]
    booths = lookups["booths"]
    assert [(b["family"], b["season"]) for b in booths] == [("disney", 2024), ("fox", 2024)]
    assert people[booths[1]["pbp"]] == "dale-harlow"
    # The regular analyst is on no shipped crew row, so they neither ship nor get an index.
    assert booths[1]["analyst"] is None
    assert "regular-analyst" not in people
    assert booths[0]["analyst"] is None
    assert (booths[1]["rank"], booths[1]["tier"]) == (2, "b")
    assert networks[booths[0]["lead_network"]] == "net-e"
    assert booths[1]["lead_network"] is None
    rated, unrated = payload["telecasts"], payload["telecasts_unrated"]
    # Rated rows are ordered by date: 1-net-a (0), 2-net-b (1).
    assert rated["booth"][:2] == [0, 1]
    assert unrated["booth"].count(1) == 1
    assert sum(b is not None for b in unrated["booth"]) == 1


def test_booth_regular_analyst_on_a_shipped_crew_row_ships(
    small_tables: BuildTables, build_reference: Path, tmp_path: Path
) -> None:
    rows = [_booth_row("2-net-b", analyst_person_id="mike-golic")]
    payload = _site(_booth_tables(small_tables, rows), _booth_reference(tmp_path, build_reference))
    people = [p["id"] for p in payload["lookups"]["people"]]
    booth = payload["lookups"]["booths"][0]
    assert people[booth["analyst"]] == "mike-golic"


def test_booth_tier_for_unshipped_telecast_is_ignored(
    small_tables: BuildTables, build_reference: Path, tmp_path: Path
) -> None:
    rows = [_booth_row("2-net-b"), _booth_row("8-none", pbp_person_id="kris-venn")]
    payload = _site(_booth_tables(small_tables, rows), _booth_reference(tmp_path, build_reference))
    booths = payload["lookups"]["booths"]
    assert len(booths) == 1
    assert payload["lookups"]["people"][booths[0]["pbp"]]["id"] == "dale-harlow"


def test_disagreeing_booth_rows_raise_a_count_only_error(
    small_tables: BuildTables, build_reference: Path, tmp_path: Path
) -> None:
    from booth_review.errors import VaultStateError

    rows = [_booth_row("2-net-b"), _booth_row("6-net-b", rank=1, tier="a")]
    with pytest.raises(VaultStateError, match=r"booth_tiers: 1 telecast"):
        _site(_booth_tables(small_tables, rows), _booth_reference(tmp_path, build_reference))


# -- telecasts_scheduled (Phase 18 Plan 06) ----------------------------------------------------


def _cfbd_game(game_id: int, week: int, start: datetime, **overrides: object) -> CfbdGame:
    defaults: dict[str, object] = {
        "id": game_id,
        "season": 2026,
        "week": week,
        "season_type": "regular",
        "start_date": start,
        "start_time_tbd": False,
        "completed": False,
        "neutral_site": False,
        "conference_game": True,
        "venue": None,
        "home_id": game_id,
        "home_team": f"Sched Home {game_id}",
        "home_classification": "fbs",
        "home_conference": "Fixture Conference",
        "home_points": None,
        "away_id": game_id + 500,
        "away_team": f"Sched Away {game_id}",
        "away_classification": "fbs",
        "away_conference": "Fixture Conference",
        "away_points": None,
        "excitement_index": None,
        "notes": None,
    }
    defaults.update(overrides)
    return CfbdGame(**defaults)  # type: ignore[arg-type]


def _sched_row(game: CfbdGame, **overrides: object) -> dict[str, object]:
    eastern = game.start_date.astimezone(ZoneInfo("America/New_York"))
    fields: dict[str, object] = {
        "game_id": game.id,
        "season": 2026,
        "week": game.week,
        "date_et": eastern.date(),
        "kickoff_et": None if game.start_time_tbd else eastern.isoformat(),
        "home_team": game.home_team,
        "away_team": game.away_team,
        "home_points": None,
        "away_points": None,
        "home_rank": None,
        "away_rank": None,
        "excitement": None,
        "closing_spread": None,
        "pregame_x": None,
    }
    fields.update(overrides)
    return _game_row(**fields)


def _scheduled_site(
    base: BuildTables,
    cfbd_games: list[CfbdGame],
    networks: dict[int, tuple[str | None, list[str]]],
    build_reference: Path,
    row_overrides: dict[int, dict[str, object]] | None = None,
    *,
    generated_at: datetime = _GENERATED_AT,
    extra_telecasts: list[dict[str, object]] | None = None,
    crews: dict[int, ScheduledCrew] | None = None,
    kickoffs: dict[int, str] | None = None,
    bowl_crosswalk: Literal["strict", "lenient"] = "strict",
    postseason_ranks: dict[str, int] | None = None,
) -> dict[str, Any]:
    rows = [_sched_row(g, **(row_overrides or {}).get(g.id, {})) for g in cfbd_games]
    frame = pl.concat([base.games, _games_frame(rows)], how="vertical_relaxed")
    if extra_telecasts:
        base = dataclasses.replace(
            base,
            telecasts=pl.concat(
                [base.telecasts, _telecasts_frame(extra_telecasts)], how="vertical_relaxed"
            ),
        )
    schedule = ScheduleInputs(
        season=2026,
        games=tuple(cfbd_games),
        weeks=tuple(week_refs(cfbd_games, 2026)),
        labels=week_labels(cfbd_games, 2026),
        networks=networks,
        network_unmapped=1,
        crews=crews or {},
        kickoffs=kickoffs or {},
        postseason_ranks=postseason_ranks or {},
        stamps={
            "5": {
                "schedule_updated_at": "2026-09-26T10:00:00Z",
                "crews_506_saved_at": None,
                "crews_espnpr_saved_at": None,
                "espnpr_week": None,
            }
        },
    )
    tables = dataclasses.replace(base, games=frame, schedule=schedule)
    counts: dict[str, int] = {}
    site = build_site_data(
        tables,
        build_coverage(tables),
        build_reference,
        generated_at,
        counts=counts,
        bowl_crosswalk=bowl_crosswalk,
    )
    payload = site.model_dump(mode="json")
    payload["_counts"] = counts
    return payload


def _et_utc(month: int, day: int, hour: int) -> datetime:
    return datetime(2026, month, day, hour, tzinfo=ZoneInfo("America/New_York")).astimezone(UTC)


def _weeks_four_to_six() -> list[CfbdGame]:
    return [
        _cfbd_game(101, 4, _et_utc(9, 26, 12)),
        _cfbd_game(102, 5, _et_utc(10, 3, 12)),
        _cfbd_game(103, 5, _et_utc(10, 3, 19), start_time_tbd=True),
        _cfbd_game(104, 5, _et_utc(10, 3, 20)),
        _cfbd_game(105, 6, _et_utc(10, 10, 12)),
    ]


def test_scheduled_ships_current_and_past_weeks_not_later_ones(
    small_tables: BuildTables, build_reference: Path
) -> None:
    payload = _scheduled_site(
        small_tables,
        _weeks_four_to_six(),
        {102: ("net-a", ["net-a"]), 101: ("net-b", ["net-b"])},
        build_reference,
    )
    block = payload["telecasts_scheduled"]
    teams = [payload["lookups"]["teams"][i]["name"] for i in block["home_team"]]
    assert teams == ["Sched Home 101", "Sched Home 102", "Sched Home 104", "Sched Home 103"]
    assert payload["freshness"]["weekend"]["label"] == "5"
    assert payload["freshness"]["weekend"]["number"] == 5
    assert payload["freshness"]["weekend"]["schedule_updated_at"] == "2026-09-26T10:00:00Z"
    assert [w["label"] for w in payload["lookups"]["weeks"]] == ["4", "5", "6"]
    assert payload["_counts"]["scheduled_games"] == 4
    assert payload["_counts"]["scheduled_network_unmapped"] == 1


def _with_bowls() -> list[CfbdGame]:
    """Weeks 4 to 6, then two FBS bowls (Tue Dec 15, Sat Jan 2) and an FCS playoff game."""
    post: dict[str, object] = {"season_type": "postseason"}
    return [
        *_weeks_four_to_six(),
        _cfbd_game(201, 1, _et_utc(12, 15, 17), **post),
        _cfbd_game(202, 1, datetime(2027, 1, 2, 12, tzinfo=ZoneInfo("America/New_York")), **post),
        _cfbd_game(
            203,
            1,
            _et_utc(12, 19, 12),
            home_classification="fcs",
            away_classification="fcs",
            **post,
        ),
    ]


_BOWL_ROWS: dict[int, dict[str, object]] = {
    gid: {"season_type": "postseason", "game_type": "bowl"} for gid in (201, 202, 203)
}


def test_scheduled_bowls_week_ships_every_unplayed_bowl_once_the_season_ends(
    small_tables: BuildTables, build_reference: Path
) -> None:
    payload = _scheduled_site(
        small_tables,
        _with_bowls(),
        {},
        build_reference,
        _BOWL_ROWS,
        generated_at=datetime(2026, 12, 16, 12, tzinfo=UTC),
    )
    weeks = payload["lookups"]["weeks"]
    assert weeks[-1] == {"label": "B", "number": 7, "start": "2026-12-14", "end": "2027-01-03"}
    assert payload["freshness"]["weekend"]["label"] == "B"
    assert payload["freshness"]["weekend"]["number"] == 7
    block = payload["telecasts_scheduled"]
    teams = [payload["lookups"]["teams"][i]["name"] for i in block["home_team"]]
    # Every regular-season game ships (all weeks are past), then both FBS bowls; the FCS
    # playoff game is not FBS-involving and never ships.
    assert teams[-2:] == ["Sched Home 201", "Sched Home 202"]
    assert "Sched Home 203" not in teams
    assert block["week"][-2:] == ["B", "B"]


def test_scheduled_bowls_stay_out_while_a_numbered_week_is_current(
    small_tables: BuildTables, build_reference: Path
) -> None:
    payload = _scheduled_site(small_tables, _with_bowls(), {}, build_reference, _BOWL_ROWS)
    assert payload["freshness"]["weekend"]["label"] == "5"
    assert [w["label"] for w in payload["lookups"]["weeks"]] == ["4", "5", "6", "B"]
    block = payload["telecasts_scheduled"]
    assert "B" not in block["week"]


def test_scheduled_postseason_games_carry_type_round_and_bowl(
    small_tables: BuildTables, build_reference: Path, tmp_path: Path
) -> None:
    """2.11.0: a scheduled bowl ships its game type and bowl (a franchise only it names still
    lands in the lookups), a scheduled CFP game at a bowl its round and bowl, and a postseason
    game with no bowls.csv row a null bowl rather than a build failure."""
    import shutil

    reference = tmp_path / "reference"
    shutil.copytree(build_reference, reference)
    with (reference / "bowls.csv").open("a", encoding="utf-8") as handle:
        handle.write("201,Acme Gulfport Bowl,Gulfport Bowl,true,gulfport-bowl\n")
        handle.write("202,Lakeside Bowl Classic,Lakeside Bowl,true,lakeside-bowl\n")
    games = [*_with_bowls()]
    games.append(
        _cfbd_game(204, 1, _et_utc(12, 19, 20), season_type="postseason"),
    )
    rows: dict[int, dict[str, object]] = {
        **_BOWL_ROWS,
        202: {"season_type": "postseason", "game_type": "playoff", "playoff_round": "quarterfinal"},
        204: {"season_type": "postseason", "game_type": "bowl"},
    }
    payload = _scheduled_site(
        small_tables,
        games,
        {},
        reference,
        rows,
        generated_at=datetime(2026, 12, 16, 12, tzinfo=UTC),
    )
    block = payload["telecasts_scheduled"]
    lookups = payload["lookups"]
    homes = [lookups["teams"][i]["name"] for i in block["home_team"]]
    at = {home: k for k, home in enumerate(homes)}
    bowl, cfp, unnamed = at["Sched Home 201"], at["Sched Home 202"], at["Sched Home 204"]
    assert block["game_type"][bowl] == "bowl"
    assert block["playoff_round"][bowl] is None
    assert lookups["bowls"][block["bowl"][bowl]]["core"] == "Gulfport Bowl"
    assert block["game_type"][cfp] == "playoff"
    assert block["playoff_round"][cfp] == "quarterfinal"
    assert lookups["bowls"][block["bowl"][cfp]]["core"] == "Lakeside Bowl"
    assert block["game_type"][unnamed] == "bowl"
    assert block["bowl"][unnamed] is None
    assert {"gulfport-bowl", "lakeside-bowl"} <= {f["slug"] for f in lookups["bowl_franchises"]}
    regular = [k for k, t in enumerate(block["game_type"]) if t == "regular"]
    assert regular
    assert all(block["bowl"][k] is None and block["playoff_round"][k] is None for k in regular)


_SLOT_HEADER = (
    "season,slot,playoff_round,date_et,kickoff_et,network_id,outlets,cfbd_venue_id,"
    "official_name,core_name,franchise,home_team,away_team,pbp_person_id,analyst_person_id,"
    "crew_source_url,crew_source_label,source_url\n"
)
_SLOT_PR = "https://espnpressroom.com/press-release/synthetic-cfp-commentators/"
_SLOT_SCHEDULE = "https://example.com/synthetic-cfp-schedule/"


def _slot_reference(tmp_path: Path, build_reference: Path, rows: str) -> Path:
    import shutil

    reference = tmp_path / "reference"
    shutil.copytree(build_reference, reference)
    (reference / "cfp_slots.csv").write_text(_SLOT_HEADER + rows, encoding="utf-8")
    return reference


def test_announced_cfp_games_ship_with_tbd_sides_until_cfbd_lists_them(
    small_tables: BuildTables, build_reference: Path, tmp_path: Path
) -> None:
    """2.12.0: a cfp_slots.csv game CFBD does not list ships as a scheduled CFP row with a
    null (TBD) side for each team not yet placed, its round, bowl, network and cited booth;
    a slot CFBD lists (same season, round and venue) ships only as CFBD's game, and the
    Bowls week runs to the Sunday after the last slot."""
    reference = _slot_reference(
        tmp_path,
        build_reference,
        "2026,lakeside,quarterfinal,2026-12-30,19:30,net-a,net-a,900,"
        f"Acme Lakeside Bowl,Lakeside Bowl,lakeside-bowl,Sched Home 102,,,,,,{_SLOT_SCHEDULE}\n"
        "2026,gulfport,semifinal,2027-01-02,12:00,net-a,net-a,901,"
        f"Gulfport Bowl,Gulfport Bowl,gulfport-bowl,,,,,,,{_SLOT_SCHEDULE}\n"
        "2026,title,championship,2027-01-25,19:30,net-a,net-a,902,,,,,,"
        f"mike-golic-jr,dale-harlow,{_SLOT_PR},ESPN Press Room,{_SLOT_SCHEDULE}\n"
        # Another season's slot never ships.
        "2025,old,championship,2026-01-19,19:30,net-a,net-a,902,,,,,,,,,,"
        f"{_SLOT_SCHEDULE}\n",
    )
    rows: dict[int, dict[str, object]] = {
        **_BOWL_ROWS,
        # CFBD lists the Gulfport semifinal: its slot gives way to the game.
        202: {
            "season_type": "postseason",
            "game_type": "playoff",
            "playoff_round": "semifinal",
            "venue_id": 901,
        },
    }
    payload = _scheduled_site(
        small_tables,
        _with_bowls(),
        {},
        reference,
        rows,
        generated_at=datetime(2026, 12, 16, 12, tzinfo=UTC),
        postseason_ranks={normalize_team("Sched Home 102"): 2},
    )
    block = payload["telecasts_scheduled"]
    lookups = payload["lookups"]
    slots = [k for k, home in enumerate(block["home_team"]) if block["away_team"][k] is None]
    assert len(slots) == 2
    quarter, title = slots
    assert lookups["teams"][block["home_team"][quarter]]["name"] == "Sched Home 102"
    # A placed seed takes its rank in the poll postseason games take; a TBD side has none.
    assert (block["home_rank"][quarter], block["away_rank"][quarter]) == (2, None)
    assert block["date"][quarter] == "2026-12-30"
    assert block["kickoff"][quarter] == "2026-12-30T19:30:00-05:00"
    assert block["time_slot"][quarter] == "prime"
    assert block["game_type"][quarter] == "playoff"
    assert block["playoff_round"][quarter] == "quarterfinal"
    assert lookups["bowls"][block["bowl"][quarter]]["core"] == "Lakeside Bowl"
    assert lookups["networks"][block["network"][quarter]]["id"] == "net-a"
    assert block["neutral"][quarter] is True
    assert block["week"][quarter] == "B"
    assert block["crew"][quarter] == []
    assert block["home_conference"][quarter] is not None
    assert block["home_team"][title] is None
    assert (block["home_rank"][title], block["away_rank"][title]) == (None, None)
    assert block["playoff_round"][title] == "championship"
    assert block["bowl"][title] is None
    people = lookups["people"]
    assert [(people[e["person"]]["id"], e["role"]) for e in block["crew"][title]] == [
        ("mike-golic-jr", "pbp"),
        ("dale-harlow", "analyst"),
    ]
    assert block["crew_source_url"][title] == _SLOT_PR
    assert block["crew_source_label"][title] == "ESPN Press Room"
    # The listed semifinal ships once, as CFBD's game with its teams.
    semis = [k for k, r in enumerate(block["playoff_round"]) if r == "semifinal"]
    assert [lookups["teams"][block["home_team"][k]]["name"] for k in semis] == ["Sched Home 202"]
    bowls_week = next(w for w in lookups["weeks"] if w["label"] == "B")
    assert bowls_week["end"] == "2027-01-31"
    assert payload["_counts"]["cfp_slots_shipped"] == 2
    assert payload["_counts"]["cfp_slot_crews_dropped"] == 0


def test_cfp_slots_wait_for_the_bowls_week_and_drop_an_unknown_booth(
    small_tables: BuildTables, build_reference: Path, tmp_path: Path
) -> None:
    rows = (
        "2026,title,championship,2027-01-25,19:30,net-a,net-a,902,,,,,,"
        f"nobody-known,dale-harlow,{_SLOT_PR},ESPN Press Room,{_SLOT_SCHEDULE}\n"
    )
    reference = _slot_reference(tmp_path, build_reference, rows)
    early = _scheduled_site(small_tables, _with_bowls(), {}, reference, _BOWL_ROWS)
    assert early["freshness"]["weekend"]["label"] == "5"
    assert None not in early["telecasts_scheduled"]["home_team"]
    assert early["_counts"]["cfp_slots_shipped"] == 0
    late = _scheduled_site(
        small_tables,
        _with_bowls(),
        {},
        reference,
        _BOWL_ROWS,
        generated_at=datetime(2026, 12, 16, 12, tzinfo=UTC),
    )
    block = late["telecasts_scheduled"]
    k = block["home_team"].index(None)
    assert block["crew"][k] == []
    assert block["crew_source_url"][k] is None
    assert late["_counts"]["cfp_slot_crews_dropped"] == 1


def test_malformed_cfp_slots_fail_a_strict_build_but_never_the_job(
    small_tables: BuildTables, build_reference: Path, tmp_path: Path
) -> None:
    reference = _slot_reference(
        tmp_path,
        build_reference,
        f"2026,title,final-four,2027-01-25,19:30,net-a,net-a,902,,,,,,,,,,{_SLOT_SCHEDULE}\n",
    )
    with pytest.raises(ReferenceTableError, match=r"cfp_slots\.csv: line 2"):
        _scheduled_site(small_tables, _with_bowls(), {}, reference, _BOWL_ROWS)
    payload = _scheduled_site(
        small_tables,
        _with_bowls(),
        {},
        reference,
        _BOWL_ROWS,
        generated_at=datetime(2026, 12, 16, 12, tzinfo=UTC),
        bowl_crosswalk="lenient",
    )
    assert None not in payload["telecasts_scheduled"]["home_team"]
    assert payload["_counts"]["cfp_slots_invalid"] == 1
    assert payload["_counts"]["cfp_slots_shipped"] == 0


def test_scheduled_rivalry_meeting_is_tagged(
    small_tables: BuildTables, build_reference: Path, tmp_path: Path
) -> None:
    """2.9.0: a scheduled game that is a rivalry's first meeting carries the rivalry, and
    the rivalry ships in the lookup even with no telecast row behind it."""
    ref = _rivalry_reference(
        tmp_path, build_reference, "sched-cup,Sched Cup,the,Sched Home 102,Sched Away 102,,\n"
    )
    # Own team ids, so the pair is not the fixture telecast's default teams.
    own_ids = {102: {"home_id": 9102, "away_id": 9602}}
    payload = _scheduled_site(small_tables, _weeks_four_to_six(), {}, ref, own_ids)
    block = payload["telecasts_scheduled"]
    homes = [payload["lookups"]["teams"][i]["name"] for i in block["home_team"]]
    assert block["rivalry"] == [0 if h == "Sched Home 102" else None for h in homes]
    assert [r["slug"] for r in payload["lookups"]["rivalries"]] == ["sched-cup"]


def test_scheduled_tbd_kickoff_and_radio_only_network_are_null(
    small_tables: BuildTables, build_reference: Path
) -> None:
    payload = _scheduled_site(
        small_tables, _weeks_four_to_six(), {102: ("net-a", ["net-a"])}, build_reference
    )
    block = payload["telecasts_scheduled"]
    names = [payload["lookups"]["teams"][i]["name"] for i in block["home_team"]]
    tbd = names.index("Sched Home 103")
    assert block["kickoff"][tbd] is None
    assert block["time_slot"][tbd] is None
    assert block["kickoff"][names.index("Sched Home 102")] is not None
    # Nulls sort last within the day.
    assert names.index("Sched Home 103") > names.index("Sched Home 104")
    assert block["network"][names.index("Sched Home 104")] is None
    net_a = block["network"][names.index("Sched Home 102")]
    assert payload["lookups"]["networks"][net_a]["id"] == "net-a"


def test_scheduled_tba_kickoff_takes_aas_time_but_never_overrides_cfbd(
    small_tables: BuildTables, build_reference: Path
) -> None:
    payload = _scheduled_site(
        small_tables,
        _weeks_four_to_six(),
        {},
        build_reference,
        kickoffs={103: "2026-10-03T19:30:00-04:00", 104: "2026-10-03T21:00:00-04:00"},
    )
    block = payload["telecasts_scheduled"]
    names = [payload["lookups"]["teams"][i]["name"] for i in block["home_team"]]
    assert block["kickoff"][names.index("Sched Home 103")] == "2026-10-03T19:30:00-04:00"
    assert block["time_slot"][names.index("Sched Home 103")] == "prime"
    # CFBD already has 104's time; AA's never replaces it.
    assert block["kickoff"][names.index("Sched Home 104")] == "2026-10-03T20:00:00-04:00"
    assert names.index("Sched Home 103") < names.index("Sched Home 104")


def test_scheduled_excludes_games_already_shipped(
    small_tables: BuildTables, build_reference: Path
) -> None:
    games = _weeks_four_to_six()
    shipped = small_tables.telecasts.row(0, named=True)
    shipped_game = small_tables.games.filter(pl.col("game_id") == shipped["game_id"]).row(
        0, named=True
    )
    clash = _cfbd_game(
        999,
        4,
        _et_utc(9, 26, 15),
        home_team=shipped_game["home_team"],
        away_team=shipped_game["away_team"],
    )
    same_day = {999: {"date_et": shipped_game["date_et"]}}
    payload = _scheduled_site(small_tables, [*games, clash], {}, build_reference, same_day)
    block = payload["telecasts_scheduled"]
    names = [payload["lookups"]["teams"][i]["name"] for i in block["home_team"]]
    assert shipped_game["home_team"] not in names
    assert len(names) == 4


def test_week_label_follows_cfbd_week_not_the_calendar(
    small_tables: BuildTables, build_reference: Path
) -> None:
    # 18-13 F1: a Labor Day Monday game is CFBD week 1 but falls in week 2's Monday-to-Sunday
    # span. Every block ships the game's own label so the tab shows it under week 1.
    games = [
        _cfbd_game(101, 1, _et_utc(9, 5, 12)),
        _cfbd_game(102, 1, _et_utc(9, 7, 20)),
        _cfbd_game(103, 2, _et_utc(9, 12, 12)),
    ]
    played = _unrated_row(
        telecast_id="101-net-a",
        game_id=101,
        season=2026,
        date_et=date(2026, 9, 5),
        kickoff_et="2026-09-05T12:00:00-04:00",
    )
    payload = _scheduled_site(
        small_tables,
        games,
        {102: ("net-a", ["net-a"])},
        build_reference,
        generated_at=_et_utc(9, 7, 9),
        extra_telecasts=[played],
    )
    assert payload["freshness"]["weekend"]["label"] == "1"
    week_one = next(w for w in payload["lookups"]["weeks"] if w["label"] == "1")
    assert week_one["end"] == "2026-09-06"
    scheduled = payload["telecasts_scheduled"]
    assert scheduled["date"] == ["2026-09-07"]
    assert scheduled["week"] == ["1"]
    unrated = payload["telecasts_unrated"]
    weeks = dict(zip(unrated["season"], unrated["week"], strict=True))
    assert weeks[2026] == "1"
    assert set(payload["telecasts"]["week"]) == {None}


def test_scheduled_game_ships_its_press_room_booth(
    small_tables: BuildTables, build_reference: Path
) -> None:
    # 18-13 F7: a Monday commentators page booth reaches a game 506 has not listed yet.
    url = "https://espnpressroom.com/us/press-releases/2026/09/synthetic-commentators/"
    crew = ScheduledCrew((("mike-golic-jr", "pbp"), ("dale-harlow", "analyst")), url)
    payload = _scheduled_site(
        small_tables,
        _weeks_four_to_six(),
        {102: ("net-a", ["net-a"])},
        build_reference,
        crews={102: crew},
    )
    block = payload["telecasts_scheduled"]
    names = [payload["lookups"]["teams"][i]["name"] for i in block["home_team"]]
    k = names.index("Sched Home 102")
    people = payload["lookups"]["people"]
    assert [(people[e["person"]]["id"], e["role"], e["feed"]) for e in block["crew"][k]] == [
        ("mike-golic-jr", "pbp", "main"),
        ("dale-harlow", "analyst", "main"),
    ]
    assert block["crew_source_url"][k] == url
    assert block["crew_source_label"][k] == "ESPN Press Room"
    others = [i for i in range(len(names)) if i != k]
    assert all(block["crew"][i] == [] and block["crew_source_url"][i] is None for i in others)


def test_scheduled_game_credits_an_aa_booth_to_awful_announcing(
    small_tables: BuildTables, build_reference: Path
) -> None:
    url = "https://awfulannouncing.com/college-football/example-week-announcing-schedule.html"
    crew = ScheduledCrew(
        (("mike-golic-jr", "pbp"), ("dale-harlow", "analyst")), url, "Awful Announcing"
    )
    payload = _scheduled_site(
        small_tables,
        _weeks_four_to_six(),
        {102: ("net-a", ["net-a"])},
        build_reference,
        crews={102: crew},
    )
    block = payload["telecasts_scheduled"]
    names = [payload["lookups"]["teams"][i]["name"] for i in block["home_team"]]
    k = names.index("Sched Home 102")
    assert block["crew_source_url"][k] == url
    assert block["crew_source_label"][k] == "Awful Announcing"


def test_scheduled_empty_without_schedule_inputs(
    small_tables: BuildTables, build_reference: Path
) -> None:
    payload = _site(small_tables, build_reference)
    assert payload["telecasts_scheduled"]["date"] == []
    assert payload["freshness"]["weekend"] is None
    assert payload["lookups"]["weeks"] == []


def test_scheduled_build_is_byte_identical(
    small_tables: BuildTables, build_reference: Path
) -> None:
    first = _scheduled_site(
        small_tables, _weeks_four_to_six(), {102: ("net-a", ["net-a"])}, build_reference
    )
    second = _scheduled_site(
        small_tables, _weeks_four_to_six(), {102: ("net-a", ["net-a"])}, build_reference
    )
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)


# -- team display names (a cfbd crosswalk row renames a CFBD spelling for display) ----------


def _display_reference(tmp_path: Path, build_reference: Path, rows: str) -> Path:
    reference = tmp_path / "reference"
    shutil.copytree(build_reference, reference)
    path = reference / "team_crosswalk.csv"
    path.write_text(path.read_text(encoding="utf-8") + rows, encoding="utf-8")
    return reference


def _display_tables() -> BuildTables:
    return _build_tables(
        games_rows=[_game_row(home_team="Fixture Home", away_team="Maui's Own")],
        telecast_rows=[_telecast_row()],
        flag_rows=[],
        people_rows=_people_rows(),
        telecast_people_rows=[],
    )


def test_cfbd_crosswalk_row_sets_the_team_display_name(
    tmp_path: Path, build_reference: Path
) -> None:
    ref = _display_reference(
        tmp_path, build_reference, "cfbd,Maui's Own,Maui\u02bbs Own,200,,,display name\n"
    )
    payload = _site(_display_tables(), ref)
    names = [t["name"] for t in payload["lookups"]["teams"]]
    assert "Maui\u02bbs Own" in names
    assert "Maui's Own" not in names
    away = payload["telecasts"]["away_team"][0]
    assert names[away] == "Maui\u02bbs Own"


def test_team_without_a_cfbd_row_keeps_its_cfbd_name(build_reference: Path) -> None:
    payload = _site(_display_tables(), build_reference)
    names = [t["name"] for t in payload["lookups"]["teams"]]
    assert names == ["Fixture Home", "Maui's Own"]
