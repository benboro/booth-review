# booth-review

Which college football broadcasters get the best games? And after accounting for
the matchup, which ones draw more viewers?

booth-review joins public announcer listings, TV viewership figures, and game data
for FBS telecasts from 2014 on. The result is a static site with an interactive
scatter plot where each dot is one telecast, colored by network, and you can filter
by individual announcer across networks and seasons. The same site has an NFL view
(live since October 2026) and an MLB national-telecasts view (built, but switched off
in production behind `MLB_SITE_ENABLED`).

**Status:** live. A scheduled job in the private data repo collects new data, rebuilds
the tables and deploys the site. [`docs/methodology.md`](docs/methodology.md) explains
the analysis, [`docs/site-data.md`](docs/site-data.md) the data file the page loads, and
[`docs/LAUNCH.md`](docs/LAUNCH.md) the job and its switches. [`docs/PLAN.md`](docs/PLAN.md)
is the original feasibility study and build plan, kept for history.

## Data sources

| Source | Provides |
|---|---|
| [506 Sports](https://506sports.com/ncaaf.php) | Network and booth announcers for each game (pages saved by hand; never fetched) |
| [Ratings Reference](https://ratingsreference.com/league/cfb) | Viewership for each rated telecast |
| [CollegeFootballData.com](https://collegefootballdata.com) | Games, scores, betting lines, excitement |
| [Sports Media Watch](https://www.sportsmediawatch.com/college-football-tv-ratings/), [The TV Ratings Guide](https://www.thetvratingsguide.com), [Awful Announcing](https://awfulannouncing.com), [ESPN Press Room](https://espnpressroom.com) | Viewership figures Ratings Reference does not list, and backup crews |
| [nflverse](https://github.com/nflverse/nflverse-data), [Wikipedia](https://en.wikipedia.org), [Retrosheet](https://www.retrosheet.org) | NFL and MLB schedules, play-by-play and broadcast facts |

Viewership data comes from RatingsReference.com under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), with each figure's original
publisher credited alongside it. A figure from another source is credited to the page
it came from. [`data/README.md`](data/README.md) lists every source, its terms and how
it is collected; `AGENTS.md` holds the collection rules.

This repo holds code, documentation, and hand-maintained reference tables. It
doesn't hold the source data itself; [`data/README.md`](data/README.md) explains
what's committed and why. The website loads a pre-built data file and never calls
these sources.

## Setup

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv sync
cp .env.example .env   # then add your free CFBD API key
```

## Commands

Everything runs through one command, `uv run booth-review <group>`; add `--help` to
any group for its options.

| Group | What it does |
|---|---|
| `collect`, `refresh`, `budget` | Fetch and cache source data in the vault (robots.txt, pacing and the CFBD budget are applied here) |
| `import` | Bring hand-saved pages (506, Sports Media Watch, ESPN Press Room, Awful Announcing) into the vault |
| `build`, `nfl`, `mlb` | Rebuild the processed tables and the site data files from the vault |
| `site` | Assemble the static site into `dist/site` |
| `job`, `deploy` | What the scheduled job runs: collect, build, publish, email alerts |
| `audit`, `freeze`, `review` | Completeness checks, season freezes, and the team and people review tools |

The `collect`, `refresh`, `import`, `build`, `nfl`, `mlb`, `freeze` and `job` commands
commit and push the vault after writing to it; most take `--no-commit`. The `review`
tools leave their files uncommitted.

## Building the site

```bash
uv run booth-review build           # rebuild the processed tables and site-data.json
uv run booth-review site --fixture  # assemble dist/site from synthetic data (works in any clone)
uv run booth-review site            # assemble dist/site from the real data (needs the private vault)
uv run python -m http.server -d dist/site   # preview locally
```

Add `--nfl` or `--mlb` to `site` to include those views. `dist/` is gitignored. The
site loads only its own files (pages, scripts, styles, fonts, logos and the pre-built
`site-data.json`, `nfl-data.json` and `mlb-data.json`), never a request to CFBD,
Ratings Reference, 506 Sports or any other source.

## Checks

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy src
uv run pytest               # unit suite (add -n 4 to run it in parallel)
uv run pytest -m e2e -n 4   # browser suite; needs `uv run playwright install chromium`
```

CI runs the same checks on every pull request, with the browser suite split across
four shards.

## License

The code is MIT-licensed. The data isn't covered by that license: it belongs to
the sources above and is subject to their terms. Network logos under site/logos/ are trademarks of their owners and are not covered by the MIT license; site/logos/manifest.csv records each file's source and licence. The Roboto fonts under site/fonts/ are used under the SIL Open Font License 1.1 (the OFL-*.txt files beside them) and Latin Modern under the GUST Font License (GUST-FONT-LICENSE.txt).
