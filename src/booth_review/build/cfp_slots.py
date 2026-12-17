"""Public CFP slot table: playoff games announced before CFBD lists them.

data/reference/cfp_slots.csv holds one hand-confirmed row per CFP game whose date,
kickoff, network and site are public before its teams are set (the quarterfinals,
semifinals and title game once the bracket is out). CFBD lists such a game only when
its teams are known, so until then the game has no CFBD id and nothing else in the
build can show it. Each row ships on This weekend as a scheduled row with TBD sides
(user 2026-12-17: every CFP game is on the timeline, opponents known or not) until
CFBD lists a playoff game of the same season and round at the same venue; from then on
CFBD's game ships instead and the slot is dropped.

Facts only, each with its public page: `source_url` for the schedule (date, kickoff,
network, a seed already placed), `crew_source_url` for the booth. Errors cite the
file and line, never a name.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, time
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from booth_review.build.bowls import BowlEntry
from booth_review.contract.models import crew_source_label_problem, crew_source_url_problem
from booth_review.errors import ReferenceTableError
from booth_review.reference import SLUG_PATTERN, read_reference_csv_numbered

CFP_SLOT_COLUMNS = (
    "season",
    "slot",
    "playoff_round",
    "date_et",
    "kickoff_et",
    "network_id",
    "outlets",
    "cfbd_venue_id",
    "official_name",
    "core_name",
    "franchise",
    "home_team",
    "away_team",
    "pbp_person_id",
    "analyst_person_id",
    "crew_source_url",
    "crew_source_label",
    "source_url",
)

# The first round is played on campus before any slot is needed; CFBD lists it with its teams.
SLOT_ROUNDS = frozenset({"quarterfinal", "semifinal", "championship"})
# Rounds played at a bowl (the bowl names are required there and barred elsewhere).
AT_BOWL_ROUNDS = frozenset({"quarterfinal", "semifinal"})

EASTERN = ZoneInfo("America/New_York")

# Slot rows take ids below zero in the build, never a CFBD id (all positive).
_SLOT_ID_BASE = -1


@dataclass(frozen=True)
class CfpSlot:
    """One announced CFP game with no CFBD id yet."""

    season: int
    slot: str
    playoff_round: str
    date_et: date
    kickoff_et: str  # ET ISO datetime, as games.parquet writes kickoff_et
    network_id: str
    outlets: tuple[str, ...]
    venue_id: int
    bowl: BowlEntry
    home_team: str | None
    away_team: str | None
    pbp_person_id: str | None
    analyst_person_id: str | None
    crew_source_url: str | None
    crew_source_label: str | None
    source_url: str


def load_cfp_slots(reference_dir: Path) -> list[CfpSlot]:
    """Read cfp_slots.csv (not required) in file order."""
    path = reference_dir / "cfp_slots.csv"
    raw_rows = read_reference_csv_numbered(path, CFP_SLOT_COLUMNS, required=False)

    def fail(line_no: int, what: str) -> ReferenceTableError:
        return ReferenceTableError(f"{path.name}: line {line_no}: {what}")

    slots: list[CfpSlot] = []
    seen: set[tuple[int, str]] = set()
    for line_no, raw in raw_rows:
        try:
            season = int(raw["season"])
            venue_id = int(raw["cfbd_venue_id"])
        except ValueError:
            raise fail(line_no, "season and cfbd_venue_id must be integers") from None
        slot = raw["slot"]
        if not SLUG_PATTERN.fullmatch(slot):
            raise fail(line_no, "slot must be lowercase ASCII words joined by single hyphens")
        if (season, slot) in seen:
            raise fail(line_no, f"duplicate slot for season {season}")
        seen.add((season, slot))
        playoff_round = raw["playoff_round"]
        if playoff_round not in SLOT_ROUNDS:
            raise fail(line_no, f"playoff_round must be one of {sorted(SLOT_ROUNDS)}")
        try:
            day = date.fromisoformat(raw["date_et"])
            clock = time.fromisoformat(raw["kickoff_et"])
        except ValueError:
            raise fail(line_no, "date_et must be YYYY-MM-DD and kickoff_et HH:MM") from None
        kickoff = datetime.combine(day, clock, tzinfo=EASTERN).isoformat()
        network_id = raw["network_id"]
        outlets = tuple(o for o in raw["outlets"].split("|") if o)
        if not network_id or network_id not in outlets:
            raise fail(line_no, "network_id must be set and listed in outlets")

        official = raw["official_name"] or None
        core = raw["core_name"] or None
        franchise = raw["franchise"] or None
        at_bowl = playoff_round in AT_BOWL_ROUNDS
        if at_bowl and (official is None or core is None or franchise is None):
            raise fail(line_no, "a quarterfinal or semifinal needs its bowl names and franchise")
        if not at_bowl and (official or core or franchise):
            raise fail(line_no, "bowl names must be empty for the championship")
        if core is not None and official is not None and core not in official:
            raise fail(line_no, "core_name is not part of official_name")
        if franchise is not None and not SLUG_PATTERN.fullmatch(franchise):
            raise fail(line_no, "franchise must be lowercase ASCII words joined by single hyphens")

        pbp = raw["pbp_person_id"] or None
        analyst = raw["analyst_person_id"] or None
        crew_url = raw["crew_source_url"] or None
        crew_label = raw["crew_source_label"] or None
        if (pbp is None) != (analyst is None):
            raise fail(line_no, "pbp_person_id and analyst_person_id must be set together")
        if (pbp is None) != (crew_url is None) or (pbp is None) != (crew_label is None):
            raise fail(
                line_no, "a crew needs its crew_source_url and crew_source_label, and only a crew"
            )
        if crew_label is not None:
            label_problem = crew_source_label_problem(crew_label)
            if label_problem is not None:
                raise fail(line_no, f"crew_source_label {label_problem}")
        source_url = raw["source_url"]
        if not source_url.startswith("https://"):
            raise fail(line_no, "source_url must be an https link")
        if crew_url is not None:
            problem = crew_source_url_problem(crew_url)
            if problem is not None:
                raise fail(line_no, f"crew_source_url {problem}")

        slots.append(
            CfpSlot(
                season=season,
                slot=slot,
                playoff_round=playoff_round,
                date_et=day,
                kickoff_et=kickoff,
                network_id=network_id,
                outlets=outlets,
                venue_id=venue_id,
                bowl=BowlEntry(official, core, at_bowl, franchise),
                home_team=raw["home_team"] or None,
                away_team=raw["away_team"] or None,
                pbp_person_id=pbp,
                analyst_person_id=analyst,
                crew_source_url=crew_url,
                crew_source_label=crew_label,
                source_url=source_url,
            )
        )
    return slots


def open_slots(
    slots: Iterable[CfpSlot], season: int, listed: Iterable[Mapping[str, Any]]
) -> list[tuple[int, CfpSlot]]:
    """The season's slots CFBD has not listed yet, each with its synthetic game id.

    A slot is listed once any playoff game row of the same season and round has the
    slot's venue: CFBD's game then ships, and the slot never doubles it. Ids count down
    from -1 in file order, so they are stable for one file.
    """
    taken = {
        (int(row["season"]), str(row["playoff_round"]), int(row["venue_id"]))
        for row in listed
        if row["game_type"] == "playoff"
        and row["playoff_round"] is not None
        and row["venue_id"] is not None
    }
    out: list[tuple[int, CfpSlot]] = []
    for k, slot in enumerate(slots):
        if slot.season != season:
            continue
        if (slot.season, slot.playoff_round, slot.venue_id) in taken:
            continue
        out.append((_SLOT_ID_BASE - k, slot))
    return out
