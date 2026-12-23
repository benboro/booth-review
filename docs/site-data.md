# site-data.json: the Phase 4 contract

`site-data.json` is the one file the static site loads. It is built once,
server-side, from the joined Phase 3 tables, and the browser never talks to
CFBD, Ratings Reference, or 506 Sports — every request happens ahead of time,
during the build (see `AGENTS.md` § Website). This document, the pydantic
models in `src/booth_review/contract/models.py`, and the generated JSON
Schema at `docs/site-data.schema.json` are the same contract described three
ways; `tests/test_contract.py` proves the schema file and the models never
drift apart.

This contract is fixed before any join code exists (D-14), so Phase 4 can
start building the site against `tests/fixtures/contract/site-data.fixture.json`
immediately, in parallel with Phase 3's real joins.

## Layout: columnar, index-aligned, index-referenced

`site-data.json` is **one versioned columnar JSON file** (D-13), not an array
of per-telecast objects:

- `schema_version` — the contract version (currently `"2.12.0"`). See
  Versioning below.
- `generated_at` — ISO UTC time of the newest change to a collected input (the
  newest manifest entry whose content differs from the previous one for the same
  cached file). The same inputs always give the same value, so a rebuild with
  nothing new produces identical files. It no longer means wall-clock build time;
  no site code reads it.
- `freshness` — `{ season, crews_through_week, viewership_through_week }`,
  the two SITE-14 freshness stamps.
- `lookups` — small tables (`teams`, `networks`, `people`, `publishers`,
  `flags`, `conferences`) that `telecasts` columns reference **by integer
  index**, so a team, network, person, publisher, flag, or conference name
  is stored once, not once per telecast.
- `telecasts` — the `TelecastColumns` object: **one array per display
  field**, every array the same length `N`. Index `i` across every array
  describes one telecast — one plotted dot. `telecasts.season[3]`,
  `telecasts.away_team[3]`, and `telecasts.viewers[3]` all describe the same
  telecast.
- `coverage` — one row per `(season, network)` plus a season-total row
  (`network` null), the SITE-16 coverage table.

A consumer never needs to reassemble per-telecast objects to plot the chart:
Plotly.js reads `telecasts.viewers`, `telecasts.excitement`, and
`telecasts.network` (mapped to a color through `lookups.networks`) directly
as parallel arrays.

## Every main-feed game with a resolved network ships

Every main-feed game whose network resolved appears in one of two blocks (04.13 D-13).
Games with a figure JOIN-04's headline rule resolved on the main broadcast feed go in
`telecasts`, with the rules unchanged (D-10). Games with no public viewer figure go in
`telecasts_unrated`, a slim block of display fields only. Rated rows come first; the
client appends the unrated block after the rated one, so an unrated game's merged index
is the rated count plus its own index. An alt-cast-only or Spanish-language feed's own
figure is kept in the build's processed tables but never makes a game rated in v1, so
such a game ships as unrated (cause `none`). A game whose network did not resolve ships
in neither block, and the contract rejects an unrated row whose network is `unmapped`.

A game ships once. When a game has more than one rated row, the first by date, kickoff
and telecast ships and the build summary counts the rows it dropped
(`plotted_duplicates_dropped`). When a game has a rated row, that row wins and no unrated row of the
game ships. Otherwise the first unrated main-feed telecast of the game, by date, kickoff
and telecast, ships, and the build summary counts the rows it dropped. The contract
rejects a payload in which a game's date, away team and home team appear more than once
across `telecasts` and `telecasts_unrated`. This is a stricter check, not a change of
shape, so the schema version stays the same.

### `telecasts_unrated`

One list per display field, index-aligned like `telecasts`. Each field has the same
meaning as the `telecasts` field of the same name: `season`, `date`, `kickoff`,
`time_slot`, `away_team`, `home_team`, `neutral`, `away_points`, `home_points`,
`overtimes`, `away_rank`, `home_rank`, `network`, `outlets`, `s506_url`, `crew_source_url`,
`crew_source_label`, `excitement`, `home_spread`, `crew`, `game_type`, `playoff_round`,
`home_conference`, `away_conference`, `bowl`, `rivalry`, `place`, `booth`, `week`. The rated-only fields
`viewers`, `measurement_type`, `publisher`, `source_url`, `rr_urls`, `flags`, and
`combined_feeds` are absent, and so is any game or telecast id (SITE-19, CFBD terms).
The block rejects any column it does not declare.

`cause` says why the game has no figure, as one of four values; the wording lives in
the client, never in the data:

- `rarely_rated`: the game's network is flagged rarely rated by hand in
  `data/reference/network_rarity.csv`.
- `pending`: a current-season game at or after `freshness.viewership_through_week`, a
  postseason game after every regular week, or any current-season game when that stamp
  is null.
- `rr_dip`: a 2021 to 2024 game on a network not flagged rarely rated.
- `none`: anything else, including a game whose only figure is an alt-feed figure.

### `telecasts_scheduled`

Phase 18's This weekend tab. One list per display field, index-aligned like the other
blocks: `season`, `date`, `kickoff`, `time_slot`, `away_team`, `home_team`, `neutral`,
`away_rank`, `home_rank`, `network`, `outlets`, `crew`, `crew_source_url`,
`crew_source_label`, `home_conference`, `away_conference`, `place`, `week`, `rivalry`,
`game_type`, `playoff_round`, `bowl`. Each has the meaning of the same-named `telecasts` field, with these differences:

- A row is an unplayed FBS-involving game of the current season (regular season, or
  postseason in the Bowls week), in weeks up to and including the current weekend, that has no shipped telecast row (a game in
  `telecasts` or `telecasts_unrated` never appears here; the contract rejects a game in
  more than one block, count only).
- Selection as built (`build/weekend.py`, `build/site_data.py`): the current weekend is
  the first numbered week whose last FBS-involving kickoff plus 4 hours is after the
  build time (`generated_at`, the input stamp), never CFBD's `completed` flag; after the
  last numbered week it is the Bowls week (`"B"`) when the season has FBS postseason
  games, else the last numbered week. Rows are the season's FBS-involving games in weeks
  up to and including it, so past weeks keep their unlisted games ("Crew not listed").
  Postseason games ship only once the Bowls week is current; other seasons never ship
  here. Rows sort by date,
  kickoff (nulls last), home team, away team.
- Rollover: the weekend advances on the first build whose inputs postdate the last
  game's kickoff plus 4 hours. In the job that is the first build after a games refresh
  following that time (the Sunday 18:00 full run's `/games` refresh), so the next
  week's grid appears with no user action.
- `network` is an index into `lookups.networks` or null. Null means Network TBA, and the
  client puts the game in the Time TBA strip. The network comes from the CFBD media rows
  whose `mediaType` is `tv` or `web` only, never radio or mobile; a
  `data/reference/primary_network_overrides.csv` row for the game wins, as it does for
  telecasts.
- `kickoff` and `time_slot` are null together: a game with no time yet. When CFBD still
  lists a game at TBA but the week's Awful Announcing announcing-schedule post gives a
  clear ET time for it, that time fills `kickoff`; CFBD's own time always wins.
- `week` is never null here: a numbered week's label, or `"B"` for a postseason game in the Bowls week.
- `rivalry` follows the `telecasts.rivalry` rule (the first regular-season meeting of a
  curated rivalry's two teams in the season, resolved over every game of the season), so a
  rivalry game with no telecast row yet still carries its rivalry for This weekend.
- `game_type`, `playoff_round` and `bowl` follow the `telecasts` rules, so a postseason game
  with no telecast row yet still shows its bowl name tag and CFP mark on This weekend. Unlike
  `telecasts`, a scheduled postseason game with no `data/reference/bowls.csv` row (or one
  whose name is unknown) never fails the build: it ships a null `bowl`. A bowl named only by
  scheduled games still lands in `lookups.bowls` and `lookups.bowl_franchises`.
- `away_team` and `home_team` are null (TBD) only on a CFP game announced before its teams
  are set (2.12.0). CFBD lists a playoff game only once both teams are known, so each
  quarterfinal, semifinal and title game in `data/reference/cfp_slots.csv` (one hand-confirmed
  row per game: date, ET kickoff, network and outlets, CFBD venue id, bowl names, any seed
  already placed, and a booth once a network names one, each cited to its public page) ships
  here from the Bowls week on, with `game_type` `"playoff"`, its `playoff_round`, its bowl and
  `place`, and `neutral` true. A side already placed carries its team, its rank in the poll
  CFBD's postseason games take (the latest regular week's), and its CFBD
  conference. A slot stops shipping once CFBD lists a playoff game of the same season and
  round at the same venue. The Bowls week's `end` in `lookups.weeks` runs to the Sunday after
  the last slot, so the week holds them all. Two TBD rows on one date are told apart by
  kickoff and venue in the repeated-game check. The client shows a null side as team and
  conference "TBD", which no School or Conference pick matches.
- `crew` is empty unless the user has imported an ESPN Press Room page whose booth names
  this game on the game's own CFBD network, in the ESPN family (18-13 F7). Then it lists
  that booth (main feed; the first name is play-by-play), and `crew_source_url` (the
  page's canonical URL) and `crew_source_label` (`ESPN Press Room`) are set; both are
  null for an empty crew, and the contract rejects one without the others. Once 506 lists
  the game it moves to `telecasts_unrated`, where a 506 crew outranks the backup booth.
  In the current season the same booth also fills an unplotted telecast 506 listed with no
  crew, so the precedence (override > 506 and Awful Announcing > ESPN Press Room) holds
  for upcoming games.
- `crew_source_label` may also be `Awful Announcing`, with `crew_source_url` the exact
  announcing-schedule post, on a scheduled row or on an unrated or played telecast whose
  crew came from that post. A scheduled row's label follows its source, so an Awful
  Announcing booth is credited to Awful Announcing and an ESPN one to ESPN Press Room.
- No booth, cause, points, spread or excitement ships, since the game has none by
  definition, and no game or telecast id or completed flag does either (CFBD display
  fields only). The block rejects any column it does not declare.

The This weekend view shows CFBD display fields (teams, kickoffs, ranks, conferences,
neutral flag, TV network) in the interactive chart under CFBD's 2026-09-25 confirmation,
credited "Data provided by CollegeFootballData.com"; no downloadable file carries them.
Build counts gain `scheduled_games` and `scheduled_network_unmapped` (numbers only).
`freshness.weekend` is built from manifest lines: "Schedule updated" is the newest
change to the CFBD games or media cache, the 506 stamp is that week's page save time,
and the ESPN Press Room stamp is that week's commentators page save time.

## Field-by-field contract

Every field below is a `telecasts.<name>` array of length `N`. "Null rule"
describes when the value is `null` instead of coerced to a placeholder like
`0` or `""` — missing stays missing end to end (D-11, FLAG-04).

| Field | Type | Null rule | Serves |
|---|---|---|---|
| `season` | int | never null | SITE-06 |
| `date` | str, ET calendar date, `YYYY-MM-DD` | never null | SITE-04, SITE-06 |
| `kickoff` | str \| null, ET ISO datetime with UTC offset | 506's listed time, else CFBD's, else Awful Announcing's; null when kickoff time is unknown | SITE-04 |
| `time_slot` | `"noon"` \| `"afternoon"` \| `"prime"` \| `"late"` \| null | null exactly when `kickoff` is null | SITE-11 |
| `away_team` | int, index into `lookups.teams` | never null | SITE-01, SITE-09 |
| `home_team` | int, index into `lookups.teams` | never null | SITE-01, SITE-09 |
| `neutral` | bool | never null | SITE-04 |
| `away_points` | int \| null | null before/if a final score isn't known | SITE-04 |
| `home_points` | int \| null | null before/if a final score isn't known | SITE-04 |
| `overtimes` | int \| null. Overtimes from CFBD's per-period line scores (entries past the fourth quarter): 0 for regulation (zero-filled extra entries after an untied fourth quarter count as regulation), 1 for "went to overtime" (CFBD's 2026 data folds every overtime period into one entry, so 1 can mean several), and 2 or more only when CFBD lists the periods one by one. The Crews game lists show it after the score as "OT" or "2OT"; null shows the bare score, like regulation | null without a final score, or when the line scores are missing, shorter than four periods, a different count per team, not all integers, don't add up to the final score, or show overtime after an untied fourth quarter | Crews score column |
| `away_rank` | int \| null | null when that team is unranked | SITE-04 |
| `home_rank` | int \| null | null when that team is unranked | SITE-04 |
| `network` | int, index into `lookups.networks` | never null; the primary network (rights holder, JOIN-06) | SITE-01, SITE-04 |
| `outlets` | list[int], indexes into `lookups.networks` | never null; the full outlet list (JOIN-06), including `network` | SITE-04 |
| `viewers` | int, must be `> 0` | never null; a telecast with no headline figure isn't a row at all | SITE-01 |
| `measurement_type` | `"nielsen"` \| `"nielsen_adobe"` \| `"unknown"` | never null | FLAG-02, SITE-04 |
| `publisher` | int \| null, index into `lookups.publishers` | null when the figure's first publisher isn't known | SITE-17 |
| `source_url` | str \| null | null when the figure's original source URL isn't known | SITE-05, SITE-17 |
| `rr_urls` | list[str]; non-empty for Ratings Reference figures, empty for second-source figures | every merged Ratings Reference record URL for this telecast (JOIN-05); a duplicate-record merge keeps both | SITE-05 |
| `figure_source` | `"rr"` \| `"smw"` \| `"tvrg"` \| `"aa"` \| `"espnpr"`; rated block only | never null; which source the headline figure came from (04.19 D-16). `rr_urls` is non-empty exactly when this is `rr`. For any other value `source_url` must be an https URL on that source's own host and `publisher` must be set (the name comes from `lookups.publishers`). Our own provenance label, not a CFBD field | SITE-05, SRC-06 |
| `s506_url` | str \| null | null when no 506 page is linked | SITE-05 |
| `crew_source_url` | str \| null, http(s) URL with a host, never 506 Sports | null for a 506 crew, including one a `crew_overrides.csv` row only confirms; set only with `crew_source_label` when the shown crew comes from `crew_overrides.csv` instead of 506 (a patch, correction, or differing crew; the crew's own cited source), and then `crew` lists at least one main-feed entry | SITE-32 |
| `crew_source_label` | str \| null, non-empty, at most 60 characters, no `<` or `>` | null for a 506 crew; a short public label for the cited source, set only with `crew_source_url` (the same rule the `crew_overrides.csv` loader applies to `source_name`) | SITE-32 |
| `excitement` | float \| null | null when CFBD's `excitementIndex` is missing — **never coerced to 0** (FLAG-04) | SITE-03, SITE-04 |
| `home_spread` | float \| null. Closing spread from the home team's side, CFBD sign (negative = home favored, positive = away favored, 0 = pick'em). Consensus provider first, else the most frequent provider | null when the closing spread isn't known | SITE-40, SITE-43 |
| `flags` | list[int], indexes into `lookups.flags` | empty list when no flag applies | SITE-04, FLAG-01, FLAG-02, FLAG-03, FLAG-04 |
| `combined_feeds` | int \| null, `>= 2` when set | null unless this figure combines viewers across feeds (D-08) | SITE-04 |
| `crew` | list of `{person, role, feed}` | empty list when no crew is known; each entry's `person` is an index into `lookups.people` | SITE-04, SITE-07, SITE-10 |
| `game_type` | `"regular"` \| `"bowl"` \| `"playoff"` | never null | SITE-21, SITE-24, SITE-25 |
| `playoff_round` | `"first_round"` \| `"quarterfinal"` \| `"semifinal"` \| `"championship"` \| null | null unless `game_type` is `"playoff"`, in which case it holds the CFP round when CFBD's own `playoff.round` value (or, while CFBD leaves its `playoff` object empty, the round its game notes name) is one of these four; an unrecognized round string is also null | SITE-24, SITE-25 |
| `home_conference` | int \| null, index into `lookups.conferences` | null when CFBD reports no conference for the home side (e.g. some FCS opponents) | SITE-21, SITE-25 |
| `away_conference` | int \| null, index into `lookups.conferences` | null when CFBD reports no conference for the away side | SITE-21, SITE-25 |
| `bowl` | int \| null, index into `lookups.bowls` | non-null only for a game played at a named bowl; never set on a regular-season game; display name only, the raw CFBD note never ships | SITE-30 |
| `rivalry` | int \| null, index into `lookups.rivalries` | non-null only on a regular-season game that is the first meeting of a curated rivalry's two teams in that season, not counting conference championship games; a conference championship game (marked by CFBD from 2022 on, so null even when it comes before the rivalry game or is the only meeting) or a postseason meeting is null, and for earlier seasons a later rematch is null; resolved at build time from `data/reference/rivalries.csv`. The build reads CFBD's private game notes only as a yes/no test for a title game; no notes text ships | SITE-45 |
| `place` | int \| null, index into `lookups.venues` | the game's own CFBD venue, so a neutral-site game sits at the venue's location, never the home team's city; null when the game has no venue id, its venue is missing from CFBD's venue list, or the venue has no coordinates (never guessed, never the home stadium; 04.18 D-16) | SITE-71 |
| `booth` | int \| null, index into `lookups.booths` | the game's CFB booth tier for its network family and season (Phase 10); null when the game has no booth tier. Present in both blocks, so an unrated lead game keeps its tier | BOOTH-04 |
| `week` | string \| null, a `lookups.weeks` label | the game's own week from its CFBD week, the label the This weekend tab files it under; null outside the schedule's season and for non-FBS games; an FBS postseason game carries `"B"`, the Bowls week. A Labor Day Monday game keeps its week (`"1"`) even though its date falls in the next week's Monday-to-Sunday span, so the tab never relies on the date span alone (18-13). Present in all three blocks; the contract rejects a label that is not in `lookups.weeks` | Phase 18 |

### `time_slot` boundaries

`time_slot` is derived from `kickoff`'s ET local time (D-20/D-26):

- **`noon`** — kickoff from **05:00** up to (but not including) **14:00** ET.
- **`afternoon`** — kickoff from **14:00** up to (but not including) **18:00** ET.
- **`prime`** — kickoff from **18:00** up to (but not including) **22:00** ET.
- **`late`** ("After dark") — kickoff at **22:00** ET or later, plus
  **00:00–04:59** ET for a game that kicks off after midnight (e.g. a Hawaii
  home game) — that game is an after-dark game, not "noon".
- **`null`** — kickoff time is unknown (`kickoff` is also null in this case).

### Crew role and feed

Each `crew` entry is `{ person: int, role, feed }`:

- **`role`** is `"pbp"`, `"analyst"`, or `"unknown"`. Sideline reporters are
  role `"unknown"` (out of scope as a filterable role, D-04) rather than a
  fourth role value; they're still linked to the telecast and searchable by
  name.
- **`feed`** is `"main"`, `"alt"`, or `"spanish"`. An alt-cast person on a
  combined figure (`combined_feeds` set) keeps feed `"alt"` so the person
  and role filters can include or exclude them (D-08) even though the dot
  itself is credited to the main-feed booth.

### Lookup tables (`lookups`)

- **`teams`**: `{ name }`.
- **`networks`**: `{ id, name, family }` — `family` groups a network's
  color (for example `"disney"`, `"fox"`, `"cbs"`, `"nbc"`, `"conference"`,
  `"other"`) for the at-most-8-color, colorblind-safe palette (SITE-01).
- **`people`**: `{ id, name, variants, usual_role }` — `id` is the D-01
  `person_id` slug, `variants` lists every name string seen for that person
  (canonical included), and `usual_role` is the D-03 inferred default.
- **`publishers`**: a flat list of publisher display names (SITE-17).
- **`flags`**: `{ id, kind, label, source_url }` — `kind` is `"era"`,
  `"event"`, `"measurement"`, `"model_break"`, or `"combined"`; `source_url`
  is null when a flag has no single citable source.
- **`bowls`**: `{ name, core, franchise }` — `name` is the official bowl name for that season with sponsor, `core` is the core bowl name and is always a substring of `name` (D-17/D-19). Never a raw CFBD note. `franchise` is an index into `bowl_franchises`, and `core` is always the franchise's `name` or one of its `former` names.
- **`bowl_franchises`**: `{ slug, name, former }` — a bowl franchise from the hand-checked `franchise` column of `data/reference/bowls.csv`; `name` is the latest core name and must be the `core` of one of the franchise's `lookups.bowls` entries, `former` the older core names oldest first, for search only; `slug` is a permanent URL value (SITE-44, 04.9 D-07). Franchise and rivalry `name`s are distinct across both lists, compared case-insensitively, so no two Game rows share a label. `name` and `former` are derived from every shipped postseason game, rated or not (04.13 D-14), so a bowl's latest core name and its older core names reflect unrated games too.
- **`rivalries`**: `{ slug, name, article, teams }` — a curated rivalry from `data/reference/rivalries.csv` with at least one shipped game, rated, unrated or scheduled; `article` is `"the"` when titles read "of the {name}" (the Iron Bowl) and null when the name stands alone (Bedlam, Paul Bunyan's Axe) or already starts with "The " (The Game), which must be null; `teams` are two ascending indexes into `lookups.teams` (SITE-45). Franchise and rivalry slugs share one namespace with the four reserved CFP slugs (`cfp-national-championship`, `cfp-semifinal`, `cfp-quarterfinal`, `cfp-first-round`).
- **`venues`**: `{ name, city, state, country, lat, lon }` — a venue that at least one shipped game (rated or unrated) was played at and that has coordinates, in ascending CFBD venue id order; every row is referenced by some game's `place` (the contract rejects an unreferenced row), so no standalone venue table ships. `city`, `state` and `country` are null when CFBD has no value (`state` is null abroad); `country` is CFBD's country code; `lat` and `lon` are rounded to 4 decimals (SITE-71, 04.18).
- **`booths`**: `{ family, season, pbp, analyst, rank, tier, lead_network }` — a CFB booth some shipped game belongs to, sorted by family, season and play-by-play person. `family` is `disney`, `fox`, `cbs` or `nbc`; `pbp` and `analyst` index `lookups.people` (the booth is keyed by its play-by-play voice and stores the regular analyst; `analyst` is null when none is on record or the regular analyst is on no shipped crew row); `rank` is the published rank (null for an unlisted booth or an unranked conference lead); `tier` is `a` (rank 1), `b` (rank 2) or `other`; `lead_network` indexes `lookups.networks` and is set only for a conference-network lead, which is always tier `other`. The contract rejects a game whose booth family differs from its network's family or whose booth season differs from its season, a tier that does not match its rank, a second `a` or `b` booth for one family and season, a duplicate (family, season, pbp), and a booth no game references. No game or telecast ids or counts ship (Phase 10).
- **`conferences`**: `{ name, is_fbs }` — one entry per distinct conference
  name that appears as a plotted telecast's `home_conference` or
  `away_conference` (D-09). `name` is CFBD's own per-game conference string
  for that team in that season, so a team that changes conference (USC:
  Pac-12 through 2023, Big Ten from 2024) gets a different index in
  different seasons — no season-aware membership table is maintained here.
  `is_fbs` is `true` when any appearance of that conference name in the
  payload was on an FBS-classified side; the client's Conference filter
  lists only the `is_fbs` entries plus "FBS Independents" (D-10), while the
  detail panel may still display any conference, FBS or not.

- **`weeks`**: `{ label, number, start, end }` — the current season's weeks for the This
  weekend stepper (Phase 18). `start` is the Monday and `end` the Sunday (ISO dates, ET);
  labels are unique, and `start` is never after `end`. Empty when the build has no
  schedule. When the season has FBS postseason games, the last entry is the Bowls week:
  label `"B"` (506's postseason label), `number` one past the last numbered week, from the
  Monday of the first postseason game's week to the Sunday of the last one's. The site
  shows it as "Bowls" on one page with no day tabs.

### `freshness`

`{ season, crews_through_week, viewership_through_week, weekend }` — the two SITE-14
stamps ("crews through Week N" and "viewership through Week N") for the
current in-season build. `crews_through_week` and `viewership_through_week`
are null before either has a value.

`weekend` (Phase 18) is null or `{ label, number, schedule_updated_at, crews_506_saved_at,
crews_espnpr_saved_at, espnpr_week }`: the week the This weekend tab opens on (its `label`
must be a label in `lookups.weeks`) and when each source last landed. The timestamps are
ISO UTC strings (`YYYY-MM-DDTHH:MM:SSZ`) or null; the client formats them in ET, and the
file carries no wall clock of its own.

### `coverage`

One `CoverageRow` per `(season, network)`, plus one season-total row per
season with `network` null: `season`, `network`, `rated_telecasts`,
`matched_game`, `matched_crew`, `matched_crew_patched` (how many of
`matched_crew` are hand-confirmed crews from `crew_overrides.csv`; never more
than `matched_crew`), `matched_crew_backup` (how many of `matched_crew` took
their crew from a hand-saved ESPN Press Room page because neither 506 nor
`crew_overrides.csv` listed one, 04.19 D-13; never negative, and
`matched_crew_patched + matched_crew_backup` is never more than `matched_crew`),
`matched_crew_aa` (how many of `matched_crew` show an Awful Announcing crew: a
fill of a telecast 506 left crew-less, or a newer or superset AA booth that
replaced 506's, Phase 27; never negative, and `matched_crew_patched +
matched_crew_backup + matched_crew_aa` is never more than `matched_crew`, so
the remainder is exactly the 506-sourced crews),
`match_rate` (null when there's nothing to
divide), `headline_present`, `excitement_present`, `spread_present` (telecasts whose game has a closing spread),
`duplicate_merges`, `combined_figures`, and `publisher_counts` (a
publisher-name-to-count map). This is AUDIT-01's table, exposed to the site
for SITE-16.

## Display fields only — no bulk CFBD data (SITE-19)

Every model in `contract/models.py` sets `extra="forbid"`: a payload with
any field not listed above — a CFBD classification, a per-game raw venue string,
`homeWinProbability`, or any other bulk field the chart doesn't show — fails
validation instead of shipping. `SITE_DATA_FIELDS` (in `models.py`) is the
literal allowlist of `telecasts` column names the real build (Plan 11) is
allowed to write. There is no bulk download of this file's contents beyond
what the chart displays, and the CFBD key never appears anywhere in this
file or in the build output that produces it.

Per-game conference names are the one CFBD field this contract now displays
(`home_conference`/`away_conference` via `lookups.conferences`): the detail
panel shows them as conference logos for the game's season, with the name as
alt text, and as the name in text where there is no logo (e.g. "[Pac-12 logo]
vs. Big Sky", Phase 28; no schema change), and they drive the Conference
filter (D-09, SITE-21), under CFBD's 2026-09-25 approval to use its fields
in the interactive chart. `home_classification`/`away_classification`, the
raw CFBD `playoff` object, the per-game raw `venue` string, and win probability still never ship —
only their derived, display-safe outputs (`game_type`, `playoff_round`, the
`is_fbs` flag) do. Venues ship only as the `lookups.venues` display table that
each game's `place` index references: just the venues shipped games were played
at, with their coordinates, for the Map (CFBD fields shown in the chart,
confirmed 2026-09-25).

`home_spread` is shown in the chart (the winner's line in the tooltip and modal, and the Spread axis), so it is a display field; the raw CFBD `spread` column name stays on the test guard's banned list.

Unrated rows carry the same display-only CFBD fields as rated rows (`excitement`, `home_spread`, scores, ranks, and conferences). Each one is shown in the chart, as an x position, in the tooltip, or in the detail panel, under CFBD's 2026-09-25 approval to use its fields in the interactive chart. There is still no bulk download.

## Versioning

`schema_version` follows a simple two-tier rule:

- **Adding a field, or adding a new value to an existing enum/Literal**,
  bumps the **minor** version — for example, `1.0.0` → `1.1.0` added
  `game_type`, `playoff_round`, `home_conference`, `away_conference`, and
  `lookups.conferences` (D-09/D-17); `1.1.0` → `1.2.0` added the `late`
  time_slot value (D-20); `1.2.0` -> `1.3.0` added `lookups.bowls` and
  `telecasts.bowl` (D-19); `1.3.0` -> `1.4.0` added `telecasts.crew_source_url`,
  `telecasts.crew_source_label` (SITE-32, 04.3 D-11) and
  `coverage[].matched_crew_patched` (AUDIT-04, D-13); `1.4.0 -> 1.5.0` added
  `telecasts.home_spread` (SITE-40, 04.6 D-08); minor bump, additive;
  `1.5.0 -> 2.0.0` removed `telecasts.pregame` (the client derives the Spread axis
  from `home_spread`) and renamed `coverage[].pregame_present` to `spread_present`
  (SITE-43, 04.8 D-01/D-02); a major bump because a field was removed;
  `2.0.0 -> 2.1.0` added `lookups.bowl_franchises`, `lookups.bowls[].franchise`, `lookups.rivalries` (with each rivalry's title `article`), and `telecasts.rivalry` (SITE-44, SITE-45, 04.9 D-16); minor bump, additive;
  `2.1.0 -> 2.2.0` added the `telecasts_unrated` block with its `cause` enum (SITE-51, 04.13 D-16); minor bump, additive;
  `2.2.0 -> 2.3.0` added `lookups.venues` and the per-game `place` index in both blocks (SITE-71, 04.18); minor bump, additive;
  `2.3.0 -> 2.4.0` added `telecasts.figure_source` and allowed empty `rr_urls` for second-source figures (SRC-06, 04.19); minor bump;
  `2.4.0 -> 2.5.0` added coverage `matched_crew_backup` (SRC-09, 04.19); minor bump;
  `2.5.0 -> 2.6.0`: `lookups.booths` and `telecasts[_unrated].booth` (Phase 10 CFB booth tiers; additive);
  `2.6.0 -> 2.7.0`: the `telecasts_scheduled` block, `lookups.weeks`, `freshness.weekend` and the per-game `week` label in all three blocks (Phase 18 This weekend tab; additive);
  `2.7.0 -> 2.8.0` added coverage `matched_crew_aa` (Phase 27 AA crews, review WR-05); minor bump, additive;
  `2.8.0 -> 2.9.0` added `telecasts_scheduled.rivalry` (This weekend rivalry icon), so a scheduled rivalry game is tagged like a telecast and `lookups.rivalries` counts scheduled games; minor bump, additive;
  `2.9.0 -> 2.10.0` added `telecasts[_unrated].overtimes` (the Crews score column, 2026-11-11); minor bump, additive;
  `2.10.0 -> 2.11.0` added `telecasts_scheduled.game_type`, `.playoff_round` and `.bowl` (This weekend bowl name tags and CFP marks, 2026-12-17), so `lookups.bowls` and `lookups.bowl_franchises` count scheduled postseason games; minor bump, additive;
  `2.11.0 -> 2.12.0` allowed a null (TBD) `telecasts_scheduled.away_team` and `.home_team` on a CFP game announced before its teams are set (`data/reference/cfp_slots.csv`, 2026-12-17); minor bump, a loosened constraint like 2.4.0's empty `rr_urls`.
- **Removing a field, renaming a field, or changing a field's type**
  (including narrowing an enum) bumps the **major** version (`1.0.0` →
  `2.0.0`).

Every change to `contract/models.py` regenerates `docs/site-data.schema.json`
by running:

```
uv run python -m booth_review.contract.schema
```

`tests/test_contract.py::test_schema_file_matches_models` fails the build if
the committed schema file and the current models ever disagree.

## Fixture

`tests/fixtures/contract/site-data.fixture.json` is a hand-written, fully
synthetic `SiteData` payload (invented teams, people, networks, and
publishers; `example.com` source URLs) that validates against these models.
Phase 4 can build the chart against this fixture immediately; Plan 11 later
validates the real build's output against the same models.

As of v1.1.0 the fixture also encodes: a USC-shaped conference change (the
team at index 0 plays in `home_conference`/`away_conference` index 4,
"Pac-12", in 2019 and index 0, "Big Ten", in 2025/2026); a bowl game at
telecast index 7 (a Saturday game with a prime-time kickoff, `game_type`
`"bowl"`); and a CFP semifinal at telecast index 5 (`game_type` `"playoff"`,
`playoff_round` `"semifinal"`).

As of v1.2.0 telecast index 2 has a 22:30 ET Saturday kickoff (`late`).

As of v1.3.0 telecast 7 (bowl) points at a sponsor-prefixed bowl and telecast 5 (CFP semifinal) at a sponsor-suffixed bowl; the CFP-not-at-a-bowl and unnamed-bowl cases are covered by route-mutated payloads in the e2e suite.

As of v1.4.0 telecast 3 (2021) carries a crew-source pair (a patched crew with no 506 listing). The fixture's 2021 coverage rows count it: the season-total row and the row for its network each have `matched_crew_patched` 1; every 2026 row has 0.

As of v2.0.0 there is no `pregame` column; the fixture's `home_spread` column is unchanged: `[-3.5, 7.0, -2.0, null, -1.0, -14.0, 5.5, -3.0, 6.5, -0.5, -2.5, 1.5]`. By telecast index: 0 home favorite won; 1 away favorite, home won (upset); 2 line but no final score; 3 no line; 4 home favorite won; 5 home favorite won; 6 away favorite, home won; 7 home favorite, away won; 8 away favorite won; 9 home favorite, away won; 10 tie (20-20); 11 away favorite won.

As of v2.1.0 the two bowls belong to franchises `harbor-bowl` (latest name Harbor Bowl, former name Bayside Bowl: a renamed bowl) and `summit-bowl` (hosting the telecast 5 CFP semifinal); `Lakeshore Rivalry` (Northfield-Lakeview, article `"the"`) tags telecasts 0 and 4; `The Bridge Game` (Stonebridge-Maplecrest, article null) tags telecast 11, while telecast 3 between the same teams (2021-12-04, neutral) is null: it stands for a conference-championship rematch whose regular-season meeting was not rated. The two-season rename itself is exercised with synthetic games in tests/test_named_games.py and tests/test_build_site_data.py.

As of v2.12.0 every fixture `telecasts_scheduled` row is `game_type` `"regular"` with a null `playoff_round` and `bowl` and both teams set; the postseason and TBD cases are exercised with synthetic games in tests.

As of v2.9.0 every fixture `telecasts_scheduled.rivalry` is null (no scheduled game is a rivalry meeting); the tagged case is exercised with synthetic games in tests.

As of v2.8.0 every fixture coverage row has `matched_crew_aa` 0.

As of v2.5.0 every fixture coverage row has `matched_crew_backup` 0.

As of v2.4.0 the fixture carries one Sports Media Watch figure: telecast 3 (2021-12-04) has `figure_source` `"smw"`, publisher "Sports Media Watch", an empty `rr_urls`, and a `sportsmediawatch.com` season-page `source_url`; every other row is `"rr"`.

As of v2.3.0 the fixture also carries nine fictional venues in `lookups.venues` (including a Honolulu venue, a Dublin venue, a Nassau venue and a neutral site) with a `place` index on every game; unrated 6 is the one game with `place` null.

As of v2.2.0 the fixture also holds 12 rated games and 8 unrated games (merged indexes 12 to 19; every excitement and signed-spread value sits strictly inside the rated range, so the Spread and Excitement axes do not move):

- unrated 0 (2019, net-b, crewless): no excitement and no spread, so it is n/a on both axes (the bottom-left corner); cause `none`.
- unrated 1 (2021): crewed with `morgan-ash`, a person on no rated game; cause `rr_dip`.
- unrated 2 (2021-10-30, Maplecrest at Stonebridge): the bridge-game's 2021 regular-season meeting, tagged with that rivalry; cause `rr_dip`. Rated telecast 3 stays untagged because it is a conference-championship rematch.
- unrated 3 (2021 bowl, network `net-e`): a postseason game with no bowl name; cause `rarely_rated`, which wins over `rr_dip`.
- unrated 4 (2021 bowl, net-b): a bowl named "Bayside Bowl", a former core name of the harbor-bowl franchise now used by a shipped game; cause `rr_dip`.
- unrated 5 (2025-08-30): before 2025's first rated game; cause `rarely_rated`.
- unrated 6 (2025, `net-e`, crewless): `net-e` carries only unrated games; cause `rarely_rated`.
- unrated 7 (2026-10-03): a current-season game not yet rated; cause `pending`.
