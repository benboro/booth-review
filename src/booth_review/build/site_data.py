"""site-data.json (D-13/D-14): assemble and write the Phase 4 static site's
one data file from the already-built processed tables (build.tables,
build.coverage), validated against the pydantic contract
(contract.models.validate_site_data) before it is ever written.

Only `telecasts.plotted` rows become dots on the log axis (D-10): a headline
figure resolved on the main broadcast feed. Every other main-feed game with a
game and a resolved network ships in `telecasts_unrated` (04.13 D-13) with a
build-time cause (D-10). Every field this module assembles is one of
`contract.models.SITE_DATA_FIELDS` -- pydantic's own `extra="forbid"` is the
final gate against a CFBD bulk field ever reaching this file (SITE-19);
SITE_DATA_FIELDS and UNRATED_FIELDS are the allowlists.
This module never reads the CFBD API key from the environment or `.env`: a
test sets a fake key in the environment and asserts it never appears
anywhere in the written bytes (T-03-44).

The file this module writes stays in the private vault (`processed/`) until
Phase 5 deploys it to the public site.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

import polars as pl
from pydantic import ValidationError

from booth_review.build.bowls import load_bowls
from booth_review.build.cfp_slots import CfpSlot, load_cfp_slots, open_slots
from booth_review.build.conf_logos import missing_conference_logos
from booth_review.build.crew_backup import ScheduledCrew
from booth_review.build.named_games import (
    build_franchises,
    check_game_slugs,
    resolve_rivalry_games,
)
from booth_review.build.rivalries import load_rivalries
from booth_review.build.serif_glyphs import check_serif_text, lookup_names
from booth_review.build.shipped import (
    left_out_unrated_expr,
    network_rated_counts,
    no_rating_cause,
    rarity_contradictions,
    select_plotted_shipped,
    select_unrated_shipped,
)
from booth_review.build.weekend import BOWLS_LABEL, ScheduleInputs, current_label
from booth_review.config import DataPaths
from booth_review.contract.models import (
    SCHEMA_VERSION,
    ScheduledColumns,
    SiteData,
    validate_site_data,
)
from booth_review.errors import BowlCrosswalkError, ReferenceTableError, VaultStateError
from booth_review.flags.era import load_eras
from booth_review.flags.events import load_event_flags
from booth_review.resolve.headline import is_usable_value
from booth_review.resolve.names import normalize_team
from booth_review.resolve.networks import (
    check_network_rarity,
    load_network_rarity,
    load_networks,
)
from booth_review.resolve.teams import load_team_crosswalk
from booth_review.transport.cache import atomic_write_bytes

if TYPE_CHECKING:
    from booth_review.build.coverage import CoverageReport
    from booth_review.build.tables import BuildTables

_FEED_ORDER: dict[str, int] = {"main": 0, "alt": 1, "spanish": 2}
_UNMAPPED_NETWORK_ID = "unmapped"
_MEASUREMENT_FLAG_LABEL = "Nielsen+Adobe"
_COMBINED_FLAG_LABEL = "Combined across feeds"
_POSTSEASON_TYPES = frozenset({"bowl", "playoff"})
_CFP_AT_BOWL_ROUNDS = frozenset({"quarterfinal", "semifinal"})
_NOON_HOUR = 14
_PRIME_HOUR = 18
_LATE_HOUR = 22
_LATE_NIGHT_END_HOUR = 5


def _as_int(value: object) -> int:
    return value if isinstance(value, int) else 0


def _as_str_list(value: object) -> list[str]:
    return [str(item) for item in value] if isinstance(value, list) else []


def time_slot(kickoff_et: str | None) -> Literal["noon", "afternoon", "prime", "late"] | None:
    """docs/site-data.md's time-slot boundaries, read off `kickoff_et`'s own
    ET wall-clock hour -- the string already carries the ET UTC offset, so no
    timezone conversion happens here (D-20/D-26):

    - **"late"** ("After dark") -- 00:00 up to (not including) 05:00 ET (a
      kickoff after midnight, e.g. a Hawaii home game), OR 22:00 ET or later.
    - **"noon"** -- 05:00 up to (not including) 14:00 ET.
    - **"afternoon"** -- 14:00 up to (not including) 18:00 ET.
    - **"prime"** -- 18:00 up to (not including) 22:00 ET.

    A null kickoff is a null time_slot.
    """
    if kickoff_et is None:
        return None
    hour = datetime.fromisoformat(kickoff_et).hour
    if hour < _LATE_NIGHT_END_HOUR:
        return "late"
    if hour < _NOON_HOUR:
        return "noon"
    if hour < _PRIME_HOUR:
        return "afternoon"
    if hour < _LATE_HOUR:
        return "prime"
    return "late"


def _through_week(
    telecast_ids: set[str], game_by_telecast: dict[str, tuple[str, int]]
) -> str | None:
    """ "postseason" if any telecast in `telecast_ids` belongs to a postseason
    game (postseason always follows every regular-season week); else the
    highest regular-season week among them, as a string; else None.
    """
    has_postseason = False
    max_regular_week: int | None = None
    for telecast_id in telecast_ids:
        info = game_by_telecast.get(telecast_id)
        if info is None:
            continue
        season_type, week = info
        if season_type == "postseason":
            has_postseason = True
        elif max_regular_week is None or week > max_regular_week:
            max_regular_week = week
    if has_postseason:
        return "postseason"
    if max_regular_week is not None:
        return str(max_regular_week)
    return None


def _week_numbers(schedule: ScheduleInputs) -> dict[str, int]:
    """Week label -> its number in lookups.weeks (the Bowls week follows the last one)."""
    return {str(week["label"]): int(str(week["number"])) for week in schedule.weeks}


def _scheduled_game_rows(
    tables: BuildTables,
    label: str | None,
    shipped_rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """The games.parquet rows that ship in telecasts_scheduled (Phase 18, D-14/D-23).

    FBS-involving games of the schedule's season whose week (a numbered week, or the
    Bowls week for a postseason game) is no later than the current weekend's, and that
    no shipped telecast row (rated or unrated) already covers. A game CFBD still lists
    at TBA takes the kickoff Awful Announcing lists, when it has one. Sorted for byte
    stability: date, kickoff (null last), home team, away team.
    """
    schedule = tables.schedule
    numbers = _week_numbers(schedule)
    if label is None or not schedule.labels or label not in numbers:
        return []
    last = numbers[label]
    shipped_ids = {int(r["game_id"]) for r in shipped_rows}
    shipped_keys = {(r["date_et"], r["away_team"], r["home_team"]) for r in shipped_rows}
    rows: list[dict[str, Any]] = []
    for game in tables.games.iter_rows(named=True):
        if game["season"] != schedule.season:
            continue
        if game["season_type"] not in ("regular", "postseason"):
            continue
        game_label = schedule.labels.get(int(game["game_id"]))
        if game_label not in numbers or numbers[game_label] > last:
            continue
        if int(game["game_id"]) in shipped_ids:
            continue
        if (game["date_et"], game["away_team"], game["home_team"]) in shipped_keys:
            continue
        network, outlets = schedule.networks.get(int(game["game_id"]), (None, []))
        kickoff = game["kickoff_et"] or schedule.kickoffs.get(int(game["game_id"]))
        rows.append({**game, "kickoff_et": kickoff, "network_id": network, "outlets": outlets})
    rows.sort(key=_scheduled_sort_key)
    return rows


def _cfp_slot_rows(
    tables: BuildTables,
    label: str | None,
    slots: list[CfpSlot],
) -> tuple[list[dict[str, Any]], dict[int, ScheduledCrew], int]:
    """Scheduled rows for the announced CFP games CFBD does not list yet (cfp_slots.py).

    Each open slot becomes a games.parquet-shaped row with a synthetic negative game id,
    its round and venue, and a null side for each team not yet placed (TBD on the site).
    A side already placed takes its conference from its CFBD games this season. Shipped
    only once the current weekend is the Bowls week, like every postseason game. Also
    returns each slot's booth (main feed, credited to its page) and how many slot booths
    were dropped because a person id is not in people.parquet.
    """
    schedule = tables.schedule
    numbers = _week_numbers(schedule)
    if (
        label is None
        or label not in numbers
        or BOWLS_LABEL not in numbers
        or numbers[BOWLS_LABEL] > numbers[label]
    ):
        return [], {}, 0
    season_games = tables.games.filter(pl.col("season") == schedule.season)
    side_info: dict[str, tuple[str | None, str | None]] = {}
    for game in season_games.sort("date_et").iter_rows(named=True):
        for side in ("home", "away"):
            side_info[str(game[f"{side}_team"])] = (
                game[f"{side}_conference"],
                game[f"{side}_classification"],
            )
    known_people = set(tables.people["person_id"].to_list())
    rows: list[dict[str, Any]] = []
    crews: dict[int, ScheduledCrew] = {}
    dropped_crews = 0
    for game_id, slot in open_slots(slots, schedule.season, season_games.iter_rows(named=True)):
        row: dict[str, Any] = {
            "game_id": game_id,
            "season": slot.season,
            "season_type": "postseason",
            "date_et": slot.date_et,
            "kickoff_et": slot.kickoff_et,
            "neutral_site": True,
            "venue_id": slot.venue_id,
            "game_type": "playoff",
            "playoff_round": slot.playoff_round,
            "network_id": slot.network_id,
            "outlets": list(slot.outlets),
            "week_label": BOWLS_LABEL,
            "cfp_slot": slot,
        }
        for side in ("home", "away"):
            team = getattr(slot, f"{side}_team")
            conference, classification = side_info.get(team, (None, None)) if team else (None, None)
            row[f"{side}_team"] = team
            # A placed seed takes its rank in the poll CFBD's postseason games take.
            row[f"{side}_rank"] = (
                schedule.postseason_ranks.get(normalize_team(team)) if team else None
            )
            row[f"{side}_conference"] = conference
            row[f"{side}_classification"] = classification
        rows.append(row)
        if slot.pbp_person_id is None or slot.analyst_person_id is None:
            continue
        if slot.pbp_person_id not in known_people or slot.analyst_person_id not in known_people:
            dropped_crews += 1
            continue
        crews[game_id] = ScheduledCrew(
            ((slot.pbp_person_id, "pbp"), (slot.analyst_person_id, "analyst")),
            slot.crew_source_url or "",
            slot.crew_source_label or "",
        )
    return rows, crews, dropped_crews


def _weeks_with_slots(
    schedule: ScheduleInputs, slot_rows: list[dict[str, Any]]
) -> list[dict[str, object]]:
    """lookups.weeks, with the Bowls week running to the Sunday after its last CFP slot.

    CFBD's postseason games set the Bowls week's span (weekend.week_refs); a slot CFBD
    does not list yet (the title game, weeks after the last bowl) extends it so the week
    still holds every game it ships.
    """
    weeks = [dict(week) for week in schedule.weeks]
    if not slot_rows:
        return weeks
    last = max(row["date_et"] for row in slot_rows)
    sunday = (last + timedelta(days=6 - last.weekday())).isoformat()
    for week in weeks:
        if week["label"] == BOWLS_LABEL and str(week["end"]) < sunday:
            week["end"] = sunday
    return weeks


def _scheduled_sort_key(r: dict[str, Any]) -> tuple[Any, ...]:
    return (
        r["date_et"],
        r["kickoff_et"] is None,
        r["kickoff_et"] or "",
        r["home_team"] or "",
        r["away_team"] or "",
        r["game_id"],
    )


def _build_freshness(tables: BuildTables, label: str | None = None) -> dict[str, object]:
    games = tables.games
    telecasts = tables.telecasts
    seasons = games["season"].to_list() if games.height else telecasts["season"].to_list()
    season = max(seasons) if seasons else 0

    game_type_week: dict[int, tuple[str, int]] = {
        row["game_id"]: (row["season_type"], row["week"])
        for row in games.select("game_id", "season_type", "week").iter_rows(named=True)
    }
    season_telecasts = telecasts.filter(pl.col("season") == season)
    game_by_telecast: dict[str, tuple[str, int]] = {}
    for row in season_telecasts.select("telecast_id", "game_id").iter_rows(named=True):
        info = game_type_week.get(row["game_id"])
        if info is not None:
            game_by_telecast[row["telecast_id"]] = info

    # The 506 crews stamp keys on the pre-override 506 match: a telecast 506
    # listed a main crew for. apply_crew_overrides flips crew_matched only for
    # status `patched` (506 listed no main crew) and marks exactly those
    # crew_patched, so this is that match; redundant, correction, and differs
    # overrides sit on crews 506 did list and still advance the stamp.
    # D-14 (04.19): backup crews never move the 506 stamp either; an ESPN
    # Press Room booth covers one network family, so it can't claim a week.
    # Phase 27: an AA fill (506 listed no crew) never moves it either, but a crew
    # 506 listed still counts when AA's booth replaced it (adversarial panel F4).
    crew_filter = (
        pl.col("crew_matched")
        & ~pl.col("crew_patched")
        & ~pl.col("crew_backup").fill_null(False)
        & ~pl.col("telecast_id").is_in(sorted(tables.aa_filled_ids))
    )
    crew_ids: set[str] = set(season_telecasts.filter(crew_filter)["telecast_id"].to_list())
    viewership_ids: set[str] = set(
        season_telecasts.filter(pl.col("plotted"))["telecast_id"].to_list()
    )
    numbers = _week_numbers(tables.schedule)
    if label is not None and label not in numbers:
        raise VaultStateError(f"freshness: weekend week {label!r} is not in lookups.weeks")
    return {
        "season": season,
        "crews_through_week": _through_week(crew_ids, game_by_telecast),
        "viewership_through_week": _through_week(viewership_ids, game_by_telecast),
        "weekend": (
            {
                "label": label,
                "number": numbers[label],
                **tables.schedule.stamps.get(label, {}),
            }
            if label is not None
            else None
        ),
    }


def build_site_data(
    tables: BuildTables,
    coverage: CoverageReport,
    reference_directory: Path,
    generated_at: datetime,
    *,
    counts: dict[str, int] | None = None,
    bowl_crosswalk: Literal["strict", "lenient"] = "strict",
    logo_gaps: list[tuple[str, tuple[int, ...]]] | None = None,
) -> SiteData:
    """Assemble every plotted telecast (D-10) into the D-13 columnar
    SiteData, validated by the D-14 contract (`validate_site_data`) before
    returning. Rated telecasts become dots on the log axis; every other
    main-feed game with a game and a resolved network ships in
    `telecasts_unrated` (04.13 D-13) with a build-time cause (D-10). Bowls,
    franchises, rivalries and lookups derive from both blocks (D-14).
    Never writes anything -- see `write_site_data`.

    When `counts` is given, the rivalry resolution's counts (D-13) are added
    to it for the build summary: numbers only, never a name.

    When `logo_gaps` is given, each shipped FBS conference (FBS Independents aside) with no
    logo entry in the site's conf-logos.js is appended to it with its seasons, for a build
    warning (Phase 28); the site shows such a name as text, so it never fails the build.

    `bowl_crosswalk="lenient"` (the scheduled job) lets a plotted postseason
    game with no bowls.csv row, or an at-bowl row with no franchise, build
    with a null bowl instead of aborting (D-07); both are counted. The
    "postseason game" there covers unrated games too (04.13 D-14). An at_bowl
    disagreement stays a hard error in both modes.
    """
    eras = {era.era_id: era for era in load_eras(reference_directory)}
    event_flags = {flag.flag_id: flag for flag in load_event_flags(reference_directory)}
    network_table = load_networks(reference_directory)
    network_info = network_table.networks()
    rarity = load_network_rarity(reference_directory)
    check_network_rarity(rarity, network_table)

    sort_keys = ["date_et", "kickoff_et", "telecast_id"]
    plotted, plotted_duplicates_dropped = select_plotted_shipped(tables.telecasts, sort_keys)
    unrated_frame, duplicates_dropped = select_unrated_shipped(tables.telecasts, sort_keys)
    schedule = tables.schedule
    # generated_at is the input stamp in the job (pipeline.run_build), so the weekend rolls
    # over on the first build whose inputs postdate the last game: the Sunday 18:00 full run's
    # /games refresh (D-18). No wall clock is read here.
    weekend_label = (
        current_label(schedule.games, schedule.season, generated_at) if schedule.games else None
    )
    freshness = _build_freshness(tables, weekend_label)
    games_slim = tables.games.select(
        "game_id",
        "season_type",
        "week",
        "home_team",
        "away_team",
        "neutral_site",
        "home_points",
        "away_points",
        "overtimes",
        "home_rank",
        "away_rank",
        "excitement",
        "closing_spread",
        "game_type",
        "playoff_round",
        "home_conference",
        "away_conference",
        "home_classification",
        "away_classification",
        "venue_id",
    )
    rated_rows = list(plotted.join(games_slim, on="game_id", how="left").iter_rows(named=True))
    unrated_rows = list(
        unrated_frame.join(games_slim, on="game_id", how="left").iter_rows(named=True)
    )
    shipped_rows = rated_rows + unrated_rows
    scheduled_rows = _scheduled_game_rows(tables, weekend_label, shipped_rows)
    # 2.12.0: announced CFP games CFBD does not list yet ship with TBD sides (cfp_slots.csv).
    # A malformed table fails a hand-run (strict) build; the scheduled job (lenient) counts it
    # and ships no slot, so the table can never stop the job.
    try:
        cfp_slots = load_cfp_slots(reference_directory)
        cfp_slots_invalid = 0
    except ReferenceTableError:
        if bowl_crosswalk == "strict":
            raise
        cfp_slots, cfp_slots_invalid = [], 1
    slot_rows, slot_crews, slot_crews_dropped = _cfp_slot_rows(tables, weekend_label, cfp_slots)
    scheduled_rows = sorted([*scheduled_rows, *slot_rows], key=_scheduled_sort_key)
    unusable = sum(1 for row in rated_rows if not is_usable_value(row["headline_value"]))
    if unusable:
        # Backstop for the plotted rule (CR-02): fail with a clean,
        # count-only error rather than a TypeError from round(None) or a
        # contract failure on a 0-viewer dot.
        raise VaultStateError(
            f"telecasts: {unusable} plotted row(s) without a usable headline_value"
        )
    missing_game_type = sum(1 for row in shipped_rows if row["game_type"] is None)
    if missing_game_type:
        raise VaultStateError(f"telecasts: {missing_game_type} shipped row(s) without a game_type")
    missing_fbs_conference = sum(
        1
        for row in shipped_rows
        if (row["home_classification"] == "fbs" and row["home_conference"] is None)
        or (row["away_classification"] == "fbs" and row["away_conference"] is None)
    )
    if missing_fbs_conference:
        raise VaultStateError(
            f"telecasts: {missing_fbs_conference} shipped row(s) with an FBS side but no conference"
        )
    bowl_entries = load_bowls(reference_directory)
    # A CFP slot at a bowl names its bowl in cfp_slots.csv, under its synthetic id.
    for slot_row in slot_rows:
        slot_entry = slot_row["cfp_slot"].bowl
        if slot_entry.at_bowl:
            bowl_entries[int(slot_row["game_id"])] = slot_entry
    missing_bowl = 0
    bowl_disagreements = 0
    for row in shipped_rows:
        if row["game_type"] not in _POSTSEASON_TYPES:
            continue
        entry = bowl_entries.get(int(row["game_id"]))
        if entry is None:
            missing_bowl += 1
            continue
        if row["game_type"] == "bowl":
            expects_at_bowl = True
        else:
            expects_at_bowl = row["playoff_round"] in _CFP_AT_BOWL_ROUNDS
        if entry.at_bowl != expects_at_bowl:
            bowl_disagreements += 1
    if missing_bowl and bowl_crosswalk == "strict":
        raise BowlCrosswalkError(
            f"telecasts: {missing_bowl} shipped postseason row(s) without a bowls.csv entry; "
            "see interim/review_bowls.csv"
        )
    if bowl_disagreements:
        raise VaultStateError(
            f"bowls.csv: {bowl_disagreements} row(s) disagree with the game's type (at_bowl)"
        )
    # Scheduled postseason games count too (2.11.0), so a bowl only they name has its franchise.
    season_by_game = {
        int(row["game_id"]): int(row["season"])
        for row in (*shipped_rows, *scheduled_rows)
        if row["game_type"] in _POSTSEASON_TYPES
    }
    bowls_no_franchise = 0
    if bowl_crosswalk == "lenient":
        for game_id in list(season_by_game):
            soft = bowl_entries.get(game_id)
            if (
                soft is not None
                and soft.at_bowl
                and soft.core_name is not None
                and soft.franchise is None
            ):
                del season_by_game[game_id]
                bowls_no_franchise += 1
    franchises = build_franchises(bowl_entries, season_by_game)
    franchise_slugs = sorted(franchises)
    franchise_index = {slug: i for i, slug in enumerate(franchise_slugs)}
    # Keyed by official name, core name, and franchise, so two bowls that share
    # both names but belong to different franchises stay apart (04.9 D-07).
    bowl_triples: set[tuple[str, str, str]] = set()
    # 2.11.0: a scheduled postseason game names its bowl too (This weekend's bowl tag).
    for row in (*shipped_rows, *scheduled_rows):
        if row["game_type"] not in _POSTSEASON_TYPES:
            continue
        found = bowl_entries.get(int(row["game_id"]))
        if (
            found is not None
            and found.at_bowl
            and found.official_name is not None
            and found.core_name is not None
            and found.franchise is not None
        ):
            bowl_triples.add((found.official_name, found.core_name, found.franchise))
    bowls_lookup = sorted(bowl_triples)
    bowl_index = {triple: i for i, triple in enumerate(bowls_lookup)}

    rivalries = load_rivalries(reference_directory)
    check_game_slugs(franchise_slugs, [r.rivalry_id for r in rivalries])
    rivalry_resolution = resolve_rivalry_games(tables.games, rivalries)
    tagged_ids = {
        rivalry_resolution.by_game[int(row["game_id"])]
        for row in (*shipped_rows, *scheduled_rows)
        if int(row["game_id"]) in rivalry_resolution.by_game
    }
    used_rivalries = sorted(
        (r for r in rivalries if r.rivalry_id in tagged_ids), key=lambda r: r.rivalry_id
    )
    rivalry_index = {r.rivalry_id: i for i, r in enumerate(used_rivalries)}
    # Venues: only those a shipped game used and that have coordinates. Place comes
    # only from the game's own venue id, never the home team's stadium (D-16).
    venue_rows = {
        int(vrow["venue_id"]): vrow
        for vrow in tables.venues.iter_rows(named=True)
        if vrow["lat"] is not None and vrow["lon"] is not None
    }
    used_venue_ids = sorted(
        {
            int(r["venue_id"])
            for r in (*shipped_rows, *scheduled_rows)
            if r["venue_id"] in venue_rows
        }
    )
    venue_index = {venue_id: i for i, venue_id in enumerate(used_venue_ids)}
    venues_lookup = [
        {
            "name": venue_rows[venue_id]["name"],
            "city": venue_rows[venue_id]["city"] or None,
            "state": venue_rows[venue_id]["state"] or None,
            "country": venue_rows[venue_id]["country"] or None,
            "lat": round(venue_rows[venue_id]["lat"], 4),
            "lon": round(venue_rows[venue_id]["lon"], 4),
        }
        for venue_id in used_venue_ids
    ]
    shipped_ids = {row["telecast_id"] for row in shipped_rows}
    rated_ids = {row["telecast_id"] for row in rated_rows}
    week_label_set = {str(week["label"]) for week in schedule.weeks}

    def _week_label(row: dict[str, Any]) -> str | None:
        """The game's own lookups.weeks label (18-13 F1), from its CFBD week, else None."""
        if row["season"] != schedule.season:
            return None
        label = row.get("week_label") or schedule.labels.get(int(row["game_id"]))
        return label if label in week_label_set else None

    crew_by_telecast: dict[str, list[dict[str, object]]] = {}
    for crow in tables.telecast_people.iter_rows(named=True):
        if crow["telecast_id"] not in shipped_ids:
            continue
        crew_by_telecast.setdefault(crow["telecast_id"], []).append(crow)
    for crew_rows in crew_by_telecast.values():
        crew_rows.sort(key=lambda r: (_FEED_ORDER.get(str(r["feed_type"]), 99), r["crew_position"]))

    flags_by_telecast: dict[str, list[str]] = {}
    flag_kind_by_id: dict[str, str] = {}
    for frow in tables.telecast_flags.iter_rows(named=True):
        flag_kind_by_id[frow["flag_id"]] = frow["kind"]
        if frow["telecast_id"] not in shipped_ids:
            continue
        flags_by_telecast.setdefault(frow["telecast_id"], []).append(frow["flag_id"])

    people_by_id: dict[str, dict[str, object]] = {
        prow["person_id"]: prow for prow in tables.people.iter_rows(named=True)
    }
    missing_people = {
        str(crow["person_id"])
        for crew_rows in crew_by_telecast.values()
        for crow in crew_rows
        if crow["person_id"] not in people_by_id
    }
    if missing_people:
        # Backstop for people_links' override check (CR-04): a clean,
        # count-only error instead of a raw KeyError below.
        raise VaultStateError(
            f"telecast_people: {len(missing_people)} person_id(s) missing from the people table"
        )

    # Phase 10: the booth tier of each shipped telecast, keyed by its booth.
    booth_by_telecast: dict[str, dict[str, Any]] = {
        str(brow["telecast_id"]): brow for brow in tables.booth_tiers.iter_rows(named=True)
    }
    missing_booth_people = {
        str(pid)
        for brow in booth_by_telecast.values()
        for pid in (brow["pbp_person_id"], brow["analyst_person_id"])
        if pid is not None and pid not in people_by_id
    }
    if missing_booth_people:
        raise VaultStateError(
            f"booth_tiers: {len(missing_booth_people)} person_id(s) missing from the people table"
        )
    booth_values: dict[tuple[str, int, str], tuple[Any, ...]] = {}
    booth_key_by_telecast: dict[str, tuple[str, int, str]] = {}
    conflicting_booths = 0

    # -- Pass 1: discover every referenced lookup value -------------------------------------
    team_names: set[str] = set()
    network_ids: set[str] = set()
    person_ids: set[str] = set()
    publishers: set[str] = set()
    flag_ids: set[str] = set()
    conference_is_fbs: dict[str, bool] = {}
    fbs_conference_seasons: dict[str, set[int]] = {}

    for row in shipped_rows:
        team_names.add(str(row["home_team"]))
        team_names.add(str(row["away_team"]))
        network_ids.add(
            row["network_id"] if row["network_id"] is not None else _UNMAPPED_NETWORK_ID
        )
        for outlet in row["outlets"]:
            network_ids.add(outlet)
        if row["telecast_id"] in rated_ids:
            if row["headline_publisher"]:
                publishers.add(row["headline_publisher"])
            flag_ids.update(flags_by_telecast.get(row["telecast_id"], []))
        for crow in crew_by_telecast.get(row["telecast_id"], []):
            person_ids.add(str(crow["person_id"]))
        booth_row = booth_by_telecast.get(str(row["telecast_id"]))
        if booth_row is not None:
            booth_key = (
                str(booth_row["family"]),
                int(booth_row["season"]),
                booth_row["pbp_person_id"],
            )
            booth_value = (
                booth_row["analyst_person_id"],
                booth_row["rank"],
                booth_row["tier"],
                booth_row["lead_network_id"],
            )
            if booth_values.setdefault(booth_key, booth_value) != booth_value:
                conflicting_booths += 1
            booth_key_by_telecast[str(row["telecast_id"])] = booth_key
            person_ids.add(str(booth_row["pbp_person_id"]))
            if booth_row["lead_network_id"] is not None:
                network_ids.add(str(booth_row["lead_network_id"]))
        for side in ("home", "away"):
            conf = row[f"{side}_conference"]
            if conf is None:
                continue
            is_fbs = row[f"{side}_classification"] == "fbs"
            conference_is_fbs[conf] = conference_is_fbs.get(conf, False) or is_fbs
            if is_fbs:
                fbs_conference_seasons.setdefault(conf, set()).add(int(row["season"]))

    scheduled_crews = {**schedule.crews, **slot_crews}
    for row in scheduled_rows:
        # A CFP slot's side not yet placed is null (TBD) and names no team.
        for side in ("home_team", "away_team"):
            if row[side] is not None:
                team_names.add(str(row[side]))
        sched_crew = scheduled_crews.get(int(row["game_id"]))
        if sched_crew is not None:
            person_ids.update(person_id for person_id, _ in sched_crew.entries)
        if row["network_id"] is not None:
            network_ids.add(row["network_id"])
        network_ids.update(row["outlets"])
        for side in ("home", "away"):
            conf = row[f"{side}_conference"]
            if conf is None:
                continue
            is_fbs = row[f"{side}_classification"] == "fbs"
            conference_is_fbs[conf] = conference_is_fbs.get(conf, False) or is_fbs
            if is_fbs:
                fbs_conference_seasons.setdefault(conf, set()).add(int(row["season"]))

    for crow in coverage.rows:
        network_id = crow["network_id"]
        if network_id is None:
            # Rated telecasts with no mapped network: their own coverage
            # row points at the "unmapped" lookup entry, the same one the
            # telecast columns use (WR-07).
            network_ids.add(_UNMAPPED_NETWORK_ID)
        elif network_id != "ALL":
            network_ids.add(str(network_id))

    if conflicting_booths:
        raise VaultStateError(
            f"booth_tiers: {conflicting_booths} telecast(s) disagree with their booth's values"
        )
    team_index = {name: i for i, name in enumerate(sorted(team_names))}
    network_index = {network_id: i for i, network_id in enumerate(sorted(network_ids))}
    person_index = {person_id: i for i, person_id in enumerate(sorted(person_ids))}
    used_booths = sorted(booth_values)
    booth_index = {key: i for i, key in enumerate(used_booths)}
    booths_lookup = [
        {
            "family": family,
            "season": season,
            "pbp": person_index[pbp],
            # The regular analyst ships only when a shipped crew row already names them.
            "analyst": person_index.get(str(booth_values[(family, season, pbp)][0])),
            "rank": booth_values[(family, season, pbp)][1],
            "tier": booth_values[(family, season, pbp)][2],
            "lead_network": network_index[str(booth_values[(family, season, pbp)][3])]
            if booth_values[(family, season, pbp)][3] is not None
            else None,
        }
        for family, season, pbp in used_booths
    ]
    publisher_index = {name: i for i, name in enumerate(sorted(publishers))}
    flag_index = {flag_id: i for i, flag_id in enumerate(sorted(flag_ids))}
    unmatched_rivalry_teams = sum(
        1 for r in used_rivalries if r.team_a not in team_index or r.team_b not in team_index
    )
    if unmatched_rivalry_teams:
        raise VaultStateError(
            f"rivalries.csv: {unmatched_rivalry_teams} rivalr(ies) whose team names differ "
            "from their shipped games"
        )
    rivalries_lookup = [
        {
            "slug": r.rivalry_id,
            "name": r.name,
            "article": r.article,
            "teams": sorted([team_index[r.team_a], team_index[r.team_b]]),
        }
        for r in used_rivalries
    ]
    conference_index = {name: i for i, name in enumerate(sorted(conference_is_fbs))}
    if logo_gaps is not None:
        logo_gaps.extend(missing_conference_logos(fbs_conference_seasons))

    # A `cfbd` crosswalk row renames a CFBD spelling for display only (the okina in
    # Hawai'i); the index order above stays the CFBD names' sorted order.
    display_names = {
        row.variant: row.canonical
        for row in load_team_crosswalk(reference_directory)
        if row.source == "cfbd"
    }
    teams = [{"name": display_names.get(name, name)} for name in sorted(team_names)]
    conferences = [
        {"name": name, "is_fbs": conference_is_fbs[name]} for name in sorted(conference_is_fbs)
    ]
    networks = [
        {
            "id": network_id,
            "name": network_info.get(network_id, (network_id, "other"))[0],
            "family": network_info.get(network_id, (network_id, "other"))[1],
        }
        for network_id in sorted(network_ids)
    ]
    people = [
        {
            "id": person_id,
            "name": str(people_by_id[person_id]["canonical_name"]),
            "variants": _as_str_list(people_by_id[person_id]["variants"]),
            "usual_role": people_by_id[person_id]["usual_role"],
        }
        for person_id in sorted(person_ids)
    ]
    publisher_list = sorted(publishers)

    flags: list[dict[str, object]] = []
    for flag_id in sorted(flag_ids):
        kind = flag_kind_by_id.get(flag_id, "era")
        if kind == "era":
            era = eras.get(flag_id)
            label = era.label if era is not None else flag_id
            source_url = era.source_url if era is not None else None
        elif kind == "measurement":
            label = _MEASUREMENT_FLAG_LABEL
            source_url = None
        elif kind == "combined":
            label = _COMBINED_FLAG_LABEL
            source_url = None
        else:
            event = event_flags.get(flag_id)
            label = event.label if event is not None else flag_id
            source_url = event.source_url if event is not None else None
        flags.append({"id": flag_id, "kind": kind, "label": label, "source_url": source_url})

    # -- Pass 2: build every TelecastColumns / UnratedColumns array ---------------------------
    shared_names = (
        "season",
        "date",
        "kickoff",
        "time_slot",
        "away_team",
        "home_team",
        "neutral",
        "away_points",
        "home_points",
        "overtimes",
        "away_rank",
        "home_rank",
        "network",
        "outlets",
        "s506_url",
        "crew_source_url",
        "crew_source_label",
        "excitement",
        "home_spread",
        "crew",
        "game_type",
        "playoff_round",
        "home_conference",
        "away_conference",
        "bowl",
        "rivalry",
        "place",
        "booth",
        "week",
    )
    rated_only_names = (
        "viewers",
        "measurement_type",
        "publisher",
        "source_url",
        "rr_urls",
        "figure_source",
        "flags",
        "combined_feeds",
    )
    columns: dict[str, list[object]] = {name: [] for name in (*shared_names, *rated_only_names)}
    unrated_columns: dict[str, list[object]] = {name: [] for name in (*shared_names, "cause")}

    def _append_game_fields(target: dict[str, list[object]], row: dict[str, Any]) -> None:
        kickoff_value = row["kickoff_et"]
        network_key = row["network_id"] if row["network_id"] is not None else _UNMAPPED_NETWORK_ID
        target["season"].append(int(row["season"]))
        target["date"].append(row["date_et"].isoformat())
        target["kickoff"].append(kickoff_value)
        target["time_slot"].append(time_slot(kickoff_value))
        target["away_team"].append(team_index[str(row["away_team"])])
        target["home_team"].append(team_index[str(row["home_team"])])
        target["neutral"].append(bool(row["neutral_site"]))
        target["away_points"].append(row["away_points"])
        target["home_points"].append(row["home_points"])
        target["overtimes"].append(row["overtimes"])
        target["away_rank"].append(row["away_rank"])
        target["home_rank"].append(row["home_rank"])
        target["network"].append(network_index[network_key])
        target["outlets"].append([network_index[o] for o in row["outlets"]])
        target["s506_url"].append(row["s506_url"])
        target["crew_source_url"].append(row["crew_source_url"])
        target["crew_source_label"].append(row["crew_source_label"])
        target["excitement"].append(row["excitement"])
        target["home_spread"].append(row["closing_spread"])
        target["crew"].append(
            [
                {
                    "person": person_index[str(crow["person_id"])],
                    "role": crow["role"],
                    "feed": crow["feed_type"],
                }
                for crow in crew_by_telecast.get(row["telecast_id"], [])
            ]
        )
        target["game_type"].append(row["game_type"])
        target["playoff_round"].append(row["playoff_round"])
        home_conf = row["home_conference"]
        target["home_conference"].append(
            conference_index[home_conf] if home_conf is not None else None
        )
        away_conf = row["away_conference"]
        target["away_conference"].append(
            conference_index[away_conf] if away_conf is not None else None
        )
        bowl_entry = (
            bowl_entries.get(int(row["game_id"])) if row["game_type"] in _POSTSEASON_TYPES else None
        )
        if (
            bowl_entry is not None
            and bowl_entry.official_name is not None
            and bowl_entry.core_name is not None
            and bowl_entry.franchise is not None
        ):
            target["bowl"].append(
                bowl_index[(bowl_entry.official_name, bowl_entry.core_name, bowl_entry.franchise)]
            )
        else:
            target["bowl"].append(None)
        tagged = rivalry_resolution.by_game.get(int(row["game_id"]))
        target["rivalry"].append(rivalry_index[tagged] if tagged is not None else None)
        venue_id = row["venue_id"]
        target["place"].append(venue_index.get(int(venue_id)) if venue_id is not None else None)
        booth_key = booth_key_by_telecast.get(str(row["telecast_id"]))
        target["booth"].append(booth_index[booth_key] if booth_key is not None else None)
        target["week"].append(_week_label(row))

    for row in rated_rows:
        _append_game_fields(columns, row)
        columns["viewers"].append(round(row["headline_value"]))
        columns["measurement_type"].append(row["measurement_type"])
        columns["publisher"].append(
            publisher_index[row["headline_publisher"]] if row["headline_publisher"] else None
        )
        columns["source_url"].append(row["headline_source_url"])
        if row["headline_source"] is None:
            # A plotted telecast always has a headline source; a null here is a build bug.
            raise ValueError("site data: a plotted telecast has no headline_source")
        # RR record links go with an RR figure only: a second-source headline on a
        # telecast whose RR record has no usable average (a peak only) ships none.
        is_rr = row["headline_source"] == "rr"
        columns["rr_urls"].append(list(row["rr_record_urls"]) if is_rr else [])
        columns["figure_source"].append(row["headline_source"])
        columns["flags"].append(
            [flag_index[f] for f in flags_by_telecast.get(row["telecast_id"], [])]
        )
        columns["combined_feeds"].append(row["combined_feeds"])

    for row in unrated_rows:
        _append_game_fields(unrated_columns, row)
        unrated_columns["cause"].append(
            no_rating_cause(
                season=int(row["season"]),
                season_type=str(row["season_type"]),
                week=int(row["week"]),
                network_id=str(row["network_id"]),
                rarely_rated=rarity,
                current_season=_as_int(freshness["season"]),
                viewership_through_week=freshness["viewership_through_week"],  # type: ignore[arg-type]
                rated_not_plotted=bool(row["rated"]),
            )
        )

    scheduled_columns: dict[str, list[object]] = {
        name: [] for name in ScheduledColumns.model_fields
    }
    for row in scheduled_rows:
        kickoff_value = row["kickoff_et"]
        scheduled_columns["season"].append(int(row["season"]))
        scheduled_columns["date"].append(row["date_et"].isoformat())
        scheduled_columns["kickoff"].append(kickoff_value)
        scheduled_columns["time_slot"].append(time_slot(kickoff_value))
        for side in ("away_team", "home_team"):
            scheduled_columns[side].append(
                team_index[str(row[side])] if row[side] is not None else None
            )
        scheduled_columns["neutral"].append(bool(row["neutral_site"]))
        scheduled_columns["away_rank"].append(row["away_rank"])
        scheduled_columns["home_rank"].append(row["home_rank"])
        scheduled_columns["network"].append(
            network_index[row["network_id"]] if row["network_id"] is not None else None
        )
        scheduled_columns["outlets"].append([network_index[o] for o in row["outlets"]])
        sched_crew = scheduled_crews.get(int(row["game_id"]))
        scheduled_columns["crew"].append(
            [
                {"person": person_index[person_id], "role": role, "feed": "main"}
                for person_id, role in (sched_crew.entries if sched_crew is not None else ())
            ]
        )
        scheduled_columns["crew_source_url"].append(
            sched_crew.source_url if sched_crew is not None else None
        )
        scheduled_columns["crew_source_label"].append(
            sched_crew.label if sched_crew is not None else None
        )
        for side in ("home", "away"):
            conf = row[f"{side}_conference"]
            scheduled_columns[f"{side}_conference"].append(
                conference_index[conf] if conf is not None else None
            )
        venue_id = row["venue_id"]
        scheduled_columns["place"].append(
            venue_index.get(int(venue_id)) if venue_id is not None else None
        )
        scheduled_columns["week"].append(_week_label(row))
        sched_rivalry = rivalry_resolution.by_game.get(int(row["game_id"]))
        scheduled_columns["rivalry"].append(
            rivalry_index[sched_rivalry] if sched_rivalry is not None else None
        )
        # 2.11.0: type, CFP round and bowl by the telecasts rule; a postseason game with no
        # bowls.csv row (or an unnamed one) ships a null bowl, never a build failure.
        scheduled_columns["game_type"].append(row["game_type"])
        scheduled_columns["playoff_round"].append(row["playoff_round"])
        sched_bowl = (
            bowl_entries.get(int(row["game_id"])) if row["game_type"] in _POSTSEASON_TYPES else None
        )
        scheduled_columns["bowl"].append(
            bowl_index[(sched_bowl.official_name, sched_bowl.core_name, sched_bowl.franchise)]
            if sched_bowl is not None
            and sched_bowl.at_bowl
            and sched_bowl.official_name is not None
            and sched_bowl.core_name is not None
            and sched_bowl.franchise is not None
            else None
        )

    # -- coverage: publisher_counts per (season, network), and per-season totals ------------
    publisher_counts_by_key: dict[tuple[int, str], dict[str, int]] = {}
    publisher_counts_by_season: dict[int, dict[str, int]] = {}
    for prow in coverage.publisher_rows:
        season_key = _as_int(prow["season"])
        network_key_raw = prow["network_id"]
        publisher_name = str(prow["publisher"])
        count = _as_int(prow["headline_count"])
        season_bucket = publisher_counts_by_season.setdefault(season_key, {})
        season_bucket[publisher_name] = season_bucket.get(publisher_name, 0) + count
        network_key = str(network_key_raw) if network_key_raw is not None else _UNMAPPED_NETWORK_ID
        per_network_bucket = publisher_counts_by_key.setdefault((season_key, network_key), {})
        per_network_bucket[publisher_name] = per_network_bucket.get(publisher_name, 0) + count

    coverage_rows: list[dict[str, object]] = []
    for crow in coverage.rows:
        crow_season = _as_int(crow["season"])
        network_id = crow["network_id"]
        if network_id == "ALL":
            # network=None is reserved for the season-wide "ALL" row.
            network_field: int | None = None
            pub_counts = publisher_counts_by_season.get(crow_season, {})
        else:
            network_key = str(network_id) if network_id is not None else _UNMAPPED_NETWORK_ID
            network_field = network_index[network_key]
            pub_counts = publisher_counts_by_key.get((crow_season, network_key), {})

        rated_telecasts = _as_int(crow["rated_telecasts"])
        coverage_rows.append(
            {
                "season": crow_season,
                "network": network_field,
                "rated_telecasts": rated_telecasts,
                "matched_game": rated_telecasts,
                "matched_crew": _as_int(crow["matched_crew"]),
                "matched_crew_patched": _as_int(crow["crew_patched"]),
                "matched_crew_backup": _as_int(crow["crew_backup"]),
                "matched_crew_aa": _as_int(crow["crew_aa"]),
                "match_rate": crow["match_rate"],
                "headline_present": _as_int(crow["headline_present"]),
                "excitement_present": _as_int(crow["excitement_present"]),
                "spread_present": _as_int(crow["spread_present"]),
                "duplicate_merges": _as_int(crow["duplicate_merges"]),
                "combined_figures": _as_int(crow["combined_figures"]),
                "publisher_counts": pub_counts,
            }
        )

    payload = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": generated_at.isoformat(),
        "freshness": freshness,
        "lookups": {
            "teams": teams,
            "networks": networks,
            "people": people,
            "publishers": publisher_list,
            "flags": flags,
            "conferences": conferences,
            "bowls": [
                {"name": n, "core": c, "franchise": franchise_index[f]} for n, c, f in bowls_lookup
            ],
            "bowl_franchises": [
                {
                    "slug": slug,
                    "name": franchises[slug].name,
                    "former": list(franchises[slug].former),
                }
                for slug in franchise_slugs
            ],
            "rivalries": rivalries_lookup,
            "venues": venues_lookup,
            "booths": booths_lookup,
            "weeks": _weeks_with_slots(schedule, slot_rows),
        },
        "telecasts": columns,
        "telecasts_unrated": unrated_columns,
        "telecasts_scheduled": scheduled_columns,
        "coverage": coverage_rows,
    }
    if counts is not None:
        counts["bowls_no_franchise"] = bowls_no_franchise
        counts["rivalry_games_tagged"] = len(rivalry_resolution.by_game)
        counts["rivalry_telecasts_tagged"] = sum(
            1 for v in (*columns["rivalry"], *unrated_columns["rivalry"]) if v is not None
        )
        counts["unrated_shipped"] = len(unrated_rows)
        counts["scheduled_games"] = len(scheduled_rows)
        counts["cfp_slots_shipped"] = len(slot_rows)
        counts["cfp_slot_crews_dropped"] = slot_crews_dropped
        counts["cfp_slots_invalid"] = cfp_slots_invalid
        counts["scheduled_network_unmapped"] = schedule.network_unmapped
        counts["unrated_left_out"] = tables.telecasts.filter(left_out_unrated_expr()).height
        counts["unrated_duplicates_dropped"] = duplicates_dropped
        counts["plotted_duplicates_dropped"] = plotted_duplicates_dropped
        flagged_rated, unflagged_unrated = rarity_contradictions(
            network_rated_counts(tables.telecasts), rarity
        )
        counts["rarely_rated_but_mostly_rated"] = flagged_rated
        counts["not_rarely_rated_but_mostly_unrated"] = unflagged_unrated
        counts["rivalry_title_games_excluded"] = rivalry_resolution.title_games_excluded
        counts["rivalry_rematches_demoted"] = rivalry_resolution.rematches_demoted
        place_values = [*columns["place"], *unrated_columns["place"]]
        counts["venue_games_no_id"] = sum(1 for r in shipped_rows if r["venue_id"] is None)
        counts["venue_games_unlocated"] = sum(
            1
            for r, v in zip(shipped_rows, place_values, strict=True)
            if r["venue_id"] is not None and v is None
        )
        counts["venues_shipped"] = len(venues_lookup)
        counts["venues_abroad"] = sum(
            1 for v in venues_lookup if v["country"] is not None and v["country"] != "US"
        )
        placed_states = [venues_lookup[int(v)]["state"] for v in place_values if isinstance(v, int)]
        counts["venue_games_alaska"] = placed_states.count("AK")
        counts["venue_games_hawaii"] = placed_states.count("HI")
    try:
        return validate_site_data(payload)
    except ValidationError as exc:
        raise VaultStateError(_contract_error_summary(exc)) from None


_MAX_REPORTED_ERRORS = 5


def _contract_error_summary(exc: ValidationError) -> str:
    """A contract failure described by field location and error type only.

    pydantic's own messages can embed the offending cell (`input_value=...`),
    which may be a vault value, so only `loc` and `type` are kept -- plus the
    message of a `value_error`, which is always one of the contract's own
    model_validator messages (column and position only, T-03-04). The
    exception is re-raised `from None` so the original error (and its
    input) never reaches a traceback.
    """
    errors = exc.errors(include_input=False, include_url=False, include_context=False)
    parts: list[str] = []
    for error in errors[:_MAX_REPORTED_ERRORS]:
        loc = ".".join(str(part) for part in error["loc"]) or "<root>"
        detail = error["type"]
        if error["type"] == "value_error":
            detail = f"{detail}: {error['msg']}"
        parts.append(f"{loc} ({detail})")
    more = len(errors) - _MAX_REPORTED_ERRORS
    suffix = f"; {more} more" if more > 0 else ""
    return f"site data failed the contract: {len(errors)} error(s): {'; '.join(parts)}{suffix}"


def check_site_serif(site: SiteData) -> None:
    """Raise SiteBuildError when a lookup name uses a character the serif subset lacks."""
    lookups = site.lookups
    for lookup, rows in (
        ("teams", lookups.teams),
        ("conferences", lookups.conferences),
        ("bowls", lookups.bowls),
        ("bowl_franchises", lookups.bowl_franchises),
        ("rivalries", lookups.rivalries),
        ("venues", lookups.venues),
        ("people", lookups.people),
    ):
        check_serif_text(lookup_names(rows, "name"), where=f"site-data.json lookups.{lookup}")


def write_site_data(paths: DataPaths, site: SiteData) -> list[str]:
    """Write `processed/site-data.json`: compact JSON (",", ":" separators,
    sorted keys), atomically. Returns its vault-relative path.
    """
    check_site_serif(site)
    payload = site.model_dump(mode="json")
    body = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    atomic_write_bytes(paths.processed / "site-data.json", body)
    return ["processed/site-data.json"]
