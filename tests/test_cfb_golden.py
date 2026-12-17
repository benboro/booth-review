"""CFB characterization (golden) tests for the NFL module phase (999.4).

The NFL module must not change one CFB output byte. These tests pin the CFB
build outputs, as digests, on the synthetic build vault, and pin the ways the
CFB readers already ignore other leagues' files. Synthetic, invented data only;
nothing here reads the real vault.

Regenerating `_GOLDEN` (via `_compute_digests`) is allowed only with a recorded
reason, since a changed digest means a changed CFB output.

Regenerated in 04.19 Plan 07: viewership gains a source column, telecasts a
headline_source column, coverage a headline_second_source column, and five
empty review_second_source_* CSVs; no CFB figure changed.

04.19 Plan 08: site-data.json schema 2.4.0 adds telecasts.figure_source (all rr in the
synthetic vault); no figure changed.

04.19 Plan 41: contract 2.5.0 adds coverage matched_crew_backup (0 in the synthetic
vault); site-data.json with that field dropped and the version set back to 2.4.0 hashes to
the Plan 08 digest, so no figure or crew changed.

Phase 10 Plan 03: site-data.json schema 2.6.0 adds lookups.booths ([] in the synthetic
vault) and telecasts[_unrated].booth (all null); site-data.json with those fields dropped
and the version set back to 2.5.0 hashes to the 04.19 Plan 41 digest
(ea373e9f8b1f...), so no figure or crew changed.

Phase 18 Plan 01: site-data.json schema 2.7.0 adds telecasts_scheduled (all lists empty),
lookups.weeks ([]) and freshness.weekend (null); no figure or crew changed.

# Re-pinned at Phase 18 Plan 06: telecasts_scheduled and weekend freshness.
(site-data.json now carries the season's weeks lookup, the weekend stamp and the unplayed,
unshipped games of weeks up to the current one; no figure or crew changed.)

Phase 18 Plan 13 (F1): the three site-data blocks gain the per-game week label column;
site-data.json with that column dropped hashes to the Plan 06 digest (765b88ada315...), so no
figure or crew changed.

Phase 18 Plan 13 (F7): telecasts_scheduled gains crew, crew_source_url and crew_source_label
(all empty or null in the synthetic vault, a backfill season); with them dropped site-data.json
hashes to the F1 digest (6fb5786c21b0...), so no figure or crew changed.

Phase 10 Plan 04: the build adds interim/review_cfb_booths_untiered.csv (header-only here:
the synthetic networks carry no big-four family) and cfb_booths_* summary counts;
site-data.json is unchanged from Plan 03 (no cfb_booth_ranks.csv in the synthetic
reference, so every booth is null) and no other digest moved.

04.19 Plan 27 (3de6998): the header-only review_second_source_gate.csv gains an
excluded_non_game column; no figure changed.

04.19 Plan 35 (a64263b): the header-only review_second_source_gate.csv gains an
unlinked_prose column; no figure changed.

04.19 Plan 40: telecasts gain crew_backup; two empty backup review CSVs; no figure or
crew changed (telecasts.parquet without the all-false crew_backup column still has the
earlier digest; espnpr_backfill_gaps.csv and review_crew_backup_disagreements.csv are
header-only; site-data.json is unchanged).

04.19 review CR-01: an unreadable cached second-source page is skipped and listed,
never raised. The header-only review_second_source_gate.csv gains a rejected_pages
column, and a new header-only review_second_source_rejected.csv appears (both digests
equal the sha256 of their header line); no figure changed.

04.19 review WR-01: the header-only review_second_source_gate.csv gains an ignored column
(digest equals the sha256 of its header line); no figure changed.

04.19 review WR-02: the header-only review_second_source_gate.csv gains superseded and
excluded_override columns (digest equals the sha256 of its header line); no figure
changed.

04.19 review WR-05: the header-only review_second_source_gate.csv gains accepts_ignored
and accepts_unused columns (digest equals the sha256 of its header line); no figure
changed.

Phase 09 (MLB module): the MLB isolation characterizations below pass on HEAD and must keep
passing. The input_stamp assertion for raw/mlb/ manifest lines is owned by plan 09-02
(TDD red then green), because on HEAD input_stamp only skips nfl/ paths.

Phase 27 Plan 05: telecasts gain crew_aa (all False in the synthetic vault, which has no
AA pages); telecasts.parquet with that column dropped hashes to the earlier digest
(ba7234232dd8...), so no figure or crew changed.

Phase 27 Plan 06: the build now writes a header-only review_crew_aa_disagreements.csv
(its digest is the sha256 of the header line alone; the synthetic vault has no AA
pages). The other 27 pinned digests, telecasts, telecast_people and site-data.json
among them, are unchanged, so no figure or crew changed.

Phase 27 review (2026-11-01): CR-01 (overrides of any status beat AA) and CR-02 (an AA
booth inside 506's crew is an agreement) moved no digest, since the synthetic vault has no
AA pages. WR-05: contract 2.8.0 adds coverage matched_crew_aa (0 on every synthetic
coverage row); site-data.json with that field dropped and the version set back to 2.7.0
hashes to the Phase 27 Plan 06 digest (cce9771409a8...), so no figure or crew changed.

Phase 27 adversarial review (2026-11-01): F10 adds an aa_person_ids column to the
header-only review_crew_backup_disagreements.csv (old digest 9e2b349af80b... is the sha256
of the old header line, the new one the sha256 of the new header line); no other digest
moved, so no figure or crew changed.

This weekend rivalry icon (2026-11-11): contract 2.9.0 adds telecasts_scheduled.rivalry
(null on every synthetic scheduled row); site-data.json with that column dropped and the
version set back to 2.8.0 hashes to the earlier digest (3244f6b46d0c...), so no figure or
crew changed.

Crews score column (2026-11-11): contract 2.10.0 adds telecasts[_unrated].overtimes, and
games.parquet an overtimes column (all null in the synthetic vault, which has no line scores).
games.parquet with that column dropped hashes to the old digest (b91e1e6f2b96...), and
site-data.json with it dropped and the version set back to 2.9.0 hashes to the rivalry-icon
digest (3ce1d142ca89...), so no figure or crew changed.

Bowls week (2026-12-16): the synthetic season's FBS postseason games form a Bowls week
(label "B", number 15) after week 14; lookups.weeks gains it, freshness.weekend moves from
week 14 to it (the build time is past the last numbered week), and the one postseason
telecast's week label goes from null to "B". Those are the only differences from the
earlier digest (82bc7f9fa1a7...), so no figure or crew changed.

Bowl name tags (2026-12-17): contract 2.11.0 adds telecasts_scheduled game_type, playoff_round
and bowl (regular, null and null on every synthetic scheduled row); site-data.json with those
columns dropped and the version set back to 2.10.0 hashes to the Bowls-week digest
(7957ee232357...), so no figure or crew changed.

TBD CFP games (2026-12-17): contract 2.12.0 lets a telecasts_scheduled side be null (TBD) for
an announced CFP game CFBD does not list yet (data/reference/cfp_slots.csv). The synthetic
season ships no slot, so site-data.json with only the version set back to 2.11.0 hashes to the
bowl-name-tags digest (3dfd15a07afe...): no figure or crew changed.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

import polars as pl
from test_build_bowls_pipeline import _vault_with_sentinel_note
from test_build_pipeline_determinism import _entry, _write_manifest
from test_ratingsref_refresh import _client, _sitemap_xml

from booth_review.audit.completeness import build_completeness
from booth_review.build.pipeline import run_build
from booth_review.build.sources import load_all_sources
from booth_review.build.tables import _PARQUET_TABLES
from booth_review.config import DataPaths
from booth_review.sources.ratingsref.collector import RatingsRefCollector
from booth_review.sources.ratingsref.sitemap import SitemapEntry, parse_sitemap
from booth_review.transport.cache import RawCache

_KNOWN_BOWLS = "500007,Zebra Ridge Bowl,Ridge Bowl,true,ridge-bowl\n"
_CFB_MANIFEST = [_entry("cfbd/games/2025.json", "a", "2026-10-01T10:00:00Z")]
_PEOPLE_KEY = "processed/people.parquet#in-telecast_people"

# Generated by `_compute_digests` on the unchanged tree (HEAD 5e0b567).
_GOLDEN: dict[str, str] = {
    "interim/espnpr_backfill_gaps.csv": (
        "6c941400aeee1d809f5f6bad7d146eb01f52520a8f66d21b58be68860e7cb59f"
    ),
    "interim/review_bowls.csv": (
        "d53d11953664284407d22f705d8bc558b97d72be5d811b784e91ececfe4bfd62"
    ),
    "interim/review_cfb_booths_untiered.csv": (
        "b0a5563cc9d82d7a9e122830e8bd1ee095b3beb0d34d31e14d2275641009ff25"
    ),
    "interim/review_combined.csv": (
        "f2cdebc610d2b471fc5500b834c2488b9da90d7a65020c7138d41c289c1ab23c"
    ),
    "interim/review_crew_aa_disagreements.csv": (
        "34ae5be1e939909d436c1cd3a9a45391a4e15ea15ce1321b6673b7b6202fede2"
    ),
    "interim/review_crew_backup_disagreements.csv": (
        "9b14a0eb0a41a27db5d4da358a2019acedd5adae16064be6a1fd67c71a16a46e"
    ),
    "interim/review_crew_overrides.csv": (
        "e373f4cc3d6670f41f5669fcb0bcaebb82353e435fc152cc9a0d4a1be98bb4ec"
    ),
    "interim/review_era_disagreements.csv": (
        "d02615376cdf46f6ccd1b9195197b74d2bdb18e79f18b6e9b879cdb680a5d3c1"
    ),
    "interim/review_headline_disagreements.csv": (
        "d9adf023a042dd919e93be16e65b6658e6716944d12fb01ed7af86543b2e87de"
    ),
    "interim/review_network_rarity.csv": (
        "f0d8b7e029b4d98804b01a39e7d2c93df0f03bda47b5dd484647a390e40cc853"
    ),
    "interim/review_people_new.csv": (
        "4a7e7224a7191322f48e709d63bef5ca464f3115e43c6f197a5e64936c44da2e"
    ),
    "interim/review_preliminary_headlines.csv": (
        "d064b0645618b7b48173f6257d6c01ed70c4ce06d3e7505d91d4d4c0e282d1ad"
    ),
    "interim/review_second_source_agreement.csv": (
        "d86c1c145f09f77478ff4bc47e840f2fa26d6e2284123c6fb3ead324b40e23a0"
    ),
    "interim/review_second_source_conflicts.csv": (
        "4b773b5cd105f8ba481447cb016926840fc57b4d5dbc6e1b4dfc540f94d91e74"
    ),
    "interim/review_second_source_gate.csv": (
        "a4f3ef8e5bfdea92d5acd147d0fbf424ee590b0d452d83c2d0d3d2e19f92f986"
    ),
    "interim/review_second_source_rejected.csv": (
        "81e689caaed346e7dd312f67d95a93039f98228e4c1a06d34038c8343557dd3f"
    ),
    "interim/review_second_source_network.csv": (
        "ae7620474f2c88d2b9a3f6a97e2600d4c365b37364c6d99a6ae5990a6fc4bc3d"
    ),
    "interim/review_second_source_unmatched.csv": (
        "c122bee9e37fe49de9dc5765aa52d0a3dee9dcf99fc395910912af11ef690a9b"
    ),
    "interim/review_unmatched.csv": (
        "2c57f941658b36aaae41ac9bf514b262abcdf35940404938d1ae4139b9fb58b5"
    ),
    "interim/review_unresolved_teams.csv": (
        "74303693a54b1798cc38ec44a584a8d5ef81555f54b8b3477610ef413eab0976"
    ),
    "processed/games.parquet": ("3a147a021f63d62a2cdcabc9f172d76e21b5d0d5b638b728475421d81825f5d9"),
    "processed/listing_links.parquet": (
        "f6e733dabf1a11b7e54d93536d422763c53657aeb62836c90bca96ea5d1f2a7c"
    ),
    "processed/people.parquet#in-telecast_people": (
        "07ff159d34d5e0cfdd3b77f84c3ecaec0cd14c437fa015fe89333709317831c3"
    ),
    "processed/site-data.json": (
        "ec6dadc3c9b9cc9058687d426849c798192b7cdcc5caae5a65ac58ce89345703"
    ),
    "processed/telecast_flags.parquet": (
        "2e2f334909dc09ab5ff590cadd3d4cb2158678a2d980948cd454219ab82927e2"
    ),
    "processed/telecast_people.parquet": (
        "b1a1dfe384aedae6bbe88a851792065fd4f60d94ef338faad6054abc5710b0d2"
    ),
    "processed/telecasts.parquet": (
        "b5dc840100e63bf542efc554256179b4e23df4b576181b798c7fc95732f9a598"
    ),
    "processed/viewership.parquet": (
        "9f4c6a8905644a1dbb02beb9b49e8d71cbcba17955f7957d024097b1af1d1f0e"
    ),
}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _frame_digest(frame: pl.DataFrame) -> str:
    return _sha(frame.write_ndjson().encode("utf-8"))


def _compute_digests(paths: DataPaths) -> dict[str, str]:
    """Digest every CFB build output, keyed by vault-relative path."""
    digests: dict[str, str] = {}
    site = paths.vault / "processed" / "site-data.json"
    digests["processed/site-data.json"] = _sha(site.read_bytes())
    for review in sorted((paths.vault / "interim").glob("*.csv")):
        digests[f"interim/{review.name}"] = _sha(review.read_bytes())
    for name in _PARQUET_TABLES:
        if name == "people":
            continue
        frame = pl.read_parquet(paths.vault / "processed" / f"{name}.parquet")
        digests[f"processed/{name}.parquet"] = _frame_digest(frame)
    digests[_PEOPLE_KEY] = _people_digest(paths)
    return digests


def _people_digest(paths: DataPaths) -> str:
    """people.parquet restricted to people on a telecast: the table may gain
    NFL-only rows (D-13), but never a CFB person's row changes."""
    people = pl.read_parquet(paths.vault / "processed" / "people.parquet")
    on_air = pl.read_parquet(paths.vault / "processed" / "telecast_people.parquet")["person_id"]
    kept = people.filter(pl.col("person_id").is_in(on_air.unique().to_list())).sort("person_id")
    return _frame_digest(kept)


def _build(git_vault: DataPaths, tmp_path: Path, reference: Path | None = None) -> Path:
    ref = _vault_with_sentinel_note(git_vault, tmp_path, _KNOWN_BOWLS)
    _write_manifest(git_vault, _CFB_MANIFEST)
    chosen = reference or ref
    run_build(git_vault, chosen, commit=False, accept_baseline=True)
    return ref


def test_cfb_outputs_unchanged(git_vault: DataPaths, tmp_path: Path) -> None:
    _build(git_vault, tmp_path)
    assert _compute_digests(git_vault) == _GOLDEN


def test_nfl_only_person_does_not_change_cfb_site_data(
    git_vault: DataPaths, tmp_path: Path
) -> None:
    ref = _vault_with_sentinel_note(git_vault, tmp_path, _KNOWN_BOWLS)
    _write_manifest(git_vault, _CFB_MANIFEST)
    extended = tmp_path / "reference_nfl_person"
    shutil.copytree(ref, extended)
    with (extended / "people.csv").open("a", encoding="utf-8", newline="") as fh:
        fh.write("nfl-only-person,Nfl Only Person,Nfl Only Person,unknown,\n")
    run_build(git_vault, extended, commit=False, accept_baseline=True)
    digests = _compute_digests(git_vault)
    assert digests["processed/site-data.json"] == _GOLDEN["processed/site-data.json"]
    assert digests[_PEOPLE_KEY] == _GOLDEN[_PEOPLE_KEY]


def test_nfl_manifest_lines_keep_cfb_generated_at(git_vault: DataPaths, tmp_path: Path) -> None:
    ref = _vault_with_sentinel_note(git_vault, tmp_path, _KNOWN_BOWLS)
    _write_manifest(
        git_vault,
        [
            *_CFB_MANIFEST,
            _entry("nfl/nflverse/schedules/games.csv", "n1", "2026-10-09T10:00:00Z"),
            _entry(
                "nfl/ratingsref/telecast/2025/nfl-a-b-2025-09-07.json", "n2", "2026-10-10T10:00:00Z"
            ),
        ],
    )
    run_build(git_vault, ref, commit=False, accept_baseline=True)
    site = git_vault.vault / "processed" / "site-data.json"
    assert _sha(site.read_bytes()) == _GOLDEN["processed/site-data.json"]
    assert json.loads(site.read_bytes())["generated_at"] == "2026-10-01T10:00:00+00:00"


def test_mlb_manifest_lines_do_not_move_input_stamp(git_vault: DataPaths, tmp_path: Path) -> None:
    ref = _vault_with_sentinel_note(git_vault, tmp_path, _KNOWN_BOWLS)
    _write_manifest(
        git_vault,
        [
            *_CFB_MANIFEST,
            _entry("mlb/retrosheet/gameinfo.zip", "m1", "2026-10-12T10:00:00Z"),
            _entry("_robots/www.retrosheet.org/robots.txt", "m2", "2026-10-13T10:00:00Z"),
        ],
    )
    run_build(git_vault, ref, commit=False, accept_baseline=True)
    site = git_vault.vault / "processed" / "site-data.json"
    assert json.loads(site.read_bytes())["generated_at"] == "2026-10-01T10:00:00+00:00"


def test_default_sitemap_parse_ignores_other_leagues() -> None:
    def url(slug: str) -> tuple[str, str]:
        return slug, "2026-01-01T00:00:00+00:00"

    xml = _sitemap_xml(
        [
            url("cfb-alpha-beta-2025-09-06"),
            url("cfb-gamma-delta-2025-09-06"),
            url("nfl-alpha-beta-2025-09-07"),
            url("nfl-gamma-delta-2025-09-07"),
            url("mlb-alpha-beta-2026-04-01"),
        ]
    )
    entries, skipped = parse_sitemap(xml)
    assert skipped == 3
    assert [e.telecast_id for e in entries] == [
        "cfb-alpha-beta-2025-09-06",
        "cfb-gamma-delta-2025-09-06",
    ]
    first = entries[0]
    assert first == SitemapEntry(
        telecast_id="cfb-alpha-beta-2025-09-06",
        record_url="https://ratingsreference.com/telecast/cfb-alpha-beta-2025-09-06",
        json_url="https://ratingsreference.com/api/telecast/cfb-alpha-beta-2025-09-06.json",
        event_date=first.event_date,
        season=2025,
        lastmod="2026-01-01T00:00:00+00:00",
    )
    assert (first.event_date.year, first.event_date.month, first.event_date.day) == (2025, 9, 6)


def test_cfb_refresh_plan_ignores_nfl_lastmod_lines(
    vault_paths: DataPaths, mock_transport_factory, fake_clock
) -> None:
    cfb_new = "cfb-alpha-beta-2025-09-06"
    cfb_advanced = "cfb-gamma-delta-2025-09-13"
    nfl_slug = "nfl-alpha-beta-2025-09-07"
    cfb_sitemap = [
        (cfb_new, "2026-03-01T00:00:00+00:00"),
        (cfb_advanced, "2026-02-01T00:00:00+00:00"),
    ]
    nfl_sitemap = [(nfl_slug, "2026-04-01T00:00:00+00:00")]

    sitemap_dir = vault_paths.raw / "ratingsref" / "sitemap"
    sitemap_dir.mkdir(parents=True, exist_ok=True)
    sitemap_file = sitemap_dir / "2026-10-01.xml"

    log = vault_paths.rr_lastmod_log
    log.parent.mkdir(parents=True, exist_ok=True)
    cfb_line = {
        "event": "fetched",
        "telecast_id": cfb_advanced,
        "lastmod": "2025-12-01T00:00:00+00:00",
        "fetched_at": "2025-12-01T00:00:00Z",
        "record_url": f"https://ratingsreference.com/telecast/{cfb_advanced}",
    }
    nfl_line = {
        "event": "fetched",
        "telecast_id": nfl_slug,
        "lastmod": "2026-01-01T00:00:00+00:00",
        "fetched_at": "2026-01-02T00:00:00Z",
        "record_url": f"https://ratingsreference.com/telecast/{nfl_slug}",
    }

    def dry_summary(sitemap: list[tuple[str, str]], lines: list[dict[str, str]]):
        sitemap_file.write_bytes(_sitemap_xml(sitemap))
        log.write_text("".join(json.dumps(x) + "\n" for x in lines), encoding="utf-8")
        handle = mock_transport_factory({})
        cache = RawCache(vault_paths, _client(handle, fake_clock=fake_clock))
        summary = RatingsRefCollector(cache, vault_paths).refresh(current_season=2025, dry_run=True)
        assert handle.requests == []
        return summary

    with_nfl = dry_summary(cfb_sitemap + nfl_sitemap, [cfb_line, nfl_line])
    without_nfl = dry_summary(cfb_sitemap, [cfb_line])
    assert with_nfl == without_nfl
    assert (with_nfl.qualifying, with_nfl.new, with_nfl.advanced) == (2, 1, 1)


def test_nfl_raw_tree_invisible_to_cfb_loaders(git_vault: DataPaths, tmp_path: Path) -> None:
    _vault_with_sentinel_note(git_vault, tmp_path, _KNOWN_BOWLS)
    now = datetime(2026, 10, 11, tzinfo=UTC)
    before_sources = load_all_sources(git_vault)
    before_report = build_completeness(git_vault, [2025], now=now)

    rr = git_vault.raw / "nfl" / "ratingsref" / "telecast" / "2025"
    rr.mkdir(parents=True)
    (rr / "nfl-a-b-2025-09-07.json").write_bytes(b'{"invented": true}')
    page = git_vault.raw / "nfl" / "sports506" / "2025"
    page.mkdir(parents=True)
    (page / "wk-01.html").write_bytes(b"<html>invented</html>")

    assert load_all_sources(git_vault) == before_sources
    assert build_completeness(git_vault, [2025], now=now) == before_report


def test_mlb_raw_tree_invisible_to_cfb_loaders(git_vault: DataPaths, tmp_path: Path) -> None:
    ref = _vault_with_sentinel_note(git_vault, tmp_path, _KNOWN_BOWLS)
    _write_manifest(git_vault, _CFB_MANIFEST)
    now = datetime(2026, 10, 11, tzinfo=UTC)
    before_sources = load_all_sources(git_vault)
    before_report = build_completeness(git_vault, [2025], now=now)

    mlb = git_vault.raw / "mlb"
    files = {
        "ratingsref/telecast/2026/mlb-aaa-bbb-2026-04-03.json": b'{"invented": true}',
        "sports506/2026/wk-01.html": b"<html>invented</html>",
        "retrosheet/gameinfo.zip": b"PK\x03\x04invented",
        "relay/crew_relays.csv": b"invented\n",
    }
    for rel, data in files.items():
        target = mlb / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    assert load_all_sources(git_vault) == before_sources
    assert build_completeness(git_vault, [2025], now=now) == before_report
    run_build(git_vault, ref, commit=False, accept_baseline=True)
    digests = _compute_digests(git_vault)
    assert digests["processed/site-data.json"] == _GOLDEN["processed/site-data.json"]


def test_cfb_refresh_plan_ignores_mlb_entries(
    vault_paths: DataPaths, mock_transport_factory, fake_clock
) -> None:
    cfb_new = "cfb-alpha-beta-2025-09-06"
    cfb_advanced = "cfb-gamma-delta-2025-09-13"
    mlb_slugs = ["mlb-alpha-beta-2026-04-03", "mlb-all-star-2026-07-14"]
    cfb_sitemap = [
        (cfb_new, "2026-03-01T00:00:00+00:00"),
        (cfb_advanced, "2026-02-01T00:00:00+00:00"),
    ]
    mlb_sitemap = [(slug, "2026-04-01T00:00:00+00:00") for slug in mlb_slugs]

    sitemap_dir = vault_paths.raw / "ratingsref" / "sitemap"
    sitemap_dir.mkdir(parents=True, exist_ok=True)
    sitemap_file = sitemap_dir / "2026-10-01.xml"

    log = vault_paths.rr_lastmod_log
    log.parent.mkdir(parents=True, exist_ok=True)
    cfb_line = {
        "event": "fetched",
        "telecast_id": cfb_advanced,
        "lastmod": "2025-12-01T00:00:00+00:00",
        "fetched_at": "2025-12-01T00:00:00Z",
        "record_url": f"https://ratingsreference.com/telecast/{cfb_advanced}",
    }
    mlb_lines = [
        {
            "event": "fetched",
            "telecast_id": slug,
            "lastmod": "2026-01-01T00:00:00+00:00",
            "fetched_at": "2026-01-02T00:00:00Z",
            "record_url": f"https://ratingsreference.com/telecast/{slug}",
        }
        for slug in mlb_slugs
    ]

    def dry_summary(sitemap: list[tuple[str, str]], lines: list[dict[str, str]]):
        sitemap_file.write_bytes(_sitemap_xml(sitemap))
        log.write_text("".join(json.dumps(x) + "\n" for x in lines), encoding="utf-8")
        handle = mock_transport_factory({})
        cache = RawCache(vault_paths, _client(handle, fake_clock=fake_clock))
        summary = RatingsRefCollector(cache, vault_paths).refresh(current_season=2025, dry_run=True)
        assert handle.requests == []
        return summary

    with_mlb = dry_summary(cfb_sitemap + mlb_sitemap, [cfb_line, *mlb_lines])
    without_mlb = dry_summary(cfb_sitemap, [cfb_line])
    assert with_mlb == without_mlb
    assert (with_mlb.qualifying, with_mlb.new, with_mlb.advanced) == (2, 1, 1)


def test_default_sitemap_parse_ignores_mlb_entries() -> None:
    def url(slug: str) -> tuple[str, str]:
        return slug, "2026-01-01T00:00:00+00:00"

    xml = _sitemap_xml(
        [
            url("cfb-alpha-beta-2025-09-06"),
            url("mlb-alpha-beta-2026-04-03"),
            url("cfb-gamma-delta-2025-09-13"),
            url("nfl-alpha-beta-2025-09-07"),
            url("mlb-gamma-delta-2026-04-04"),
            url("mlb-all-star-2026-07-14"),
        ]
    )
    entries, skipped = parse_sitemap(xml)
    assert skipped == 4
    assert [e.telecast_id for e in entries] == [
        "cfb-alpha-beta-2025-09-06",
        "cfb-gamma-delta-2025-09-13",
    ]
    second = entries[1]
    assert second == SitemapEntry(
        telecast_id="cfb-gamma-delta-2025-09-13",
        record_url="https://ratingsreference.com/telecast/cfb-gamma-delta-2025-09-13",
        json_url="https://ratingsreference.com/api/telecast/cfb-gamma-delta-2025-09-13.json",
        event_date=second.event_date,
        season=2025,
        lastmod="2026-01-01T00:00:00+00:00",
    )
    assert (second.event_date.year, second.event_date.month, second.event_date.day) == (
        2025,
        9,
        13,
    )
