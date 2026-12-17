# Site design decisions

Design choices specific to this site. General style rules (typography, colour, chart
marks, tables, interaction) come from the owner's cross-project design brief; this file
records only where the site settles or applies them.

## Fonts

- The CSP forbids external font loading, so fonts are self-hosted from `site/fonts/`:
  Latin Modern Roman Demi 10 at weight 600 for every heading, Roboto 400/600 for body and
  UI, and Roboto Condensed 400 for plot-area text. Roboto and Roboto Condensed were picked
  2026-10-21 (Phase 12). Adding any other font file needs the owner's sign-off.
- The serif is Latin Modern Roman Demi 10, picked by the owner on 2026-10-27 (Phase 26
  sketch round 1b; CMU Serif Bold Non-extended was the runner-up). It replaces the earlier
  serif in every heading slot. Headings are 22px, the display title is 27px, and the phone
  site title is 20px, the sanctioned fifth size beside 12, 14, 22 and 27 (the earlier
  headings sat one step lower).
- Source: GUST's own `lm2.004otf.zip`
  (https://www.gust.org.pl/projects/e-foundry/latin-modern/download/lm2.004otf.zip),
  SHA-256 `5b0236051d3728be6616f1b274e3b910473875b5a3ef9382f0ef00384ddb161b`; the OTF
  inside (`lmromandemi10-regular.otf`) is
  `63b6f9528e6117c5b0c0b1992517696ae09d05e7ca3711df0e0409d9db6df32c`.
- Licence: GUST Font License 1.0, shipped beside the font as
  `site/fonts/GUST-FONT-LICENSE.txt` (SHA-256
  `5eb61bb836bb1845ef668717cb15b382e997748ce2629e4388cc5e4c3fa4e433`, stored with its
  published CRLF line endings). The footer credits Latin Modern under it.
- The shipped file is a subset: ASCII, U+00A0-017F, the en and em dashes, curly quotes,
  the ellipsis and U+02BB (323 codepoints, 23,560 bytes, SHA-256
  `667737468c8b2a50e4b0b2c07ed5a426f88e27655205fe17bc8e4cb3996da2c1`). Because the GUST
  licence asks that modified files be renamed, the family is "Latin Modern Demi Subset"
  inside the file; CSS calls it "Latin Modern Demi".
- Latin Modern has no okina (U+02BB, as in Hawaiʻi), so the subset aliases U+02BB to the
  U+2018 glyph. Four other codepoints (U+0138, U+0149, U+0166, U+0167) have no glyph in
  the source either; no team or person name uses them.
- `font-synthesis: none` is set, so a missing weight is never faked. The recipe that builds
  the subset is committed at `ops/fonts/` (offline; dev-only fonttools and brotli), and the
  data build checks every serif-slot name against the subset's glyphs and fails when one
  would fall back to another face.

## Layout

- Desktop-first: about 1440px is the design target and the phone is a constraint. A
  desktop enhancement is never cut because it has no phone equivalent; the phone gets a
  working, uncluttered version of it (2026-10-21).
- Layout direction A (Phase 12): a top filter bar and view tabs, with each table at full
  width below its chart. Rejected: a left filter rail, and Savant-style stacked sections.
- Light mode is the default. Dark mode is reached by the theme toggle at the top right
  of the header, optically centred on the header links (Phase 17).
- The CFB, NFL and MLB pages share one visual system.
- The NFL Team games legend's info button opens a centred modal (`dialog.info-modal`, the
  game panel's frame, close button, backdrop and Escape), not a note in the page flow: nine
  definitions are too many for a note beside the chart, and opening it must not move the page
  (user 2026-11-14). Its content follows the tab's toggle: the network notes with "Special
  games only" off, the nine category definitions with it on.
- The first NFL tab, Team games (the owner's pick of name, 2026-11-14, over Games, By network
  and TV slate), is every game by team; "Special games only", a checkbox
  in the module header tools like Crews' Per season, shows the old Special games tab. Links:
  the tab is the default view and writes no `view`; the toggle is `special=1`. A bare
  `?sport=nfl` opens with the toggle off, and the old tab's name, `view=special`, opens with
  it on.
- This weekend is the sixth CFB tab and the fifth NFL tab (NFL behind its site flag): a
  control row (week stepper, day tabs), the timeline grid, a collapsible Time TBA strip, the
  CFB ESPN+ and regional table (Date, Time, Game, Network, Booth; the date leads so a Bowls
  week that spans days reads row by row), a saved-at line (when the crews and the schedule were saved)
  and a source line that credits only the sources the sport uses. Nothing sits between the
  controls and the grid unless the reader needs it: the "crews not posted yet" note or the
  "no games match your picks" line (user 2026-11-14: the saved-at stamp above the grid was
  clutter, on both sports). Below 480px the grid becomes a list grouped by
  kickoff (Phase 18).
- Ground (Phase 26, owner's pick 2026-10-27, option c, green-gray): light page `#F5F7F6`,
  surface `#EBEFED`, rules `#DAE0DD` and `#C0C9C5`, land `#E8EDEA`, ink `#1E2321`, muted
  `#5A6460`, disabled `#8E9894`. The teal accent `#1B4F5C` stays. Dark is derived from the
  same hue: page `#191D1C`, surface `#212625`, ink `#E5EAE8`, muted `#9EA8A4`, rules `#333A38`
  and `#434B48`, accent `#68BACB`. The "no games" legend label has its own token,
  `--legend-none` (`#687270` light, 4.6:1; `#87918D` dark, 5.2:1). A dark page prints with the
  light tokens.
- Chrome is "Frame + recede" (the T3 sketch, picked 2026-10-27): an ink rule only under the
  title row, over the footer and on the top of panels, drawn at 2px (the owner's call: a
  1.5px border draws as 1px in Chromium); module borders, chips and segmented controls use
  the lightest 1px rule; a selected segment is a light fill with a 2px ink underline;
  panels and tooltips sit on the page colour with a 4px radius. Modules pad 20/24px (16px
  at 480px and under) with 32px between modules.
- Spacing and size exceptions the owner confirmed in the sketches: an 18px column gap in the
  legend, 10px legend marks, a 5px filter caret, and 2px lines.
- The header is one row at every width. From 481 to 767px it drops the Methodology and
  Coverage links (the footer nav carries them, as on a phone), and below 600px the title
  takes the 22px heading size and the sport-switch buttons half their side padding, so the
  27px title never wraps beside CFB, NFL and MLB (Phase 26 critique).
- Methodology tables sit in a `.table-scroll` box and long code strings wrap, so a static
  page never scrolls sideways on a phone (Phase 26 critique).
- The six view tabs stay on one row and scroll sideways inside their bar when the window is
  narrow, so the page never scrolls; the tab focus ring sits inside the tab so the bar does
  not clip it (Phase 18).

- The CFB game modal title sets each team's rank as a superscript before its name, with no
  "#" (notes 2026-11-02); the title's aria-label keeps the "#7 Michigan State" form. Other
  places (tables, tooltips, This weekend) still show "#7" at full size for now.

## Filters

- The CFB filter bar is a ledger (Phase 26, owner's pick 2026-10-27: the ledger line combined
  with grouped boxes). Entries are boxless: a small label over the value, in three groups
  with small sentence-case labels and a 1px column rule between them: Broadcast (Announcers,
  Networks, Booth, Role), Matchup (Conference, School, Game) and Calendar (Seasons, Kickoff,
  Bowls/Playoffs). Group widths are fixed at 40/30/30%, so the bar is one 82px row from
  1280px, two rows from 768px, three rows from 481px, and gone at 480px and under (the
  phone panel replaces it). A long pick truncates inside its entry and never moves a rule.
- Entry states: neutral (default word in ink), changed (the pick in the accent at 600 with a
  2px accent line), open (2px ink line), and greyed (`--disabled`, not-allowed). On This
  weekend the Calendar group and Game grey out. The value line reads a default word ("All",
  "Any"), the pick itself, the first pick plus a count ("Big Ten +1"), or "N people" in
  compare mode; the Seasons entry shows a range. The Networks entry lists the checked
  network names, not a count. The old reserved fit-measuring script (`toolbar-fit.js`) is
  retired because no bar is measured any more.
- The count line replaces the Phase 12 selection row, which is gone. It is one fixed-height
  band (32px from 1104px, two 32px rows below, one 24px line on a phone) with the count and
  its detail on the left and the actions on the right; "Clear all filters" is always last and
  anchored right, so nothing shifts. Person chips (shape key, name and ×) appear on the count
  line only in compare mode. With four or more people the toggles switch to short labels:
  Compare, Together and "Clear people"; the long accessible names are unchanged. The long
  labels show only from 1280px with three people or fewer.
- Legend chips are a colour mark plus a label with no outline: on is filled, off is an empty
  ring, no games is a dotted ring. The off and no-games labels reach 4.5:1.
- Phone: one "Filters (N changed)" button, a fixed one-line summary, and a Filters panel
  grouped Broadcast, Matchup and Calendar like the bar, so picks never push the page down.
  The people strip (chips, then Compare people, Called together and Clear selection) sits
  under the Announcers heading, and the changed-filter chips live in the panel as a fixed
  strip. A chip reads "Announcers: A, B" when it fits and "Announcers (2)", the filter name
  plus the count, when it would truncate or wrap; it never carries a middle dot.
- The sketch rounds were picked on 2026-10-27: round 3 chose the ledger line with grouping,
  and round 3b confirmed the 40/30/30 widths, the no-game label colours and the phone panel.
- A filter control takes the accent only once it differs from its default. With
  Announcer and School both picked, both controls are accented; untouched controls stay
  neutral (Phase 12).

- The NFL bar is the same ledger: Broadcast (Announcers 250px, Networks, Booths), Matchup
  (Team, Category) and Calendar (Seasons), 148px entries, and the same count line and phone
  panel. It is one row from 1200px (six entries need 1166px; it was 1024px before Networks was
  added) and Broadcast takes its own row below that (user 2026-11-14, over narrower entries
  that would have kept one row at 1024px). Networks is the CFB filter: the same
  family-nested list (tri-state family box, caret, counts, Only / All), the same value line
  (the checked network names, "None" for an empty pick) and the same `networks` link param,
  with "No network listed" (link id `tba`) as its own row for games with no network: a played
  game whose network is not in the data, or one not assigned yet. It does not say "Network TBA",
  This weekend's word for an unassigned upcoming game, because the first real case was a 2014
  game. NFL has no compare mode, so its count line never shows person or booth chips on desktop
  (the pick already shows its name); the phone Filters sheet keeps them in its people strip; MLB has no bar and takes the count line's chip shape, and its Matched games sits in the same module frame as CFB's (Phase 26).

## Copy

- No middle-dot meta strings (Phase 26, owner's call 2026-10-27). Lists join with commas,
  and a second clause follows a semicolon in lowercase (`Schedule: nflverse; crews: 506
  Sports; networks: Wikipedia (CC BY-SA 4.0)`). The footer links are spaced, the freshness
  line uses a semicolon, each credit sits on its own line, and page titles separate with a
  colon or hyphen.
- The one kept dot is the crew pair in a booth ("Fowler · Herbstreit"). Exactly three code
  spots use it (the crew separator, the booth line and the read-aloud replace), and a test
  fails on any other middle dot in site code or built pages.
- Dates in tooltips and panels follow AP style (`Sept.`, lowercase `pm`, no dot between
  parts), and a neutral-site or head-to-head pairing writes AP's `vs.` with the period
  (2026-11-02); a matchup that wraps breaks before its "at", "@" or "vs." (Matchup marks,
  2026-11-03). View code builds the page with `createElement` and `textContent`; a test fails on
  any `innerHTML`.
- Where a game was played (2026-11-02): both game modals put a location line right under the
  date for any game with a venue ("AT&T Stadium, Arlington, TX", with " (neutral site)" for a
  neutral or NFL international game, dropped when a named bowl line shows). Fixed-height or
  crowded cells (This weekend's timeline, Matched games) name a neutral site's city only in a
  "Played in Arlington, TX" tooltip; the roomy ESPN+ and regional table writes it inline in
  parentheses. A venue abroad names its country instead of a state (`site/modules/venue.js`).

## Tables

- A network logo stands alone in its cell. The network-family dot is shown only when
  there is no logo (Phase 13).
- A network whose logo changed shows the mark its game's season used (SEC Network+: the 2014
  mark through 2023, the 2024 mark after); a cell not tied to one season (a Crews row's network,
  the current weekend) shows the newest mark (user, 2026-11-16).
- The NFL team "season by season" table is the one table with vertical rules: a 1px
  `--muted` rule on the left of Thursday night, Fox AGOTW, Special games and Flexed, with
  trimmed spanner rules over "Solo slots" and "Sunday windows" (Silver Bulletin is the
  reference). Every other table keeps booktabs rules (Phase 17.1).
- With "Special games only" off the same table has one column per network family under a
  "Games by network" spanner, then Games (their sum) and Special games, with the same 1px
  rules before the first network, Games and Special games. A family the Networks filter turns
  off reads as a dash, as a chip-hidden category does. Its heads are short, so the table is as
  wide as its content rather than the module.
- A header with a tooltip gets a dotted underline in `--muted` and no icon (Phase 17.1).
- The CFB chart tooltip shows the primary network only; the other outlets are listed in the
  panel's "Also on" line, which never lists ESPN Radio, since a game with a primary network
  always has another broadcast (user 2026-11-09, superseding the 2026-10-24 every-outlet row).
- Crews tables (CFB, NFL, MLB): a click anywhere on a row, its names included, opens and
  closes its games; picking a crew is a small funnel button right after the names, shown on
  the row's hover or focus (always for any touch pointer, and while it is the active pick).
  The chevron stays on the row's first text line, its lowest point on that line's baseline,
  so it holds its place when a name wraps (user 2026-11-11).
- A Crews game list lines up under its row table, Matchup first, under the names (user
  2026-11-11). CFB and NFL: Date under Season (or Rank by season), Network under Network, and
  Excitement and Viewers ending under their averages. MLB, which has no Season or viewers
  column: Date in a fixed slot before Network, the crew under Network, Excitement ending
  under Excitement and Viewers under the last column. CFB lists put a marks column between
  Matchup and Date: rivalry, bowl, playoff trophy, the national championship emblem (the CFP
  football mark, title game only, beside the trophy) and the ranked-matchup star, then a Score
  column (away first, as in the matchup, with a muted "OT" / "2OT" after an overtime game)
  before Date, so the marks sit near the matchup (user 2026-11-11). NFL lists read Matchup |
  Date | Score | Network: the score starts right after the widest date (a `hug` column, with an
  88px slot before Network as the fallback), because a Score slot before Date took Matchup's
  room and wrapped most NFL matchups onto two lines (user 2026-11-11, option A); NFL overtime comes from play-by-play (so a playoff game's second overtime reads
  "2OT"), else the schedule's yes/no flag ("OT"). On a phone, a scored CFB or NFL game opens
  its third line with the score, then excitement. A CFB
  person row's games name the rest of the booth after the matchup, muted, instead of in a
  Crew column.

## Chart marks

- Viewer counts in tooltips, panels and other prose carry at most one decimal and no trailing
  zero ("220K", "1.1MM", "1MM"); tables keep their even one-decimal form ("220.0K"). The
  CFB prose form is `formatViewersProse` (`formatAudienceShort`); NFL and MLB use
  `formatMillionsProse`, which rounds exactly as their tables do and then drops the zero
  (26-10 sign-off).

- The CFB Bars and the NFL Special games bars have no value column at the right: the end
  markers carry each total, and the hover repeats it (notes 15; CFB Bars at the 26-10 sign-off). The bars rank by their bright part: the categories the chips
  show and the Category filter keeps in focus, or the matched games under a pick.
- The NFL Special games hover lists one row per shown category with games, keyed by
  the legend chip's colour dot, the count right-aligned in tabular semibold figures.
  International (any window) and Flexed cut across the categories, so they show only
  while every chip is on.
- Each NFL special-game category wears the colour of the network family that carries most
  of its games, on every NFL tab (user 2026-11-15): Fox AGOTW in FOX green, CBS late
  national in CBS gold, Sunday night in NBC pink, Monday night in ABC/ESPN blue. Thursday
  night (Prime Video), International and Other solo slot (NFL Network) are all Other, so
  they take three greys (dark, mid, light), kept over giving Thursday its own hue. Holiday,
  split almost evenly between FOX, CBS and NBC, keeps its olive, which no network uses.
  On Viewership, International's line uses triangle markers so it stays apart from Thursday's.
- The NFL all-games bars ("Special games only" off) are the CFB Bars' stacked bars
  (`stackedTraces` in `site/modules/bar-chart.js`), one group per network family in the shared
  family colour with the Bars' 3px page-colour gap between groups (2px on a phone), and no
  in-bar text. Inside a group the solid part is the network's special games and the light part
  (the family colour at 25%) its other games: the Bars' rated and unrated look, so solid always
  means the notable subset (user 2026-11-14, over special in a darker shade with the other
  games in the full colour, which turned NBC, ESPN and Other plum, navy and charcoal). A family
  is one group in one colour (user 2026-11-14). Rejected: the CFB channel shades, where ESPN's
  lighter blue read as "not special", and one piece per network in the family colour, whose
  small pieces vanish under the gaps on a phone. The hover
  names each network of a family ("ABC 4, ESPN 24") and each group's special games; it does not
  split them by category, which the toggle does. Groups follow the booth picker's order (Fox,
  CBS, NBC, ESPN/ABC), then Other, then No network listed, a pale neutral (the muted tone at 45% on
  the page) a clear step lighter than Other's grey, drawn in one tone whether special or not.
- The total marker sits on the bar's end, centred, on the all-games bars as on the Special
  games bars and the CFB Bars (user 2026-11-14: "They should be on the stacked bar"). A marker
  set past the end with a gap was tried and rejected. The cost is accepted: the marker covers
  the bar's last few games, which on a phone is the Other group; the hover and the season table
  still give those counts.
- The legend row with the toggle off: the family chips (the CFB legend's rules: a click turns
  the family on or off in the Networks filter, a double-click shows only it, a family with no
  games under the other filters is dotted), then a caption-sized key in neutral marks,
  "Special games" (solid) and "Not special" (light), then the info button. The key says
  "Not special", not "Other games", because Other is a network chip beside it.
- The all-games bars rank by special games (ties by name) while no filter narrows them,
  because every team then has about the same total. That is the Special games bars' order with
  every category chip on, so the rows keep their places when the toggle flips; a hidden
  category chip re-ranks the Special games bars only. Once Networks, Category, Announcers or
  Booths narrows the all-games bars they rank by their total. Team only
  fades the other teams' bars, as on the Special games bars. A faded row is drawn in tones
  mixed toward the page, not translucent, so piece borders never add up to a darker line.

- When a filter is active, lead stars take the same outline as the enlarged dots, at the
  same weight: dark in light mode, light in dark mode.
- Every star and compare shape keeps its whole border where marks overlap (notes
  2026-11-02): its casing, rim or ACCENT halo is a point drawn directly before it in the
  same trace, so a mark in front covers the border of the mark behind it instead of the
  borders merging into one outline.
- A game with no rating is an empty, open star, so the band shows through it (Phase 17).
  It stays empty when highlighted or when a filter outlines it: the highlight and the dot
  outline are larger open stars around it, never a filled halo or a background-coloured fill.
- CFB map dots are sized by games at the venue only: area is exactly proportional to
  games, with no minimum floor, and relative to the busiest venue in the filtered set, so
  narrowing a filter or picking an announcer rescales the dots. That venue is 20px across
  on desktop and 10px on a phone, and dots are drawn largest first. A dot under 12px gets an
  invisible 12px hit target so it stays hoverable (Phase 17.1).
- Under an announcer or crew pick, picked dots of every shape (circle, square, diamond,
  star) keep this size with no minimum, so none exceeds the maximum; they stand out only by
  their outline and the fading of the other dots. Only the picked dots and the key use the
  busiest picked venue as the reference. The other venues' dots keep their size from the
  map without the pick, where its busiest venue is at the maximum, and are drawn faded; they
  are never capped at the picked scale (Phase 17.1).
- The map key is one inline row at every width: circle, count, circle, count, circle,
  "N games", largest first, with no leaders and no nesting. Its circle sizes come from
  `venueDotSize` (desktop and phone) with the same busiest-venue reference as the dots, so
  its values change with the filters. The key shows size only; venue colours are always on
  (Phase 17.1).

- This weekend (user 2026-10-30): booth lines show full names (a last-word surname showed
  "III" and "Jr."), CFB rows put FOX, ABC, ESPN, NBC and CBS first and the rest in network
  precedence, and the four CFB lead booths get a 3px inset gold frame (`--lead-frame`, both
  themes; the ink hairline was hard to see in light mode, and 3px holds on CBS's gold-brown). The frame is inset because an outside
  outline hides under the sticky axis and row heads; a pick's heavier ring replaces it. Module
  subtitles sit on the title's baseline.
- A game played at a bowl on This weekend, CFP or not (user 2026-12-16 mockup), gets a 2px
  `--game-bowl` bronze frame at the cell's edge with a 1px page keyline inside it (bronze sits at
  1.7:1 on the dark theme's gold), drawn over the gold lead frame, which runs on 3px further in so
  it still shows. A rounded bronze name tag (12px semibold, `--game-bowl-ink` text: white light,
  page colour dark) with the bowl's core name straddles the bottom edge. Those cells are 48px
  with 8px under the booth line, and a day with one spaces sub-rows 57px apart so the tag's 8px
  hang never touches the row below (`--wk-event-cell-h` and `--wk-event-hang`, held equal to
  `weekend.js`'s constants by a render test). A game at a bowl with no `bowls.csv` name yet keeps
  the frame and height with no tag, so a CFP game at a bowl never looks like one away from a
  bowl. On a phone the tag sits in flow under the booth line, with no frame (the 4px family edge
  frames the row). Hover turns the frame ink. Scheduled postseason games (no telecast row yet)
  carry their type, round and bowl from contract 2.11.0, so they get the same marks.
- Every CFP game is on This weekend even before its teams are set (user 2026-12-17): an
  announced quarterfinal, semifinal or title game from `data/reference/cfp_slots.csv` reads
  "TBD vs. Utah" or "TBD vs. TBD" (conference "TBD" in the modal and hover card) with its bowl
  frame, name tag and CFP mark, until CFBD lists the game. TBS and truTV are timeline rows, so a
  TNT / TBS / truTV simulcast whose primary resolves to either still draws on the grid.
- Every CFP game on This weekend (user 2026-12-16), at a bowl or not, carries the official CFP
  football mark (the title-game emblem file, `title-mark.js#cfpMark`) in the corner slot the
  rivalry swords use: on the matchup line, or under the ranked badge on the booth line. A CFP
  game away from a bowl gets no frame or tag. On a known crew's deepened fill the mark uses the
  light-laced dark-theme file in both themes; elsewhere it follows the theme.
- The This weekend timeline is plain DOM, not a chart: rows follow network precedence in
  a 96px label column (network logos centred in it, user 2026-11-11: the round marks get
  equal room on both sides instead of a gap before the lane; the phone rows' 56px logo slot
  centres too), the time scale runs 80-120 px/hour (80, not the spec's 88,
  so a 15-hour day fits at 1440), cells are 44px tall on a 45px
  row pitch (a 1px gap between a network's sub-rows, the same as the rule between networks,
  user 2026-11-14), and there is no Now line (removed, user 2026-11-14), and a game's block is 3h30 long for CFB and 3h15 for NFL (Phase 18). A day
  narrower than the module (the 120 cap, or floor rounding) stretches its lane to the
  module edge and runs the hour ticks on to the lane's end or midnight, so the rules never
  stop mid-module; a longer day keeps its scroll width (v2.1 polish, 18-UI-REVIEW 9, 11).
- The NFL This weekend is one page per week (user 2026-11-09): no day tabs; the timeline runs
  one shared time axis with each day's network rows under a day heading (`.wk-dayband`, the
  phone group title's semibold sans, sticky left), in date order, so Thursday sits above
  Sunday above Monday. The map shows every game
  of the week, and the phone list titles each kickoff group with its day ("Thu. Nov. 12,
  8:15 pm"). An old `day=` link is dropped. CFB keeps its day tabs. The CFB Bowls week is the
  exception (user 2026-12-16): every bowl and playoff game on one page in the NFL's layout,
  a day heading per date and no day tabs, with the timeline in its own box capped at 70vh
  so the sticky time axis stays in view while the days scroll under it. Each day's heading
  sticks just under the axis while its rows pass (the next day's pushes it away), so rows cut
  off at the top always carry their date. The box opens at today's games, or the last day once
  every bowl is played, and keeps its place across rebuilds.
- A CFB day tab always shows a count: the day's games with no pick, its matches under a pick
  (Phase 24 sign-off). The count box keeps a min-width of one ch per character of the day's
  full count, so a pick's count never widens the tab or moves the next one. The legend chip row
  and the Matched games section hide under This weekend, as on Crews and the NFL page, and
  on the phone the empty chart-tools row goes too (v2.1 polish, 18-UI-REVIEW 4, 5, 7, 10).
- On a phone the Map also drops the chart-tools row (its concealed scatter controls and
  dead Reset zoom made a blank band above the map), the map box follows the map's own
  975:610 aspect ratio instead of the desktop's 520px, and the dot-size key sits in flow
  under the map. So the 04.18 D-09 "nothing moves between Scatter and Map" rule holds in
  full on desktop only; on a phone the panel top moves up by that row and the filter row
  still never moves (v2.1 todo 2026-10-25-phone-map-blank-bands).
- A panel opened from a This weekend cell writes its kickoff in AP style (`Sat. Oct. 31,
  12:00 pm ET`) and credits the crew as `Crew from 506 Sports ↗` in both sports. Since Phase
  26 the Matched games table panel and the tooltip use the same AP form with the year
  (`Sun. Sept. 7, 2025, 1:00 pm ET`, no dot), which supersedes the long date form of the
  18-UI-REVIEW 8 note.
- Cell states: a known crew is a solid network-family fill, deepened toward black until
  white text on it reaches 7:1 (the mid-tone fills read poorly with black text; user
  sign-off 2026-10-26). The CW is the exception (user 2026-11-29): its text and marks are
  white too, on its own light-theme blue #1D96DB in both themes, which stays distinct from
  Disney's blue at about 3.3:1 contrast. Crew TBA and not-listed cells use a 0.18 family tint
  with a 4px family edge, and never `--muted` text on a tint (Phase 18).
- Under a pick, non-matching cells fade to 0.3 and matching cells get an inset 2px `--ink`
  ring with a `--bg` keyline. This is a user-approved deviation from the accent ring in
  the Phase 18 context (D-21), because the ring has to read over every family fill in both
  themes (Phase 18).
- Lead stars follow the stars rule above (Phase 18).

- Weekend map (Phase 24): the This weekend tab has a Timeline | Map switch (default Timeline,
  URL `wview=map`), one segmented control left of the week stepper (32px visually, a 44px
  tap area on a phone). The map shows one dot per placed game in its network-family colour
  with a 1.5px keyline in the page colour; the colour comes from the CFB Map's family
  palette, deepened toward black where a family falls under 3:1 on the land. The deepening
  lives in the shared `MAP_FAMILY_COLORS`, so the CFB Map's light-theme family colours (dots,
  splat, tooltip, legend) shifted slightly on purpose for that 3:1 rule (fox #009E73 to
  #009B71, cbs #B77F00 to #B57E00, nbc #C972A2 to #C16D9C, cw #1D96DB to #1C90D2, other
  #8B8B8B to #888888); dark is unchanged. Phase 26 then re-derived the light set against the
  green-gray land by the same deepen rule: fox #009970, cbs #B37C00, nbc #BF6C9A, cw #1C8FD0,
  other #878787 (disney, wbd and conference are unchanged). The chart's own light FOX and CBS
  (`FAMILY_COLORS.light`) took the same #009970 and #B37C00 in the Phase 26 panel, so they hold
  3:1 on the unrated strip's SURFACE (3.13 and 3.12) and the page ground; NBC and Other on that
  strip were already under 3:1 on the old ground and rely on the 2px ring rule. The kickoff
  window is the shape: CFB circle (noon), square (afternoon), diamond (prime), triangle
  (late, Plotly `arrow-up` lifted half its size by `standoff`, so the map draws the key's
  even triangle centred on the venue, not Plotly's flatter `triangle-up`; user 2026-10-30); NFL circle (early), square (late), diamond (night and standalone); a Time TBA
  game is an open ring in its family colour, still listed in the Time TBA strip. Games at
  one venue sit in a centred row, wrapping at four, never stacked. A game abroad is an edge
  marker in the same shape, labelled by city once per site. A game with no venue is listed
  under "Not on the map (n)", and a CFB ESPN+ game with a venue is dotted and also stays in
  the compact table.
- The weekend map's shading is the light game-count splat: one game weighs 1 and viewers
  count for nothing, so the dots stay the data. Final values (`MAP_SPLAT_WEEKEND` in
  palette.js; the CFB Map is 0.88), kept after the 24-11 real-data renders: max opacity 0.4,
  spread 25, solid percentile 80. Dot sizes (`WEEKEND_MAP_DOT`) and the open Time TBA ring
  (no `x` fallback needed: it reads as a thin family-colour ring, never as the dark ink pick
  ring) were also kept.
- Under a pick the map fades non-matching dots to 0.15 (a dot has no text to keep readable,
  so lower than the timeline's 0.3) and rings matches with a 2px `--ink` ring over a 3px
  page-colour keyline; the splat follows the matching games only. This is the same ring and
  fade rule as the timeline cells, in the dot's own terms.
- The colour and shape key sits in flow under the map (never overlaid), listing only the
  windows and families present that day; it is not a filter. On a phone the map is fixed
  (no zoom or pan) at the map's own 975:610 ratio, the dots shrink (8 to 12px) and keep a
  12px hit target, and a tap works as on the CFB Map: the first tap shows the game card with
  a 1px ring on the mark and a full-width 44px `Open game` button, the second tap or the
  button opens the panel, and a tap on the background clears only the card. A pointer that
  can hover (a mouse at phone width) opens on the first click, with no button.
- The map has no keyboard path of its own: the Timeline is the keyboard-accessible twin, and
  the map's label says so. A panel opened from the map returns focus to the Map segment.
- NFL map mode adds a stadium-location credit to the source line (Wikipedia, CC BY-SA 4.0).
  The "stadium locations" link points at data/reference/nfl_stadium_locations.csv, whose
  source_url column cites each stadium's Wikipedia article.

### Matchup marks (Phase 28)

- The ranked badge marks a game where both teams carry a shipped rank (`away_rank` and
  `home_rank` both set; the committee rankings when out, else the AP Top 25, at that week).
  Every such game gets it, bowls and CFP games included. The rank text stays as it was; the
  badge is added, nothing is removed.
- Shape and colour: a classic five-point star with a Roboto 600 "R" cut out of it (a
  pre-rendered path in `site/modules/rank-badge.js`, drawn through a mask), filled with
  `currentColor`, so it takes the text colour of the cell, row or line it sits on. It is never
  gold: gold is the lead-booth mark (the gold star before the crew and the `--lead-frame`), and
  the two must read apart.
- Sizes and places: the This weekend timeline cell puts it 18px high at the top right (6px in,
  its top the matchup line's top, so it never rides above it), and the cell never grows;
  the phone list rows set it 18px at the right, 6px in, centred vertically on the matchup lines
  (line 1, or all of them when the matchup wraps; never the booth line or the whole row, so it
  never sits above the first line) (user feedback 2026-11-03). The phone matchup has no line
  clamp: a matchup that needs three lines grows the row rather than being cut, and no ellipsis
  is drawn (iPhone Safari drew one after a complete two-line matchup; user 2026-11-14). The
  ESPN+ and regional table and Matched games set it 18px inline after the matchup's last word
  on one line, and once the matchup wraps it centres vertically on the matchup lines, as the card, the phone rows and
  the modal title do (user decision 2026-11-03), its left edge 6px after the longest line's
  right edge, the same gap as on one line, not at the cell's right edge (user feedback
  2026-11-03); the map hover card draws it 25.5px at the top right, and a ranked card keeps
  43.5px of right padding (any other card keeps 16px); the CFB modal title ends with a 26px
  badge glued to the title's last word on one line, so it never sits alone on a line, and once
  the title wraps the badge moves to the right of the reserved space, 6px in from the close
  button, and centres vertically on the title's lines, as the card does (user feedback
  2026-11-03; the map card is the reference). The longest-line gap rule is for table cells
  only. A ranked modal title keeps the badge's 36px free at the end of each line (beside the
  close button too, since the title clears the button's float), and the badge overhangs into
  that space without taking inline room. No cell, row, card or title changes height with a
  badge.
- Room only for visible marks (user 2026-11-11, reversing the 2026-11-03 "reserve badge space
  everywhere"): text truncates or wraps on what is visible, so an item gives up room only for
  a mark it shows, and each line only for a mark drawn on that line. A plain timeline cell
  keeps its 8px right padding and a plain phone row its 16px; a cell's line gives up 20px more
  and a phone row's line 12px more for a mark on it, so the text stops 4px short of the 18px
  slot 6px in. A ranked or rivalry cell's matchup line gives up that room and its booth line
  keeps its full width, unless the cell has both marks (the swords then sit on the booth line).
  An unranked map card keeps 16px and an unranked modal title reserves nothing. So the same
  text may cut or wrap a little earlier on a marked item than on a plain one; the e2e sweeps
  hold that a plain item never cuts or wraps earlier, and that a line without a mark is
  unaffected. The two tables reserve nothing on a one-line cell (the badge is inline
  there); a wrapped ranked cell gives its lines the badge's 24px (18px badge, 6px gap) at the end
  and starts the badge 6px after its longest line, so it never overlaps the text and stays
  inside the cell. Whether a cell wraps is measured on the inline layout, and the longest
  line's right edge once the wrapped layout is final (the badge is out of flow, so placing it
  never moves a break), on render, on every resize and when web fonts land (`syncBadgeWrap`
  and `watchBadgeWrap` in `site/modules/matchup-wrap.js`, shared with the modal title). That 24px can cost a wrapped cell a third line only when its first line comes within
  24px of the cell's width; the table's auto layout widens the column first (a few px, taken
  from the other columns), and a third line beats a badge over the text.
- A wrapping matchup breaks before its joiner (user decisions 2026-11-03): the next line starts
  with "at", "@" or "vs." and holds the home side and any inline badge, so a line never ends
  with a dangling joiner and the home side never splits while it fits on one line. It applies
  on every surface where a CFB matchup can wrap: the ESPN+ and regional table, Matched games,
  the This weekend phone rows, the map game card and the CFB modal title. Timeline cells are one
  truncated line and are unaffected. `site/modules/matchup-wrap.js` builds it once: plain away
  text, a space, then the joiner, home side and inline badge in one inline-block
  (`span.mu-part`); a rank stays on the line of the word after it (`span.mu-glue`). The copy,
  textContent and accessible names do not change, and a matchup on one line looks exactly as
  before. A side longer than a whole line still wraps inside itself; when the away side does,
  the joiner part follows its last word, or starts the next line if it does not fit there. The
  NFL weekend phone rows and map card share these builders and follow the same rule; the NFL
  and MLB tables and modals are separate code and unchanged. Matched games does not wrap as
  built (nowrap on desktop, a max-content table that scrolls on a phone), so the rule there,
  and its centred wrapped badge, only take effect if that changes.
- Rivalry mark (user pick B2, 2026-11-11): CFB timeline cells and phone rows show the
  crossed swords (`makeGameTypeIcon('rivalry')`) for a game tagged with a rivalry, 16px in the
  item's text colour (never the rivalry red, which fails on the family fills; strokes 1.5 on
  the 16px grid so they sit beside the solid badge). They share the badge's slot: alone they
  take the badge's place (a cell's top right, a phone row's matchup lines); with the badge they
  sit under it in the same column, centred on the booth line. The item's accessible name ends
  with "Rivalry: <name>." (after "Both teams ranked." on a game with both), the mark is
  `aria-hidden`, and its title reads "Rivalry: <name>". Scheduled games carry the rivalry too
  (contract 2.9.0 `telecasts_scheduled.rivalry`). The Time TBA strip shares the cell and row
  builders and shows it too; the ESPN+ and regional table and NFL items do not.
- Accessibility: where the element's accessible name already ends with "Both teams ranked."
  (timeline cells, phone rows, ESPN+ and regional rows, the modal title), the badge is
  `aria-hidden`. In Matched games and the map hover card it is `role="img"` with the label
  "Both teams ranked". Its tooltip reads "Both teams ranked".
- Conference logos: the CFB modal's Conference line reads "Conference: [logo] vs. [logo]" with
  logos 20px high nominal (sized by area, below) and at most 64px wide (`object-fit: contain`,
  so the wide ACC and C-USA wordmarks shrink without squashing); the Conference filter list
  holds a 16px-nominal logo in a fixed 44px slot before each name, so names stay aligned
  whether or not a logo shows; the map hover card's last line holds 16px-nominal logos (at most
  48px wide) in the muted caption style. A same-conference game shows one logo. A side with no
  logo (FBS Independents, FCS Independents, the FCS conferences) shows its name as text ("[SEC
  logo] vs. Big Sky"), and the logo's alt text is the conference name. In the filter list,
  whose label already holds the name, the logo is decorative (empty alt, aria-hidden, the
  name kept as its hover title), so no checkbox is named twice. A logo that fails to load
  becomes its name as text (in the filter list, an empty slot). Each logo has a dark
  variant under `logos/dark/conf/`, swapped live with the theme.
- Conference logos are sized by area, not by one height. Each file's `scale` in
  `site/modules/conf-logos.js` multiplies the surface's nominal height (20px in the modal, 16px
  in the card and the filter list), so wordmarks (ACC, Big Ten, C-USA) shrink and shields (MAC,
  Mountain West, Pac-12) grow until each covers about the same opaque area. The rule: scale =
  sqrt(k_ref / k), where k is the file's aspect ratio times its opaque fraction (measured once,
  offline, at 400px high) and k_ref is the geometric mean of k over every file, clamped to
  0.55-1.25 and rounded to 0.01. The width caps still apply (64px modal, 48px card, 44px slot).
  The block margins add back the difference to the nominal height, so the margin box never
  changes and no row, cell, card or title grows; a grown shield draws up to 2.5px past its
  nominal box, top and bottom. A new or changed logo file needs its scale measured the same
  way.
- Eras follow the game's season: SEC 2014-2023 and 2024 on, Conference USA 2014-2022 and 2023
  on, Pac-12 2014-2025 (shield) and 2026 on; every other FBS conference has one logo. The
  filter list, which shows many seasons at once, uses the Seasons filter's last season.
- A conference that gains a second logo needs the user's ruling first: one logo for every
  game, or each logo for a range of seasons. Never assume.
- An FBS conference with no logo (FBS Independents aside) never fails the build (user decision
  2026-11-03): `booth-review build` prints a warning naming it and its seasons, and the site
  shows the name as text. The build's list of names with a logo
  (`src/booth_review/build/conf_logos.py`) mirrors the ERAS keys, and a test fails when they
  differ, so a new logo is added in both places.
- The CFB modal's Conference line is a flex row centred on its text, so a logo sits on the
  text's middle; each text run keeps its own spaces.
- The Network line is the same centred flex row in every sport's modal: CFB, NFL and MLB (whose
  line reads "Outlet:") all build it with `networksParagraph`, so the network logo sits on the
  middle of the "Network: " text in each, and each text run keeps its own spaces (user decision
  2026-11-03: a deliberate change for all three sports, not a CFB-only one).
