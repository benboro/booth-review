# data/reference/

This folder is public: `.gitignore` allows it explicitly, and every table
here is committed with the rest of the repo, unlike everything else under
`data/` (which lives in the private vault instead — see the top-level
`AGENTS.md`). Names, network mappings, and dated era boundaries are public
facts; who called which specific game is not, so no table here ever holds a
game-level row (D-05), with one documented exception: the hand-confirmed
crews in `crew_overrides.csv`, each cited to a public source that already
publishes it (04.3 D-01). Override tables hold pointers and reason codes only,
never a crew, a figure, or matchup text (D-06). Every table is read through
`reference.read_reference_csv`, which rejects a header that doesn't match
exactly, a row with extra columns, or a cell that could be read as a
spreadsheet formula, and every table listed below is checked by
`tests/test_reference_tables.py` (known files only, exact header, loads
through its own loader, no game-level column, and never accidentally
gitignored).

| File | Purpose | Columns | Edited by | Loader |
|---|---|---|---|---|
| `measurement_eras.csv` | The five dated Nielsen measurement eras this project tracks (FLAG-01), cross-checked against Ratings Reference's own `era_id` | `era_id, label, start_date, end_date, rr_era_ids, source_url, note` | Hand, during research/checkpoints | `flags.era.load_eras` |
| `event_flags.csv` | One-off dated events (a carriage dispute, a blackout window) and the CFBD win-probability model-break flag (FLAG-03/FLAG-04) | `flag_id, kind, label, start_date, end_date, season_from, networks, source_url, note` | Hand, during research/checkpoints | `flags.events.load_event_flags` |
| `team_crosswalk.csv` | Season-ranged team-name variants (506/Ratings Reference/CFBD spellings) mapped to one CFBD team id (JOIN-01). A `cfbd` row is different: its variant is CFBD's own spelling and its canonical is the name the site shows (Hawai'i with an apostrophe becomes Hawaiʻi with the okina, U+02BB); the other spellings still join as before | `source, variant, canonical, cfbd_team_id, season_from, season_to, note` | Hand, from `resolve/diagnose.py`'s unresolved-name review | `resolve.teams.load_team_crosswalk` |
| `game_overrides.csv` | Hand-confirmed game-match decisions (a date-shift, an exclusion) for a specific 506 listing or Ratings Reference record pointer (JOIN-02) | `source, season, pointer, action, cfbd_game_id, reason` | Hand, from the unmatched-row review | `resolve.overrides.load_game_overrides` |
| `people.csv` | The person registry: one row per real person, a stable `person_id` (never renamed, D-01), every name variant, and their usual booth role | `person_id, canonical_name, variants, usual_role, role_override` | The people-grouping review tool (`people/registry.py`), hand-edited for `role_override` | `people.registry.load_people` |
| `people_reviewed.csv` | Name pairs a human confirmed are the same person or different people (D-02), so a re-run of grouping never re-asks | `name_a, name_b, reason, decision` | The people-grouping review checkpoint | `people.registry.load_reviewed` |
| `person_overrides.csv` | Hand-confirmed role/identity pointers for one crew slot (season, 506 pointer, position) that automatic grouping got wrong | `season, pointer, position, person_id, reason` | Hand, from the people review | `people.registry.load_person_overrides` |
| `networks.csv` | Outlet-string-to-network mapping and each network's rights-holder precedence tier (JOIN-06) | `variant, network_id, display_name, family, tier, feed_type, season_from, season_to, priority` | Hand, from the network-diagnose review | `resolve.networks.load_networks` |
| `primary_network_overrides.csv` | A per-game override of the rights-holder rule's own primary-network pick, for a neutral-site or bowl-game exception | `cfbd_game_id, network_id, reason` | Hand, from the primary-network review | `resolve.networks.load_primary_overrides` |
| `network_rarity.csv` | Whether a network's games are rarely publicly rated (hand-set, never computed from a rule; one row per `network_id` in `networks.csv`); drives the "rarely rated" no-rating cause (04.13 D-11) | `network_id, rarely_rated` | Hand, checked against the build's count-only audit and the vault review file `interim/review_network_rarity.csv` | `resolve.networks.load_network_rarity` |
| `combined_figures.csv` | Hand-confirmed pointers marking a Ratings Reference figure as combined across simulcast feeds (D-09), since `composite_of`/`carrier_network` are never populated in this project's range | `rr_telecast_id, decision, feeds, reason` | Hand, from the combined-figure candidate review (`interim/review_combined.csv` in the vault); `alt_listed` candidates are pre-filled `combined` by `python -m booth_review.build.combined`, outlier-only candidates are left blank for the user | `build.combined.load_combined_figures` |
| `bowls.csv` | Display names for bowl games, keyed by CFBD game id: the official name for that season (sponsor included) and the core bowl name, plus whether the game was played at a bowl (D-17), and a `franchise` slug: a stable lowercase kebab id that groups a bowl across sponsor changes and renames (the site labels a franchise with its latest core name; slugs are never renamed once shipped, like `person_id`; empty exactly when `core_name` is empty) | `cfbd_game_id, official_name, core_name, at_bowl, franchise` | Hand, from the private vault review file `interim/review_bowls.csv` | `build.bowls.load_bowls` |
| `rivalries.csv` | Curated well-known named FBS rivalries: a stable kebab `rivalry_id`, the current name, the title `article`, the two teams by CFBD canonical name, and optional season limits. `article` is `the` when titles read "of the {name}" (the Iron Bowl, the Little Brown Jug) and empty when the name stands alone: a coined or proper name (Bedlam, Floyd of Rosedale), a name after a person's possessive (Paul Bunyan's Axe), or a name that already starts with "The " (The Game), which must be empty. Only the first regular-season meeting of the pair in a season counts, and a conference championship game never does: the build skips the title games CFBD marks (2022 on) before taking the first meeting, so a title game played before the rivalry game, or instead of it, is not tagged; for earlier seasons a later rematch is not the rivalry game. Postseason meetings never count (D-13) | `rivalry_id, name, article, team_a, team_b, season_from, season_to` | Hand, edited at the 04.9 review. Naming rule: when a rivalry name is shared with another rivalry, the lesser-known game's name carries its team abbreviations in parentheses joined by an en dash, e.g. `Governor's Cup (UK–LOU)` | `build.rivalries.load_rivalries` |
| `crew_overrides.csv` | Hand-confirmed main-feed booth crews for telecasts 506 Sports does not list, plotted or unrated (every CFP national championship and other gaps), one row per crew member, each citing the public source that names the booth (04.3 D-01/D-02) | `cfbd_game_id, network_id, crew_position, person_id, role, reason, source_kind, source_name, source_url` | Hand, after the user accepts each proposal from the private vault draft (`interim/crew_overrides_draft.csv`), using the build's gap list `interim/review_crew_overrides.csv` | `build.crew_overrides.load_crew_overrides` |
| `second_source_network_accepts.csv` | One second-source row (Sports Media Watch, TV Ratings Guide, Awful Announcing or ESPN Press Room, by chart-row pointer) whose printed network differs from our main-feed network but whose figure belongs to our telecast anyway (04.19 D-06). Without a row the figure is held and listed in `interim/review_second_source_network.csv`. Pointer-only; `reason` is at most 80 characters | `source, season, pointer, reason` | Hand, from the network review file | `build.second_sources.load_network_accept_lines` |
| `second_source_gate_overrides.csv` | The user's recorded decision to load one (source, season) whose agreement gate logged more than 2 explained misses against Ratings Reference (04.19 D-02); `max_logged` (3-20) is the new cap. It never releases an unexplained miss. `reason` is at most 80 characters | `source, season, max_logged, reason` | Hand, after reviewing `interim/review_second_source_agreement.csv` | `build.second_sources.load_gate_overrides` |
| `venue_locations.csv` | Coordinates for the few venues whose CollegeFootballData.com `/venues` record lists none, keyed by CFBD venue id (a venue-keyed table, not game-level). It fills only a venue with no coordinates; it never overrides one CFBD gives. Each row cites a public page about the venue | `venue_id, lat, lon, source_url, note` | Hand, from a public page about each venue, at the 04.18 close-out | `build.venues.load_venue_locations` |
| `nfl_franchises.csv` | The 32 NFL franchises under one stable `franchise_id` across relocations and renames, with a display name per season range (D-14) | `franchise_id, season_from, season_to, display_name, nickname, note` | Hand, from public team histories | `nfl.reference.load_nfl_franchises` |
| `nfl_team_crosswalk.csv` | Season-ranged NFL team-name variants (nflverse abbreviations, 506/Ratings Reference/Wikipedia spellings, or `any`) mapped to a `franchise_id`; city-only names two teams share are never `any` rows (D-14) | `source, variant, franchise_id, season_from, season_to, note` | Hand, from the NFL build's unresolved-name review | `nfl.reference.load_nfl_team_crosswalk` |
| `nfl_stadiums.csv` | NFL venues outside the US and US neutral sites, keyed by stadium id (venue-keyed, not game-level); a stadium id absent here is unknown to the build | `stadium_id, stadium, country, source_url, note` | Hand, filled from the nflverse schedule review | `nfl.reference.load_nfl_stadiums` |
| `nfl_stadium_overrides.csv` | Pointer from one nflverse game to the venue it was really played at, for games nflverse files under the home team's own stadium id (2025 international games; a game-keyed pointer to a venue, with no crew or figure); applied ahead of nflverse's `stadium_id`, and every `stadium_id` must be a row in `nfl_stadiums.csv` | `nflverse_game_id, stadium_id, source_url, note` | Hand, each row citing a public page about the game or venue | `nfl.reference.load_nfl_stadium_overrides` |
| `nfl_networks.csv` | NFL network spellings per source mapped to a fixed network id set | `source, variant, network_id, note` | Hand | `nfl.reference.load_nfl_networks` |
| `nfl_lead_booth_overrides.csv` | Season-level lead-booth choice for a network group (`network_id` is a group id such as `espn_abc`), by `person_id`, when inference ties or is wrong (D-02); who leads a network's booth in a season is public and names-only | `season, network_id, person_id, reason, source_url` | Hand, each row citing a public source | `nfl.reference.load_nfl_lead_booth_overrides` |
| `nfl_booth_ranks.csv` | Published booth order per network group and season, hand-entered from a cited lineup release; rank 1 is also the flagship booth the build assigns to flagship-window games with no 506 crew (D-20); season-level, names only, no game key | `network, season, rank, pbp, analyst, source_url` | Hand, each row citing a public lineup release, confirmed by the user | `nfl.reference.load_nfl_booth_ranks` |
| `nfl_slot_networks.csv` | Which network holds each plain primetime slot (TNF, SNF, MNF) in a season; fills an upcoming NFL game's network only when no 506 page names one, shown as basis `slot`; season-level, no game key | `season, slot, network_id, source_url` | Hand, each row citing the Wikipedia season article (CC BY-SA 4.0), confirmed by the user | `nfl.upcoming.load_slot_networks` |
| `cfb_booth_ranks.csv` | Cited CFB booth order per network family (disney, fox, cbs, nbc) and CFBD season 2014-2026; rank is the published listing order (1 = lead, tier A; 2 = B; 3+ = Other); a `scope` row marks a conference-network lead (a conference network_id in the same family, never rank 1, tier Other, labeled "Lead <network> crew"); names resolve through people.csv; pages are hand-saved and read in a Claude session, never fetched and never committed; season-level, no game key | `family, season, rank, pbp, analyst, scope, source_url` | Hand, each row citing a public lineup page and confirmed by the user | `build.booth_ranks.load_cfb_booth_ranks` |
| `nfl_week_overrides.csv` | Pointer to the game a cited text source names as a week's Fox AGOTW or CBS national game (D-16); pointer-only, with no crew and no map image as a source | `season, week, network, nflverse_game_id, source_url, reason` | Hand, each row citing a text source | `nfl.reference.load_nfl_week_overrides` |
| `mlb_clubs.csv` | The 30 MLB clubs under one stable `club_id`, with league, division and a display name per season range (the Athletics' 2025 name change is a second range) | `club_id, league, division, season_from, season_to, display_name, nickname, note` | Hand, from public team histories | `mlb.reference.load_mlb_clubs` |
| `mlb_team_crosswalk.csv` | Season-ranged MLB team-name variants per source (506, Ratings Reference, Retrosheet, relay, Wikipedia, or `any`) mapped to a `club_id`; header only until the first collected data is reviewed | `source, variant, club_id, season_from, season_to, note` | Hand, from the MLB build's unresolved-name review | `mlb.reference.load_mlb_team_crosswalk` |
| `mlb_networks.csv` | 506 outlet spellings mapped to a fixed MLB network id and family; names only | `source, variant, network_id, family, note` | Hand, from the public outlet names | `mlb.reference.load_mlb_networks` |
| `mlb_booth_ranks.csv` | Published MLB booth order per network and season; season-level, names only, no game key; header only until seeded from cited sources | `network, season, rank, pbp, analyst, source_url` | Hand, each row citing a public lineup source | `mlb.reference.load_mlb_booth_ranks` |
| `mlb_postseason_map_overrides.csv` | Per-season correction of the round/league/outlet map, stored as data and never a fixed rule; not game-level; header only until the map review | `season, round, league, network_id, source_url` | Hand, each row citing a public page | `mlb.reference.load_mlb_postseason_map_overrides` |

## Rules every table here follows

- **NFL tables (999.4):** `nfl_week_overrides.csv` is pointer-only and every row cites a text source (D-16); `nfl_stadium_overrides.csv` is pointer-only (game to venue) and every row cites a public page; `nfl_lead_booth_overrides.csv` and `nfl_booth_ranks.csv` are season-level, with no game key. `nflverse_game_id` is a game key in `tests/test_reference_tables.py`, so no table may pair an NFL game with a person.
- **Names-only, never game-level (D-05; sole exception `crew_overrides.csv`, below):** `people.csv`, `people_reviewed.csv`,
  `team_crosswalk.csv`, and `networks.csv` describe people, teams, and
  networks in the abstract — never which crew called which game, a viewer
  figure, or a headline value.
- **Override tables are pointers, not data (D-06; sole exception `crew_overrides.csv`, below):** `game_overrides.csv`,
  `person_overrides.csv`, `primary_network_overrides.csv`, and
  `combined_figures.csv` identify *which* record a hand decision applies to
  (a CFBD game id, a 506 season/week/row pointer, a Ratings Reference record
  URL or slug) plus a short reason code — never the crew names, matchup
  text, or figures behind that decision. `bowls.csv` is keyed by CFBD game id
  and holds only public bowl names reviewed by hand, never CFBD notes text;
  empty names with `at_bowl=true` mean the name is unknown.
- **One documented exception (04.3 D-01):** `crew_overrides.csv` records a
  telecast's main-feed booth only when a public source (network press
  release, school game notes, or a reputable outlet; never 506 Sports) names
  it; every row carries that `source_url`, roles come from the source, and
  `tests/test_reference_tables.py` allow-lists exactly this one table.
  Vocabularies: `reason` is `no-506-listing | no-506-crew | correction`,
  `source_kind` is `press-release | school | outlet`, `role` is
  `pbp | analyst`, with exactly one `pbp` row per telecast. The override
  always wins, but when 506 lists a different booth and the row's reason is
  not `correction`, `booth-review build` prints a warning citing the row's
  line (without blocking): mark it `correction` if the source is right, or
  fix the row if 506 is.
- **`person_id` values are never renamed (D-01):** a later name change is
  recorded as a new variant on the same `person_id`, never a rewrite of the
  id itself, since ids appear in shareable site URLs.
- **No formula-like cells:** every reader rejects a cell beginning with `=`,
  `+`, `-`, `@`, a tab, or a carriage return — the same protection a
  spreadsheet needs against formula injection.
- **Every table is guarded by a test:** `tests/test_reference_tables.py`
  fails the build if an unrecognized `data/reference/*.csv` file appears, if
  a known file's header drifts from its column constant, if its loader
  can't read it, or if a header re-introduces a game-level column name.

## A note on `combined_figures.csv`'s 12 CFP national championship rows

All 12 CFP national championship game rows in `combined_figures.csv` (`reason`
`title-game`) carry `feeds,2` as a documented *lower bound*, not a precise
feed count. Neither Ratings Reference nor 506 Sports lists every alt-cast
feed a MegaCast championship actually ran; ESPN reports its championship
audience as a single multi-feed total, and Ratings Reference has back-filled
an explicit `cut: combined` claim for only 2 of these 12 records. Rather than
guess a precise number or single out the 2 records with an explicit claim
for different treatment than the other 10, this project treats all 12 alike:
flagged combined (one dot, correctly excluded from a single-feed
network-season comparison), with `feeds,2` standing in for "at least 2, true
count unknown" (User checkpoint decision, Phase 3 Plan 9 Task 3). See
`docs/known-gaps.md` for the same caveat in the public-facing gaps page.

## A note on `event_flags.csv`'s `yttv-disney-blackout-2025` row

That row's `source_url` cites the ESPN carriage-deal report
(<https://www.espn.com/espn/story/_/id/46969585/disney-reaches-new-deal-youtube-tv-ending-blackout>).
The user archived a copy of that page on 2026-09-26:
<https://web.archive.org/web/20260926202646/https://www.espn.com/espn/story/_/id/46969585/disney-reaches-new-deal-youtube-tv-ending-blackout>.
