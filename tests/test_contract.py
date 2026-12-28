"""Tests for the site-data contract (D-13/D-14): fixture validation, broken
variants, and schema drift.

The fixture at tests/fixtures/contract/site-data.fixture.json is fully
synthetic: invented teams, people, networks, and publishers, and
example.com source URLs only -- never a real announcer or team name.
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from booth_review.build import crew_overrides
from booth_review.contract.models import (
    CREW_SOURCE_LABEL_MAX_LEN,
    SITE_DATA_FIELDS,
    UNRATED_FIELDS,
    TelecastColumns,
    UnratedColumns,
    crew_source_label_problem,
    validate_site_data,
)
from booth_review.contract.schema import SCHEMA_PATH, render_schema

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "contract" / "site-data.fixture.json"


def _load_fixture() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(FIXTURE_PATH.read_text())
    return data


def test_fixture_validates() -> None:
    data = _load_fixture()
    site_data = validate_site_data(data)
    n = len(site_data.telecasts.season)
    for name in TelecastColumns.model_fields:
        assert len(getattr(site_data.telecasts, name)) == n, name


def test_fixture_has_a_late_time_slot() -> None:
    data = _load_fixture()
    assert "late" in data["telecasts"]["time_slot"]


def test_fixture_has_a_named_bowl() -> None:
    data = _load_fixture()
    assert any(b is not None for b in data["telecasts"]["bowl"])
    assert data["lookups"]["bowls"]


def test_bowl_error_never_echoes_the_name() -> None:
    data = _bowl_core_not_in_name(copy.deepcopy(_load_fixture()))
    name = data["lookups"]["bowls"][0]["name"]
    with pytest.raises(ValidationError) as exc:
        validate_site_data(data)
    assert name not in str(exc.value)


def _add_unknown_top_level_key(data: dict[str, Any]) -> dict[str, Any]:
    data["unexpected_top_level_field"] = "nope"
    return data


def _add_unknown_telecast_column(data: dict[str, Any]) -> dict[str, Any]:
    n = len(data["telecasts"]["season"])
    data["telecasts"]["venue"] = ["Example Field"] * n
    return data


def _drop_element_from_viewers(data: dict[str, Any]) -> dict[str, Any]:
    data["telecasts"]["viewers"] = data["telecasts"]["viewers"][:-1]
    return data


def _out_of_range_network_index(data: dict[str, Any]) -> dict[str, Any]:
    data["telecasts"]["network"][0] = len(data["lookups"]["networks"])
    return data


def _out_of_range_crew_person_index(data: dict[str, Any]) -> dict[str, Any]:
    data["telecasts"]["crew"][0][0]["person"] = len(data["lookups"]["people"])
    return data


def _zero_viewers(data: dict[str, Any]) -> dict[str, Any]:
    data["telecasts"]["viewers"][0] = 0
    return data


def _excitement_as_string(data: dict[str, Any]) -> dict[str, Any]:
    data["telecasts"]["excitement"][0] = "7.1"
    return data


def _wrong_schema_version(data: dict[str, Any]) -> dict[str, Any]:
    data["schema_version"] = "0.9.0"
    return data


def _combined_feeds_below_two(data: dict[str, Any]) -> dict[str, Any]:
    # Any index works; the model_validator flags a non-null value below 2
    # regardless of whether that index previously held combined_feeds data.
    data["telecasts"]["combined_feeds"][0] = 1
    return data


def _empty_rr_urls(data: dict[str, Any]) -> dict[str, Any]:
    data["telecasts"]["rr_urls"][0] = []
    return data


def _out_of_range_home_conference_index(data: dict[str, Any]) -> dict[str, Any]:
    data["telecasts"]["home_conference"][0] = len(data["lookups"]["conferences"])
    return data


def _out_of_range_away_conference_index(data: dict[str, Any]) -> dict[str, Any]:
    data["telecasts"]["away_conference"][0] = len(data["lookups"]["conferences"])
    return data


def _game_type_championship_not_in_enum(data: dict[str, Any]) -> dict[str, Any]:
    data["telecasts"]["game_type"][0] = "championship"
    return data


def _playoff_round_on_non_playoff_game(data: dict[str, Any]) -> dict[str, Any]:
    # index 0 is game_type "regular" in the fixture.
    data["telecasts"]["playoff_round"][0] = "semifinal"
    return data


def _conference_entry_with_extra_key(data: dict[str, Any]) -> dict[str, Any]:
    data["lookups"]["conferences"][0]["region"] = "Midwest"
    return data


def _schema_version_1_0_0(data: dict[str, Any]) -> dict[str, Any]:
    data["schema_version"] = "1.0.0"
    return data


def _schema_version_1_1_0(data: dict[str, Any]) -> dict[str, Any]:
    data["schema_version"] = "1.1.0"
    return data


def _schema_version_1_2_0(data: dict[str, Any]) -> dict[str, Any]:
    data["schema_version"] = "1.2.0"
    return data


def _schema_version_1_3_0(data: dict[str, Any]) -> dict[str, Any]:
    data["schema_version"] = "1.3.0"
    return data


def _schema_version_1_5_0(data: dict[str, Any]) -> dict[str, Any]:
    data["schema_version"] = "1.5.0"
    return data


def _legacy_pregame_column(data: dict[str, Any]) -> dict[str, Any]:
    data["telecasts"]["pregame"] = [None] * len(data["telecasts"]["season"])
    return data


def _legacy_pregame_present(data: dict[str, Any]) -> dict[str, Any]:
    data["coverage"][0]["pregame_present"] = data["coverage"][0].pop("spread_present")
    return data


def _drop_home_spread_column(data: dict[str, Any]) -> dict[str, Any]:
    del data["telecasts"]["home_spread"]
    return data


def _crew_source_label_missing(data: dict[str, Any]) -> dict[str, Any]:
    data["telecasts"]["crew_source_label"][3] = None
    return data


def _crew_source_url_missing(data: dict[str, Any]) -> dict[str, Any]:
    data["telecasts"]["crew_source_url"][3] = None
    return data


def _crew_source_url_javascript(data: dict[str, Any]) -> dict[str, Any]:
    data["telecasts"]["crew_source_url"][3] = "javascript:alert(1)"
    return data


def _crew_source_url_ftp(data: dict[str, Any]) -> dict[str, Any]:
    data["telecasts"]["crew_source_url"][3] = "ftp://x"
    return data


def _crew_source_url_no_host(data: dict[str, Any]) -> dict[str, Any]:
    data["telecasts"]["crew_source_url"][3] = "https://"
    return data


def _crew_source_url_506(data: dict[str, Any]) -> dict[str, Any]:
    data["telecasts"]["crew_source_url"][3] = "https://506sports.com/wiki/2024_week_1"
    return data


def _crew_source_url_506_subdomain(data: dict[str, Any]) -> dict[str, Any]:
    data["telecasts"]["crew_source_url"][3] = "http://WWW.506Sports.com/x"
    return data


def _crew_source_label_empty(data: dict[str, Any]) -> dict[str, Any]:
    data["telecasts"]["crew_source_label"][3] = ""
    return data


def _crew_source_label_markup(data: dict[str, Any]) -> dict[str, Any]:
    data["telecasts"]["crew_source_label"][3] = "<b>PR</b>"
    return data


def _crew_source_label_too_long(data: dict[str, Any]) -> dict[str, Any]:
    data["telecasts"]["crew_source_label"][3] = "P" * 61
    return data


def _crew_source_without_crew(data: dict[str, Any]) -> dict[str, Any]:
    data["telecasts"]["crew"][3] = []
    return data


def _crew_source_with_alt_crew_only(data: dict[str, Any]) -> dict[str, Any]:
    data["telecasts"]["crew"][3] = [{"person": 6, "role": "analyst", "feed": "alt"}]
    return data


def _matched_crew_patched_exceeds(data: dict[str, Any]) -> dict[str, Any]:
    row = data["coverage"][0]
    row["matched_crew_patched"] = row["matched_crew"] + 1
    return data


def _matched_crew_backup_negative(data: dict[str, Any]) -> dict[str, Any]:
    data["coverage"][0]["matched_crew_backup"] = -1
    return data


def _matched_crew_backup_with_patched_exceeds(data: dict[str, Any]) -> dict[str, Any]:
    # Each alone fits; together the hand-confirmed and backup crews exceed matched_crew.
    row = data["coverage"][0]
    row["matched_crew_patched"] = row["matched_crew"]
    row["matched_crew_backup"] = 1
    return data


def _missing_matched_crew_backup(data: dict[str, Any]) -> dict[str, Any]:
    del data["coverage"][0]["matched_crew_backup"]
    return data


# Phase 27 review WR-05 (contract 2.8.0): coverage matched_crew_aa.
def _matched_crew_aa_negative(data: dict[str, Any]) -> dict[str, Any]:
    data["coverage"][0]["matched_crew_aa"] = -1
    return data


def _matched_crew_aa_with_others_exceeds(data: dict[str, Any]) -> dict[str, Any]:
    # Each alone fits; with the hand-confirmed crews the AA crews exceed matched_crew.
    row = data["coverage"][0]
    row["matched_crew_patched"] = row["matched_crew"]
    row["matched_crew_backup"] = 0
    row["matched_crew_aa"] = 1
    return data


def _missing_matched_crew_aa(data: dict[str, Any]) -> dict[str, Any]:
    del data["coverage"][0]["matched_crew_aa"]
    return data


def _missing_crew_source_url_column(data: dict[str, Any]) -> dict[str, Any]:
    del data["telecasts"]["crew_source_url"]
    return data


def _missing_matched_crew_patched(data: dict[str, Any]) -> dict[str, Any]:
    del data["coverage"][0]["matched_crew_patched"]
    return data


def _bowl_index_out_of_range(data: dict[str, Any]) -> dict[str, Any]:
    data["telecasts"]["bowl"][7] = len(data["lookups"]["bowls"])
    return data


def _bowl_core_not_in_name(data: dict[str, Any]) -> dict[str, Any]:
    data["lookups"]["bowls"][0]["core"] = "Zzz Unrelated"
    return data


def _bowl_on_regular_game(data: dict[str, Any]) -> dict[str, Any]:
    # index 0 is game_type "regular" in the fixture.
    data["telecasts"]["bowl"][0] = 0
    return data


def _bowl_empty_core(data: dict[str, Any]) -> dict[str, Any]:
    data["lookups"]["bowls"][0]["core"] = ""
    return data


def _time_slot_evening_not_in_enum(data: dict[str, Any]) -> dict[str, Any]:
    data["telecasts"]["time_slot"][0] = "evening"
    return data


def _schema_version_2_0_0(data: dict[str, Any]) -> dict[str, Any]:
    data["schema_version"] = "2.0.0"
    return data


def _missing_rivalry_column(data: dict[str, Any]) -> dict[str, Any]:
    del data["telecasts"]["rivalry"]
    return data


def _missing_bowl_franchises(data: dict[str, Any]) -> dict[str, Any]:
    del data["lookups"]["bowl_franchises"]
    return data


def _missing_rivalries(data: dict[str, Any]) -> dict[str, Any]:
    del data["lookups"]["rivalries"]
    return data


def _bowl_without_franchise(data: dict[str, Any]) -> dict[str, Any]:
    del data["lookups"]["bowls"][0]["franchise"]
    return data


def _bowl_franchise_out_of_range(data: dict[str, Any]) -> dict[str, Any]:
    data["lookups"]["bowls"][0]["franchise"] = 9
    return data


def _bowl_core_not_franchise_name(data: dict[str, Any]) -> dict[str, Any]:
    # "Harbor" is still a substring of the official name.
    data["lookups"]["bowls"][0]["core"] = "Harbor"
    return data


def _unreferenced_franchise(data: dict[str, Any]) -> dict[str, Any]:
    data["lookups"]["bowl_franchises"].append({"slug": "extra-bowl", "name": "Extra", "former": []})
    return data


def _franchise_slug_not_kebab(data: dict[str, Any]) -> dict[str, Any]:
    data["lookups"]["bowl_franchises"][0]["slug"] = "Harbor Bowl"
    return data


def _slug_collision(data: dict[str, Any]) -> dict[str, Any]:
    data["lookups"]["rivalries"][0]["slug"] = data["lookups"]["bowl_franchises"][0]["slug"]
    return data


def _reserved_cfp_slug(data: dict[str, Any]) -> dict[str, Any]:
    data["lookups"]["rivalries"][0]["slug"] = "cfp-semifinal"
    return data


def _former_contains_name(data: dict[str, Any]) -> dict[str, Any]:
    franchise = data["lookups"]["bowl_franchises"][0]
    franchise["former"].append(franchise["name"])
    return data


def _rivalry_teams_equal(data: dict[str, Any]) -> dict[str, Any]:
    data["lookups"]["rivalries"][1]["teams"] = [1, 1]
    return data


def _rivalry_team_out_of_range(data: dict[str, Any]) -> dict[str, Any]:
    data["lookups"]["rivalries"][1]["teams"] = [0, 99]
    return data


def _rivalry_teams_not_ascending(data: dict[str, Any]) -> dict[str, Any]:
    data["lookups"]["rivalries"][1]["teams"] = [1, 0]
    return data


def _rivalry_on_playoff(data: dict[str, Any]) -> dict[str, Any]:
    data["telecasts"]["rivalry"][5] = 0
    return data


def _rivalry_teams_mismatch(data: dict[str, Any]) -> dict[str, Any]:
    data["telecasts"]["rivalry"][1] = 1
    return data


def _rivalry_index_out_of_range(data: dict[str, Any]) -> dict[str, Any]:
    data["telecasts"]["rivalry"][0] = 7
    return data


def _unreferenced_rivalry(data: dict[str, Any]) -> dict[str, Any]:
    data["telecasts"]["rivalry"][11] = None
    data["telecasts_unrated"]["rivalry"][2] = None  # the unrated bridge-game meeting counts too
    return data


def _place_out_of_range(data: dict[str, Any]) -> dict[str, Any]:
    data["telecasts"]["place"][0] = 9
    return data


def _unrated_place_out_of_range(data: dict[str, Any]) -> dict[str, Any]:
    data["telecasts_unrated"]["place"][0] = 9
    return data


def _unreferenced_venue(data: dict[str, Any]) -> dict[str, Any]:
    # Venue 6 is used by rated 7 and rated 11 only.
    data["telecasts"]["place"] = [None if p == 6 else p for p in data["telecasts"]["place"]]
    data["telecasts_unrated"]["place"] = [
        None if p == 6 else p for p in data["telecasts_unrated"]["place"]
    ]
    return data


def _venue_latitude_out_of_range(data: dict[str, Any]) -> dict[str, Any]:
    data["lookups"]["venues"][0]["lat"] = 91
    return data


def _venue_longitude_out_of_range(data: dict[str, Any]) -> dict[str, Any]:
    data["lookups"]["venues"][0]["lon"] = -181
    return data


def _venue_extra_key(data: dict[str, Any]) -> dict[str, Any]:
    data["lookups"]["venues"][0]["capacity"] = 80000
    return data


def _venue_string_latitude(data: dict[str, Any]) -> dict[str, Any]:
    data["lookups"]["venues"][0]["lat"] = "40.8"
    return data


def _rivalry_article_missing(data: dict[str, Any]) -> dict[str, Any]:
    del data["lookups"]["rivalries"][1]["article"]
    return data


def _rivalry_article_capitalized(data: dict[str, Any]) -> dict[str, Any]:
    data["lookups"]["rivalries"][1]["article"] = "The"
    return data


def _rivalry_article_empty_string(data: dict[str, Any]) -> dict[str, Any]:
    data["lookups"]["rivalries"][1]["article"] = ""
    return data


def _rivalry_article_before_the_name(data: dict[str, Any]) -> dict[str, Any]:
    data["lookups"]["rivalries"][0]["article"] = "the"
    return data


def _duplicate_rivalry_name(data: dict[str, Any]) -> dict[str, Any]:
    data["lookups"]["rivalries"][1]["name"] = "the bridge GAME"
    return data


def _rivalry_name_matches_franchise(data: dict[str, Any]) -> dict[str, Any]:
    data["lookups"]["rivalries"][1]["name"] = "Summit Bowl"
    return data


def _duplicate_franchise_name(data: dict[str, Any]) -> dict[str, Any]:
    # Both franchises labeled "Summit Bowl"; each bowl's core is still one of
    # its franchise's names, so only the distinct-name check can catch it.
    harbor = data["lookups"]["bowl_franchises"][0]
    harbor["name"] = "Summit Bowl"
    harbor["former"] = ["Bayside Bowl", "Harbor Bowl"]
    data["lookups"]["bowls"][0]["core"] = "Summit Bowl"
    data["lookups"]["bowls"][0]["name"] = "Acme Summit Bowl"
    return data


def _franchise_name_not_a_core(data: dict[str, Any]) -> dict[str, Any]:
    harbor = data["lookups"]["bowl_franchises"][0]
    harbor["name"] = "Newer Bowl"
    harbor["former"] = ["Bayside Bowl", "Harbor Bowl"]
    return data


_BROKEN_VARIANTS = [
    pytest.param(_add_unknown_top_level_key, id="unknown-top-level-key"),
    pytest.param(_add_unknown_telecast_column, id="unknown-telecast-column"),
    pytest.param(_drop_element_from_viewers, id="misaligned-viewers-length"),
    pytest.param(_out_of_range_network_index, id="out-of-range-network-index"),
    pytest.param(_out_of_range_crew_person_index, id="out-of-range-crew-person-index"),
    pytest.param(_zero_viewers, id="zero-viewers"),
    pytest.param(_excitement_as_string, id="excitement-as-string"),
    pytest.param(_wrong_schema_version, id="wrong-schema-version"),
    pytest.param(_combined_feeds_below_two, id="combined-feeds-below-two"),
    pytest.param(_empty_rr_urls, id="empty-rr-urls"),
    pytest.param(_out_of_range_home_conference_index, id="out-of-range-home-conference-index"),
    pytest.param(_out_of_range_away_conference_index, id="out-of-range-away-conference-index"),
    pytest.param(_game_type_championship_not_in_enum, id="game-type-championship-not-in-enum"),
    pytest.param(_playoff_round_on_non_playoff_game, id="playoff-round-on-non-playoff-game"),
    pytest.param(_conference_entry_with_extra_key, id="conference-entry-with-extra-key"),
    pytest.param(_schema_version_1_0_0, id="schema-version-1-0-0"),
    pytest.param(_schema_version_1_1_0, id="schema-version-1-1-0"),
    pytest.param(_time_slot_evening_not_in_enum, id="time-slot-evening-not-in-enum"),
    pytest.param(_schema_version_1_2_0, id="schema-version-1-2-0"),
    pytest.param(_schema_version_1_3_0, id="schema-version-1-3-0"),
    pytest.param(_schema_version_1_5_0, id="schema-version-1-5-0"),
    pytest.param(_legacy_pregame_column, id="legacy-pregame-column"),
    pytest.param(_legacy_pregame_present, id="legacy-pregame-present"),
    pytest.param(_drop_home_spread_column, id="missing-home-spread"),
    pytest.param(_crew_source_label_missing, id="crew-source-label-missing"),
    pytest.param(_crew_source_url_missing, id="crew-source-url-missing"),
    pytest.param(_crew_source_url_javascript, id="crew-source-url-javascript"),
    pytest.param(_crew_source_url_ftp, id="crew-source-url-ftp"),
    pytest.param(_crew_source_url_no_host, id="crew-source-url-no-host"),
    pytest.param(_crew_source_url_506, id="crew-source-url-506"),
    pytest.param(_crew_source_url_506_subdomain, id="crew-source-url-506-subdomain"),
    pytest.param(_crew_source_label_empty, id="crew-source-label-empty"),
    pytest.param(_crew_source_label_markup, id="crew-source-label-markup"),
    pytest.param(_crew_source_label_too_long, id="crew-source-label-too-long"),
    pytest.param(_crew_source_without_crew, id="crew-source-without-crew"),
    pytest.param(_crew_source_with_alt_crew_only, id="crew-source-with-alt-crew-only"),
    pytest.param(_matched_crew_patched_exceeds, id="matched-crew-patched-exceeds"),
    pytest.param(_missing_crew_source_url_column, id="missing-crew-source-url-column"),
    pytest.param(_missing_matched_crew_patched, id="missing-matched-crew-patched"),
    pytest.param(_matched_crew_backup_negative, id="matched-crew-backup-negative"),
    pytest.param(
        _matched_crew_backup_with_patched_exceeds, id="matched-crew-backup-with-patched-exceeds"
    ),
    pytest.param(_missing_matched_crew_backup, id="missing-matched-crew-backup"),
    pytest.param(_matched_crew_aa_negative, id="matched-crew-aa-negative"),
    pytest.param(_matched_crew_aa_with_others_exceeds, id="matched-crew-aa-with-others-exceeds"),
    pytest.param(_missing_matched_crew_aa, id="missing-matched-crew-aa"),
    pytest.param(_bowl_index_out_of_range, id="bowl-index-out-of-range"),
    pytest.param(_bowl_core_not_in_name, id="bowl-core-not-in-name"),
    pytest.param(_bowl_on_regular_game, id="bowl-on-regular-game"),
    pytest.param(_bowl_empty_core, id="bowl-empty-core"),
    pytest.param(_schema_version_2_0_0, id="schema-version-2-0-0"),
    pytest.param(_missing_rivalry_column, id="missing-rivalry-column"),
    pytest.param(_missing_bowl_franchises, id="missing-bowl-franchises"),
    pytest.param(_missing_rivalries, id="missing-rivalries"),
    pytest.param(_bowl_without_franchise, id="bowl-without-franchise"),
    pytest.param(_bowl_franchise_out_of_range, id="bowl-franchise-out-of-range"),
    pytest.param(_bowl_core_not_franchise_name, id="bowl-core-not-franchise-name"),
    pytest.param(_unreferenced_franchise, id="unreferenced-franchise"),
    pytest.param(_franchise_slug_not_kebab, id="franchise-slug-not-kebab"),
    pytest.param(_slug_collision, id="slug-collision"),
    pytest.param(_reserved_cfp_slug, id="reserved-cfp-slug"),
    pytest.param(_former_contains_name, id="former-contains-name"),
    pytest.param(_rivalry_teams_equal, id="rivalry-teams-equal"),
    pytest.param(_rivalry_team_out_of_range, id="rivalry-team-out-of-range"),
    pytest.param(_rivalry_teams_not_ascending, id="rivalry-teams-not-ascending"),
    pytest.param(_rivalry_on_playoff, id="rivalry-on-playoff"),
    pytest.param(_rivalry_teams_mismatch, id="rivalry-teams-mismatch"),
    pytest.param(_rivalry_index_out_of_range, id="rivalry-index-out-of-range"),
    pytest.param(_unreferenced_rivalry, id="unreferenced-rivalry"),
    pytest.param(_place_out_of_range, id="place-out-of-range"),
    pytest.param(_unrated_place_out_of_range, id="unrated-place-out-of-range"),
    pytest.param(_unreferenced_venue, id="unreferenced-venue"),
    pytest.param(_venue_latitude_out_of_range, id="venue-latitude-out-of-range"),
    pytest.param(_venue_longitude_out_of_range, id="venue-longitude-out-of-range"),
    pytest.param(_venue_extra_key, id="venue-extra-key"),
    pytest.param(_venue_string_latitude, id="venue-string-latitude"),
    pytest.param(_rivalry_article_missing, id="rivalry-article-missing"),
    pytest.param(_rivalry_article_capitalized, id="rivalry-article-capitalized"),
    pytest.param(_rivalry_article_empty_string, id="rivalry-article-empty-string"),
    pytest.param(_rivalry_article_before_the_name, id="rivalry-article-before-the-name"),
    pytest.param(_duplicate_rivalry_name, id="duplicate-rivalry-name"),
    pytest.param(_rivalry_name_matches_franchise, id="rivalry-name-matches-franchise"),
    pytest.param(_duplicate_franchise_name, id="duplicate-franchise-name"),
    pytest.param(_franchise_name_not_a_core, id="franchise-name-not-a-core"),
]


@pytest.mark.parametrize("mutate", _BROKEN_VARIANTS)
def test_broken_variant_raises(mutate: Any) -> None:
    data = copy.deepcopy(_load_fixture())
    broken = mutate(data)
    with pytest.raises(ValidationError):
        validate_site_data(broken)


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (_matched_crew_backup_negative, "coverage[0].matched_crew_backup: must not be negative"),
        (
            _matched_crew_backup_with_patched_exceeds,
            "coverage[0].matched_crew_backup: with matched_crew_patched exceeds matched_crew",
        ),
    ],
)
def test_matched_crew_backup_errors_name_the_row(mutate: Any, message: str) -> None:
    broken = mutate(copy.deepcopy(_load_fixture()))
    with pytest.raises(ValidationError, match=re.escape(message)):
        validate_site_data(broken)


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (_matched_crew_aa_negative, "coverage[0].matched_crew_aa: must not be negative"),
        (
            _matched_crew_aa_with_others_exceeds,
            "coverage[0].matched_crew_aa: with matched_crew_patched and matched_crew_backup"
            " exceeds matched_crew",
        ),
    ],
)
def test_matched_crew_aa_errors_name_the_row(mutate: Any, message: str) -> None:
    broken = mutate(copy.deepcopy(_load_fixture()))
    with pytest.raises(ValidationError, match=re.escape(message)):
        validate_site_data(broken)


def test_matched_crew_backup_within_matched_crew_validates() -> None:
    # 04.19 D-13: backup crews count toward matched_crew beside the patched ones.
    data = copy.deepcopy(_load_fixture())
    row = next(r for r in data["coverage"] if r["matched_crew"] >= 2 and r["matched_crew_patched"])
    row["matched_crew_backup"] = row["matched_crew"] - row["matched_crew_patched"]
    site_data = validate_site_data(data)
    assert any(r.matched_crew_backup for r in site_data.coverage)


_NAMED_GAME_VARIANTS = [
    _bowl_franchise_out_of_range,
    _bowl_core_not_franchise_name,
    _unreferenced_franchise,
    _slug_collision,
    _reserved_cfp_slug,
    _rivalry_team_out_of_range,
    _rivalry_on_playoff,
    _rivalry_teams_mismatch,
    _rivalry_index_out_of_range,
    _unreferenced_rivalry,
    _duplicate_rivalry_name,
    _rivalry_name_matches_franchise,
    _duplicate_franchise_name,
    _franchise_name_not_a_core,
]


@pytest.mark.parametrize("mutate", _NAMED_GAME_VARIANTS)
def test_named_game_errors_never_echo_names(mutate: Any) -> None:
    broken = mutate(copy.deepcopy(_load_fixture()))
    with pytest.raises(ValidationError) as exc:
        validate_site_data(broken)
    for word in ("Lakeshore", "Bridge", "Harbor", "Summit"):
        assert word not in str(exc.value)


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (_duplicate_rivalry_name, "lookups: 1 named game(s) repeat another's display name"),
        (_rivalry_name_matches_franchise, "lookups: 1 named game(s) repeat another's display name"),
        (_duplicate_franchise_name, "lookups: 1 named game(s) repeat another's display name"),
        (
            _franchise_name_not_a_core,
            "lookups.bowl_franchises[0].name: not the core name of any of its bowls",
        ),
    ],
)
def test_named_game_label_checks_are_count_or_index_only(mutate: Any, message: str) -> None:
    with pytest.raises(ValidationError) as exc:
        validate_site_data(mutate(copy.deepcopy(_load_fixture())))
    assert message in str(exc.value)


def test_schema_file_matches_models() -> None:
    committed = json.loads(SCHEMA_PATH.read_text())
    assert committed == render_schema(), (
        "docs/site-data.schema.json is out of date -- run "
        "`uv run python -m booth_review.contract.schema` and commit the result"
    )


def test_site_data_fields_match_columns() -> None:
    assert tuple(TelecastColumns.model_fields) == SITE_DATA_FIELDS


def test_fixture_has_no_cfbd_only_fields() -> None:
    cfbd_only = {
        "conference",
        "venue",
        "home_win_probability",
        "spread",
        "excitement_index_raw",
        "game_id",
        "home_classification",
        "away_classification",
        "playoff",
        "is_cfp",
    }
    assert cfbd_only.isdisjoint(TelecastColumns.model_fields)


@pytest.mark.parametrize(
    ("mutate", "prefix"),
    [
        (_crew_source_label_missing, "telecasts.crew_source_label[3]"),
        (_crew_source_url_missing, "telecasts.crew_source_label[3]"),
        (_crew_source_url_javascript, "telecasts.crew_source_url[3]: must be an http(s) URL"),
        (_crew_source_url_ftp, "telecasts.crew_source_url[3]: must be an http(s) URL"),
        (_crew_source_url_no_host, "telecasts.crew_source_url[3]: must be an http(s) URL"),
        (_crew_source_url_506, "telecasts.crew_source_url[3]: must not cite 506 Sports"),
        (
            _crew_source_url_506_subdomain,
            "telecasts.crew_source_url[3]: must not cite 506 Sports",
        ),
        (_crew_source_label_empty, "telecasts.crew_source_label[3]: must not be empty"),
        (_crew_source_label_markup, "telecasts.crew_source_label[3]: must not contain < or >"),
        (
            _crew_source_label_too_long,
            "telecasts.crew_source_label[3]: must be at most 60 characters",
        ),
        (_crew_source_without_crew, "telecasts.crew[3]: must list a main-feed crew"),
        (_crew_source_with_alt_crew_only, "telecasts.crew[3]: must list a main-feed crew"),
        (_matched_crew_patched_exceeds, "coverage[0].matched_crew_patched: exceeds matched_crew"),
    ],
)
def test_crew_source_errors_name_column_and_index_only(mutate: Any, prefix: str) -> None:
    data = mutate(copy.deepcopy(_load_fixture()))
    with pytest.raises(ValidationError) as exc:
        validate_site_data(data)
    message = str(exc.value)
    assert prefix in message
    assert "example.com/crew-source" not in message
    assert "Example Network PR" not in message
    assert "506sports.com/" not in message.lower()


def _spread_column_short(data: dict[str, Any]) -> dict[str, Any]:
    data["telecasts"]["home_spread"].pop()
    return data


@pytest.mark.parametrize(
    ("mutate", "prefix"),
    [
        (_spread_column_short, "telecasts.home_spread: length 11 does not match"),
    ],
)
def test_home_spread_errors_name_column_and_index_only(mutate: Any, prefix: str) -> None:
    data = mutate(copy.deepcopy(_load_fixture()))
    with pytest.raises(ValidationError) as exc:
        validate_site_data(data)
    message = str(exc.value)
    assert prefix in message


def test_home_spread_pickem_validates_with_either_zero_sign() -> None:
    for spread in (-0.0, 0.0):
        data = copy.deepcopy(_load_fixture())
        data["telecasts"]["home_spread"][9] = spread
        validate_site_data(data)


def test_crew_source_label_rule_is_shared_with_the_loader() -> None:
    assert crew_overrides.crew_source_label_problem is crew_source_label_problem
    assert crew_source_label_problem("Example Network PR") is None
    assert crew_source_label_problem("P" * CREW_SOURCE_LABEL_MAX_LEN) is None
    assert crew_source_label_problem("  ") == "must not be empty"


def test_fixture_patched_crews_are_counted_in_their_season_coverage() -> None:
    """Every fixture telecast with a crew source has a season-total coverage
    row that counts at least one hand-confirmed crew (the v1.5.0 fixture once
    had a patched telecast in a season with no coverage row at all). Since
    04.19 Plan 49 an ESPN Press Room crew counts as a backup crew instead."""
    data = _load_fixture()
    telecasts = data["telecasts"]
    sourced = [
        (season, label)
        for season, url, label in zip(
            telecasts["season"],
            telecasts["crew_source_url"],
            telecasts["crew_source_label"],
            strict=True,
        )
        if url is not None
    ]
    patched_seasons = {season for season, label in sourced if label != "ESPN Press Room"}
    backup_seasons = {season for season, label in sourced if label == "ESPN Press Room"}
    assert patched_seasons
    assert backup_seasons
    totals = {row["season"]: row for row in data["coverage"] if row["network"] is None}
    for season in patched_seasons:
        assert totals[season]["matched_crew_patched"] >= 1
    for season in backup_seasons:
        assert totals[season]["matched_crew_backup"] >= 1


# --- 04.13 D-16: the slim unrated block ---

_RATED_ONLY = {
    "viewers",
    "measurement_type",
    "publisher",
    "source_url",
    "rr_urls",
    "figure_source",
    "flags",
    "combined_feeds",
}


def test_unrated_fields_are_display_only() -> None:
    assert set(UNRATED_FIELDS) == (set(SITE_DATA_FIELDS) - _RATED_ONLY) | {"cause"}


def test_site_data_fields_unchanged() -> None:
    assert len(SITE_DATA_FIELDS) == 37
    assert SITE_DATA_FIELDS[:3] == ("season", "date", "kickoff")
    assert SITE_DATA_FIELDS[-1] == "week"
    assert not set(UnratedColumns.model_fields) & {"cause"} & set(SITE_DATA_FIELDS)


def test_unrated_block_has_no_cfbd_only_fields() -> None:
    banned = {
        "conference",
        "venue",
        "home_win_probability",
        "spread",
        "excitement_index_raw",
        "game_id",
        "telecast_id",
        "home_classification",
        "away_classification",
        "playoff",
        "is_cfp",
    }
    assert banned.isdisjoint(UNRATED_FIELDS)
    assert _RATED_ONLY.isdisjoint(UNRATED_FIELDS)


def _with_unrated_row(data: dict[str, Any]) -> dict[str, Any]:
    """The fixture plus a one-row unrated block (a regular 2019 net-b game,
    crewless, cause none); every unrated variant mutates this row."""
    data["schema_version"] = "2.12.0"
    # The replaced unrated block was the only user of the last two venues.
    del data["lookups"]["venues"][7:]
    row: dict[str, Any] = {
        "season": 2019,
        "date": "2019-10-12",
        "kickoff": "15:30",
        "time_slot": "afternoon",
        "away_team": 4,
        "home_team": 5,
        "neutral": False,
        "away_points": 17,
        "home_points": 24,
        "overtimes": 0,
        "away_rank": None,
        "home_rank": None,
        "network": 1,
        "outlets": [1],
        "s506_url": None,
        "crew_source_url": None,
        "crew_source_label": None,
        "excitement": None,
        "home_spread": None,
        "crew": [],
        "game_type": "regular",
        "playoff_round": None,
        "home_conference": 3,
        "away_conference": 3,
        "bowl": None,
        "rivalry": None,
        "place": None,
        "booth": None,
        "week": None,
        "cause": "none",
    }
    data["telecasts_unrated"] = {k: [v] for k, v in row.items()}
    return data


def _unrated(**changes: Any) -> Any:
    def mutate(data: dict[str, Any]) -> dict[str, Any]:
        data = _with_unrated_row(data)
        for column, value in changes.items():
            data["telecasts_unrated"][column] = [value]
        return data

    return mutate


def _misaligned(data: dict[str, Any]) -> dict[str, Any]:
    data = _with_unrated_row(data)
    data["telecasts_unrated"]["cause"] = []
    return data


def _unmapped_network(data: dict[str, Any]) -> dict[str, Any]:
    data = _with_unrated_row(data)
    data["lookups"]["networks"].append({"id": "unmapped", "name": "Unmapped", "family": "other"})
    data["telecasts_unrated"]["network"] = [len(data["lookups"]["networks"]) - 1]
    return data


def _extra_viewers(data: dict[str, Any]) -> dict[str, Any]:
    data = _with_unrated_row(data)
    data["telecasts_unrated"]["viewers"] = [1]
    return data


_UNRATED_BROKEN = [
    pytest.param(_misaligned, "telecasts_unrated.cause", id="misaligned"),
    pytest.param(_unrated(away_team=99), "telecasts_unrated.away_team[0]", id="away-team"),
    pytest.param(_unrated(home_team=99), "telecasts_unrated.home_team[0]", id="home-team"),
    pytest.param(_unrated(network=99), "telecasts_unrated.network[0]", id="network"),
    pytest.param(_unrated(outlets=[99]), "telecasts_unrated.outlets[0][0]", id="outlet"),
    pytest.param(
        _unrated(crew=[{"person": 99, "role": "pbp", "feed": "main"}]),
        "telecasts_unrated.crew[0][0].person",
        id="crew-person",
    ),
    pytest.param(
        _unrated(home_conference=99), "telecasts_unrated.home_conference[0]", id="conference"
    ),
    pytest.param(_unrated(game_type="bowl", bowl=99), "telecasts_unrated.bowl[0]", id="bowl-range"),
    pytest.param(_unrated(bowl=0), "telecasts_unrated.bowl[0]: set on a regular", id="bowl-reg"),
    pytest.param(_unrated(rivalry=99), "telecasts_unrated.rivalry[0]", id="rivalry-range"),
    pytest.param(
        _unrated(rivalry=0), "telecasts_unrated.rivalry[0]: teams do not match", id="rivalry-teams"
    ),
    pytest.param(
        _unrated(game_type="bowl", rivalry=0),
        "telecasts_unrated.rivalry[0]: set on a non-regular",
        id="rivalry-non-regular",
    ),
    pytest.param(
        _unrated(playoff_round="semifinal"),
        "telecasts_unrated.playoff_round[0]",
        id="playoff-round",
    ),
    pytest.param(
        _unrated(crew_source_url="https://example.com/x"),
        "telecasts_unrated.crew_source_label[0]",
        id="crew-source-pair",
    ),
    pytest.param(_unrated(cause="pending_soon"), "cause", id="bad-cause"),
    pytest.param(_unmapped_network, "telecasts_unrated.network[0]: an unrated", id="unmapped"),
    pytest.param(_extra_viewers, "viewers", id="extra-column"),
]


def test_unrated_block_validates() -> None:
    site_data = validate_site_data(_with_unrated_row(_load_fixture()))
    assert site_data.telecasts_unrated.cause == ["none"]


@pytest.mark.parametrize(("mutate", "needle"), _UNRATED_BROKEN)
def test_unrated_broken_variant_raises(mutate: Any, needle: str) -> None:
    broken = mutate(copy.deepcopy(_load_fixture()))
    with pytest.raises(ValidationError) as exc:
        validate_site_data(broken)
    assert needle in str(exc.value)


def test_rivalry_referenced_only_by_an_unrated_row_counts() -> None:
    data = _with_unrated_row(copy.deepcopy(_load_fixture()))
    rated = data["telecasts"]["rivalry"]
    assert 1 in rated or 0 in rated
    # Drop every rated reference to rivalry 0, then reference it from the unrated row.
    data["telecasts"]["rivalry"] = [None if r == 0 else r for r in rated]
    data["telecasts_unrated"].update(away_team=[6], home_team=[7], rivalry=[0])
    validate_site_data(data)


# --- 04.13 WR-01: a game appears once across both blocks ---


def test_game_repeated_across_the_blocks_is_rejected_without_a_cell_value() -> None:
    data = _with_unrated_row(copy.deepcopy(_load_fixture()))
    rated = data["telecasts"]
    for column in ("date", "away_team", "home_team"):
        data["telecasts_unrated"][column] = [rated[column][0]]
    with pytest.raises(ValidationError, match="appear more than once") as info:
        validate_site_data(data)
    assert rated["date"][0] not in str(info.value)


def test_game_repeated_within_the_unrated_block_is_rejected() -> None:
    data = _with_unrated_row(copy.deepcopy(_load_fixture()))
    data["telecasts_unrated"] = {k: [v[0], v[0]] for k, v in data["telecasts_unrated"].items()}
    with pytest.raises(ValidationError, match="appear more than once") as info:
        validate_site_data(data)
    assert data["telecasts_unrated"]["date"][0] not in str(info.value)


def test_place_and_venue_errors_name_position_only() -> None:
    with pytest.raises(ValidationError, match=r"telecasts\.place\[0\]: venue index out of range"):
        validate_site_data(_place_out_of_range(copy.deepcopy(_load_fixture())))
    with pytest.raises(
        ValidationError, match=r"telecasts_unrated\.place\[0\]: venue index out of range"
    ):
        validate_site_data(_unrated_place_out_of_range(copy.deepcopy(_load_fixture())))
    with pytest.raises(ValidationError, match=r"lookups\.venues\[6\]: not referenced by any game"):
        validate_site_data(_unreferenced_venue(copy.deepcopy(_load_fixture())))


# 04.19 Plan 08: figure_source and the relaxed rr_urls rule (fixture row 3 is the SMW row).
_SMW_ROW = 3


def _smw_error(mutate: Any) -> str:
    data = _load_fixture()
    mutate(data["telecasts"])
    with pytest.raises(ValidationError) as info:
        validate_site_data(data)
    return str(info.value)


def test_fixture_has_one_smw_row() -> None:
    site = validate_site_data(_load_fixture())
    fs = site.telecasts.figure_source
    assert fs.count("smw") == 1
    assert fs[_SMW_ROW] == "smw"
    assert site.telecasts.rr_urls[_SMW_ROW] == []


def test_rr_figure_with_empty_rr_urls_fails() -> None:
    def mutate(t: dict[str, Any]) -> None:
        t["rr_urls"][0] = []

    assert "telecasts.rr_urls[0]: must not be empty for a Ratings Reference figure" in _smw_error(
        mutate
    )


def test_smw_figure_with_rr_urls_fails() -> None:
    def mutate(t: dict[str, Any]) -> None:
        t["rr_urls"][_SMW_ROW] = ["https://ratingsreference.com/telecast/x"]

    assert "must be empty for a non-Ratings Reference figure" in _smw_error(mutate)


@pytest.mark.parametrize(
    "bad",
    [
        None,
        "http://www.sportsmediawatch.com/secret-path-1/",
        "https://evil.example.com/secret-path-2/",
        "https://sportsmediawatch.com.evil.example/secret-path-3/",
    ],
)
def test_smw_figure_bad_source_url_fails_without_echoing_url(bad: str | None) -> None:
    def mutate(t: dict[str, Any]) -> None:
        t["source_url"][_SMW_ROW] = bad

    message = _smw_error(mutate)
    assert f"telecasts.source_url[{_SMW_ROW}]" in message
    assert "secret-path" not in message


def test_smw_figure_without_publisher_fails() -> None:
    def mutate(t: dict[str, Any]) -> None:
        t["publisher"][_SMW_ROW] = None

    assert f"telecasts.publisher[{_SMW_ROW}]: required" in _smw_error(mutate)


def test_unknown_figure_source_fails() -> None:
    def mutate(t: dict[str, Any]) -> None:
        t["figure_source"][0] = "bogus"

    assert "figure_source" in _smw_error(mutate)


def test_unrated_block_rejects_figure_source() -> None:
    data = _with_unrated_row(_load_fixture())
    data["telecasts_unrated"]["figure_source"] = ["rr"]
    with pytest.raises(ValidationError):
        validate_site_data(data)


def test_schema_version_2_3_0_fails() -> None:
    data = _load_fixture()
    data["schema_version"] = "2.3.0"
    with pytest.raises(ValidationError):
        validate_site_data(data)


# --- Phase 10 booth tiers (contract 2.6.0) ---------------------------------
# Overlay scenario (tests/fixtures/contract/booth-overlay.json): rated A on disney
# 2026 (telecast 8); rated A on fox 2025 with a fill-in analyst (telecast 5, the CFP
# game; game analyst 9, regular 5); unrated A on disney 2021 (unrated 2); rated B fox
# 2026 (telecast 9); unrated B disney 2021 with a fill-in analyst (unrated 1; game
# analyst 10, regular 3); conference lead "Conference Network" on a disney channel
# (unrated 3, net-e); rated Other disney 2025 rank 3 (telecast 4); every other game
# untiered. Totals: A 3, B 2, Other 2, untiered 13.

BOOTH_OVERLAY_PATH = FIXTURE_PATH.parent / "booth-overlay.json"


def _with_booths(raw: dict[str, Any]) -> dict[str, Any]:
    data = copy.deepcopy(raw)
    overlay = json.loads(BOOTH_OVERLAY_PATH.read_text())
    data["lookups"]["booths"] = overlay["booths"]
    data["telecasts"]["booth"] = overlay["telecasts_booth"]
    data["telecasts_unrated"]["booth"] = overlay["unrated_booth"]
    return data


def test_booth_overlay_validates() -> None:
    site_data = validate_site_data(_with_booths(_load_fixture()))
    assert len(site_data.lookups.booths) == 7


def _booth_edit(index: int, **changes: Any) -> Any:
    def mutate(data: dict[str, Any]) -> dict[str, Any]:
        data["lookups"]["booths"][index].update(changes)
        return data

    return mutate


def _rated_booth(row: int, value: int | None) -> Any:
    def mutate(data: dict[str, Any]) -> dict[str, Any]:
        data["telecasts"]["booth"][row] = value
        return data

    return mutate


def _drop_unrated_booth(data: dict[str, Any]) -> dict[str, Any]:
    del data["telecasts_unrated"]["booth"]
    return data


def _unreferenced_booth(data: dict[str, Any]) -> dict[str, Any]:
    data["telecasts"]["booth"][8] = None  # booth 4 is used only by rated 8 (disney 2026)
    return data


def _duplicate_booth(data: dict[str, Any]) -> dict[str, Any]:
    data["lookups"]["booths"].append(dict(data["lookups"]["booths"][3]))
    data["telecasts"]["booth"][0] = None
    return data


_BOOTH_BROKEN = [
    pytest.param(_rated_booth(4, 99), "telecasts.booth[4]: booth index out of range", id="range"),
    pytest.param(
        _rated_booth(5, 3), "telecasts.booth[5]: booth family does not match", id="family"
    ),
    pytest.param(
        _rated_booth(4, 5), "telecasts.booth[4]: booth family does not match", id="family2"
    ),
    pytest.param(
        _rated_booth(4, 0), "telecasts.booth[4]: booth season does not match", id="season"
    ),
    pytest.param(
        _booth_edit(0, tier="a"), "lookups.booths[0]: tier does not match rank", id="a-r2"
    ),
    pytest.param(
        _booth_edit(2, tier="b"), "lookups.booths[2]: tier does not match rank", id="b-r1"
    ),
    pytest.param(
        _booth_edit(3, rank=1), "lookups.booths[3]: tier does not match rank", id="other-r1"
    ),
    pytest.param(
        _booth_edit(1, tier="a", rank=1),
        "lookups.booths[1]: lead_network invalid",
        id="a-with-lead",
    ),
    pytest.param(
        _booth_edit(1, lead_network=99), "lookups.booths[1]: lead_network invalid", id="lead-range"
    ),
    pytest.param(
        _booth_edit(0, pbp=99), "lookups.booths[0]: person index out of range", id="pbp-range"
    ),
    pytest.param(
        _booth_edit(0, analyst=99),
        "lookups.booths[0]: person index out of range",
        id="analyst-range",
    ),
    pytest.param(_duplicate_booth, "lookups.booths[7]: duplicate booth", id="duplicate"),
    pytest.param(
        _unreferenced_booth, "lookups.booths[4]: not referenced by any game", id="unreferenced"
    ),
    pytest.param(_booth_edit(0, family="cw"), "lookups.booths.0.family", id="family-cw"),
    pytest.param(_drop_unrated_booth, "telecasts_unrated.booth", id="missing-unrated-column"),
]


@pytest.mark.parametrize(("mutate", "needle"), _BOOTH_BROKEN)
def test_booth_rejected(mutate: Any, needle: str) -> None:
    with pytest.raises(ValidationError) as excinfo:
        validate_site_data(mutate(_with_booths(_load_fixture())))
    assert needle in str(excinfo.value)


def test_second_a_booth_in_one_family_season_rejected() -> None:
    data = _with_booths(_load_fixture())
    # Two disney 2021 booths already: b (pbp 2) and a (pbp 7). Make the b booth a second a.
    data["lookups"]["booths"][0].update(rank=1, tier="a")
    with pytest.raises(ValidationError) as excinfo:
        validate_site_data(data)
    assert "second a booth in one family season" in str(excinfo.value)


# --- Phase 18 Plan 01: telecasts_scheduled, lookups.weeks, freshness.weekend (2.7.0) ---


def _sched(data: dict[str, Any], **changes: Any) -> dict[str, Any]:
    for column, value in changes.items():
        data["telecasts_scheduled"][column][0] = value
    return data


def test_scheduled_block_fixture_has_every_weekend_state() -> None:
    site_data = validate_site_data(_load_fixture())
    sc = site_data.telecasts_scheduled
    assert len(sc.season) == 9
    assert None in sc.network  # Network TBA
    assert None in sc.kickoff  # Time TBA
    assert any(sc.neutral)
    assert any(r is not None for r in sc.home_rank)
    assert site_data.freshness.weekend is not None
    assert site_data.freshness.weekend.label == "5"


def test_scheduled_game_repeated_in_unrated_is_rejected_count_only() -> None:
    data = _load_fixture()
    unrated = data["telecasts_unrated"]
    sched = data["telecasts_scheduled"]
    for column in ("date", "away_team", "home_team"):
        sched[column][0] = unrated[column][7]
    with pytest.raises(ValidationError) as info:
        validate_site_data(data)
    message = str(info.value)
    assert "telecasts/telecasts_unrated/telecasts_scheduled: 1 game(s)" in message
    assert unrated["date"][7] not in message


def test_scheduled_kickoff_null_with_time_slot_set_rejected() -> None:
    with pytest.raises(ValidationError, match=r"telecasts_scheduled\.time_slot\[0\]"):
        validate_site_data(_sched(_load_fixture(), kickoff=None))


def test_scheduled_network_null_validates_and_out_of_range_fails() -> None:
    validate_site_data(_sched(_load_fixture(), network=None))
    with pytest.raises(ValidationError, match=r"telecasts_scheduled\.network\[0\]"):
        validate_site_data(_sched(_load_fixture(), network=99))


def test_scheduled_rivalry_validates_on_its_teams_only() -> None:
    """2.9.0: a scheduled rivalry meeting carries its rivalry index; the teams must match."""
    # Row 0 becomes Lakeview (1) at Northfield (0), the fixture's Lakeshore Rivalry (index 1).
    validate_site_data(_sched(_load_fixture(), away_team=1, home_team=0, rivalry=1))
    with pytest.raises(ValidationError, match=r"telecasts_scheduled\.rivalry\[0\]: teams"):
        validate_site_data(_sched(_load_fixture(), rivalry=1))
    with pytest.raises(ValidationError, match=r"telecasts_scheduled\.rivalry\[0\]: rivalry index"):
        validate_site_data(_sched(_load_fixture(), rivalry=99))


def test_scheduled_tbd_side_only_on_a_playoff_game() -> None:
    """2.12.0: a null (TBD) side is allowed only on a CFP game announced before its teams."""
    with pytest.raises(ValidationError, match=r"telecasts_scheduled\.away_team\[0\]: TBD"):
        validate_site_data(_sched(_load_fixture(), away_team=None))
    validate_site_data(
        _sched(_load_fixture(), away_team=None, game_type="playoff", playoff_round="semifinal")
    )


def test_two_tbd_games_on_one_date_stay_apart_by_kickoff() -> None:
    data = _load_fixture()
    sched = data["telecasts_scheduled"]
    for j in (0, 1):
        sched["away_team"][j] = None
        sched["home_team"][j] = None
        sched["game_type"][j] = "playoff"
        sched["playoff_round"][j] = "quarterfinal"
        sched["rivalry"][j] = None
        sched["date"][j] = sched["date"][0]
        sched["place"][j] = sched["place"][0]
    day = sched["date"][0]
    sched["kickoff"][0], sched["time_slot"][0] = f"{day}T12:00:00-05:00", "noon"
    sched["kickoff"][1], sched["time_slot"][1] = f"{day}T20:00:00-05:00", "prime"
    validate_site_data(data)
    sched["kickoff"][1] = sched["kickoff"][0]
    sched["time_slot"][1] = sched["time_slot"][0]
    sched["place"][1] = sched["place"][0]
    with pytest.raises(ValidationError, match="appear more than once"):
        validate_site_data(data)


def test_week_start_after_end_rejected() -> None:
    data = _load_fixture()
    week = data["lookups"]["weeks"][0]
    week["start"], week["end"] = week["end"], week["start"]
    with pytest.raises(ValidationError, match=r"lookups\.weeks\[0\]"):
        validate_site_data(data)


def test_weekend_label_must_be_a_known_week() -> None:
    data = _load_fixture()
    data["freshness"]["weekend"]["label"] = "99"
    with pytest.raises(ValidationError, match=r"freshness\.weekend\.label"):
        validate_site_data(data)


def test_scheduled_extra_key_rejected() -> None:
    data = _load_fixture()
    data["telecasts_scheduled"]["booth"] = [None for _ in data["telecasts_scheduled"]["season"]]
    with pytest.raises(ValidationError, match=r"telecasts_scheduled\.booth"):
        validate_site_data(data)


_PR_URL = "https://espnpressroom.com/us/press-releases/2026/09/synthetic-commentators/"


def _sched_crew(data: dict[str, Any], crew: list[dict[str, Any]], url: Any, label: Any) -> None:
    data["telecasts_scheduled"]["crew"][0] = crew
    data["telecasts_scheduled"]["crew_source_url"][0] = url
    data["telecasts_scheduled"]["crew_source_label"][0] = label


def test_scheduled_crew_with_its_press_room_credit_validates() -> None:
    # 18-13 F7: a scheduled game may carry an ESPN Press Room booth and its page credit.
    data = _load_fixture()
    crew = [{"person": 0, "role": "pbp", "feed": "main"}]
    _sched_crew(data, crew, _PR_URL, "ESPN Press Room")
    validate_site_data(data)


@pytest.mark.parametrize(
    ("crew", "url", "label", "message"),
    [
        ([{"person": 99, "role": "pbp", "feed": "main"}], _PR_URL, "ESPN Press Room", "person"),
        ([{"person": 0, "role": "pbp", "feed": "alt"}], _PR_URL, "ESPN Press Room", "feed"),
        ([{"person": 0, "role": "pbp", "feed": "main"}], None, None, "crew_source_url"),
        ([], _PR_URL, "ESPN Press Room", "crew_source_url"),
        ([{"person": 0, "role": "pbp", "feed": "main"}], _PR_URL, None, "crew_source_url"),
        ([{"person": 0, "role": "pbp", "feed": "main"}], "javascript:x", "ESPN Press Room", "url"),
    ],
)
def test_scheduled_crew_needs_its_credit_and_known_people(
    crew: list[dict[str, Any]], url: Any, label: Any, message: str
) -> None:
    data = _load_fixture()
    _sched_crew(data, crew, url, label)
    with pytest.raises(ValidationError, match=rf"telecasts_scheduled\.\S*{message}"):
        validate_site_data(data)


@pytest.mark.parametrize("block", ["telecasts", "telecasts_unrated", "telecasts_scheduled"])
def test_week_label_must_be_a_known_week(block: str) -> None:
    # 18-13 F1: each block's week column is the game's own lookups.weeks label.
    data = _load_fixture()
    data[block]["week"][-1] = "99"
    with pytest.raises(ValidationError, match=rf"{block}\.week\[\d+\]"):
        validate_site_data(data)


def test_week_label_null_only_outside_the_scheduled_block() -> None:
    data = _load_fixture()
    data["telecasts"]["week"][-1] = None
    validate_site_data(data)
    data["telecasts_scheduled"]["week"][0] = None
    with pytest.raises(ValidationError, match=r"telecasts_scheduled\.week"):
        validate_site_data(data)
