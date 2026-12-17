/**
 * This weekend render (Phase 18, plan 09): the desktop timeline for both sports, built from the
 * plain layout model in weekend.js. Sport-neutral: the CFB and NFL hosts hand it a model and a
 * few callbacks and never reach into the DOM it builds.
 *
 * DOM safety (T-18-28, the T-04.4-09 rule): every node is built with createElement,
 * textContent and setAttribute only; no markup-injecting API appears in this file. An `img src`
 * comes only from `logoFor()` through `networkMark`, and every link goes through `safeHref`.
 *
 * Contract for the hosts (plans 10 and 11):
 *   renderWeekend(host, model, opts) -> { destroy() }
 *   model = { sport, weekLabel, weekNumber, weeks: [{label, number}], isLatestWeek, games,
 *             day, past, missing, freshness, links }
 *   opts  = { width, now, passes(game), networksPicked(networkId), onDay(day), onWeek(delta),
 *             onOpen(game, openerEl) }
 */

import {
  WEEKEND_FADED_OPACITY, boothLine, buildDayModel, cellColors, cellState, clock12,
  dayLabel, dayTabs, defaultDay, etParts, etWallMinutes, matchupSides, matchupText,
  stripCollapsedByDefault, weekdayLabel,
} from './weekend.js';
import { makeCaretIcon, makeGameTypeIcon } from './icons.js';
import { isRankedMatchup, rankBadge } from './rank-badge.js';
import { cfpMark } from './title-mark.js';
import { fillTableMatchup } from './matchup-wrap.js';
import { networkMark } from './network.js';
import { safeHref } from './panel-parts.js';
import { playedInText, venueCity } from './venue.js';
import { attachScrollCue } from './scroll-cue.js';
import { holdPage } from './page-hold.js';
import { currentTheme, onThemeChange } from './theme.js';

const FALLBACK_WIDTH = 1440;
const RESIZE_DEBOUNCE_MS = 120;
const TICK_MS = 60000;
const ESPN_PRESS_ROOM = 'https://www.espnpressroom.com/';
const ROW_HEAD_WIDTH = 96;

/** Small element helper: tag, class, text. */
export function el(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text != null) node.textContent = text;
  return node;
}

// ---- Formatting ----

/** `12:30` (no meridiem; the axis carries it). */
export function clockText(min) {
  const h = Math.floor(min / 60) % 24;
  const m = min % 60;
  return `${h % 12 === 0 ? 12 : h % 12}:${String(m).padStart(2, '0')}`;
}

export { clock12 };

/** An ISO UTC stamp as ET text: `Thu. Oct. 29, 9:14 pm ET` (or the date alone). */
export function etStamp(iso, { withTime = true } = {}) {
  const parts = etParts(new Date(iso));
  const day = dayLabel(parts.date);
  return withTime ? `${day}, ${clock12(parts.minutes)} ET` : day;
}

// ---- Shared context ----

/**
 * Everything one render pass needs: theme, the ET clock, the day's model and the pick helpers.
 * @param {object} model
 * @param {object} opts
 * @param {{day: string|null, width: number}} state
 */
export function makeContext(model, opts, state) {
  const theme = currentTheme();
  const nowDate = typeof opts.now === 'function' ? opts.now() : (opts.now ?? new Date());
  const np = etParts(nowDate);
  const nowWall = etWallMinutes(np.date, np.minutes);
  const passes = opts.passes ?? (() => null);
  const networksPicked = opts.networksPicked ?? (() => null);
  const days = dayTabs(model.games);
  // `allDays` (the NFL, user 2026-11-09): one page for the whole week, no day tabs.
  const allDays = Boolean(model.allDays);
  let day = null;
  if (!allDays) {
    day = state.day != null && days.includes(state.day) ? state.day : defaultDay(days, model.sport);
  }
  const inDay = allDays ? model.games : model.games.filter((g) => g.date === day || g.date == null);
  const dayModel = buildDayModel(model.games, { sport: model.sport, day, width: state.width });
  const anyPick = model.games.some((g) => passes(g) !== null);
  const open = opts.onOpen ?? (() => {});
  return {
    model, opts, state, theme, nowDate, nowWall, passes, networksPicked, days, day,
    allDays, inDay, dayModel, anyPick, open,
    countFor(d) {
      return model.games.filter((g) => (g.date === d || g.date == null) && passes(g) === true).length;
    },
    /** Every game the day tab can count (dated that day, or undated and so in every strip). */
    totalFor(d) {
      return model.games.filter((g) => g.date === d || g.date == null).length;
    },
    /** Whole-row fade from a Networks pick: every game in the row fails it. */
    rowFaded(games) {
      return games.length > 0 && games.every((g) => networksPicked(g.networkId) === false);
    },
  };
}

/** Applies the fade or ring of an active pick to a node; `rowFaded` overrides the cell's own. */
export function applyPick(node, game, ctx, rowFaded = false) {
  const p = ctx.passes(game);
  if (rowFaded || p === false) {
    node.classList.add('is-faded');
    node.style.opacity = String(WEEKEND_FADED_OPACITY);
  } else if (p === true) {
    node.classList.add('is-match');
  }
}

// ---- Cell text ----

function crewSentence(game, state, line) {
  if (state === 'known') return `${line.text.replace(/ · /g, ' and ')}.`;
  return state === 'tba' ? 'Crew to be announced.' : 'Crew not listed.';
}

/** "Played in Arlington, TX" for a neutral-site (NFL: international) game with a known city. */
function neutralPlayedIn(game) {
  return game.neutral ? playedInText(game.venue) : null;
}

export function accessibleName(game, state, line, { withDay = false } = {}) {
  let time = game.kickoffMin == null ? 'Time to be announced' : clock12(game.kickoffMin);
  if (withDay && game.date != null) time = `${dayLabel(game.date)}, ${time}`;
  const match = matchupText(game).replace(' @ ', ' at ');
  const net = game.networkName ?? 'Network to be announced';
  const parts = [`${time}, ${match}, ${net}.`];
  const playedIn = neutralPlayedIn(game);
  if (playedIn) parts.push(`${playedIn}.`);
  if (line.star) parts.push('Lead booth.');
  parts.push(crewSentence(game, state, line));
  if (isRankedMatchup(game)) parts.push('Both teams ranked.');
  if (game.rivalry) parts.push(`Rivalry: ${game.rivalry}.`);
  if (game.event) parts.push(`${game.event.full}.`);
  else if (game.playoff) parts.push(`${game.playoff}.`);
  return parts.join(' ');
}

/**
 * The rivalry mark on a CFB cell or phone row: the crossed swords in the text colour, like the
 * ranked badge. Decorative: the item's accessible name already says "Rivalry: <name>.", and the
 * mark's own title names it on hover. The name enters only as a title property, never markup.
 * @param {string} name - the rivalry's display name
 * @returns {HTMLSpanElement}
 */
export function rivalryMark(name) {
  const mark = el('span', 'rv-mark');
  mark.title = `Rivalry: ${name}`;
  mark.setAttribute('aria-hidden', 'true');
  mark.append(makeGameTypeIcon('rivalry'));
  return mark;
}

/**
 * The name tag of a game played at a bowl (user 2026-12-16), CFP or not: the bowl's name on a
 * rounded bronze tag. On the grid and strip it straddles the cell's bottom edge inside the
 * cell's bronze frame; in a phone row it sits in flow under the booth line. Decorative: the
 * item's accessible name already says the bowl, and the tag's title names it in full on hover.
 * Text enters only via textContent.
 * @param {{name: string, full: string}} event - a named bowl (`name` set)
 * @returns {HTMLSpanElement}
 */
export function eventTag(event) {
  const tag = el('span', 'wk-event');
  tag.title = event.full;
  tag.setAttribute('aria-hidden', 'true');
  tag.append(el('span', 'wk-event-name', event.name));
  return tag;
}

/**
 * The CFP mark on a CFP game's cell or phone row (user 2026-12-16): the official CFP football
 * mark in the corner slot the rivalry swords use (a CFP game is never a rivalry game, so the
 * two never share it). `onDark` picks the light-laced file for a deepened network fill.
 * @param {string} label - the round, e.g. "CFP first round"
 * @param {boolean} onDark
 * @returns {HTMLSpanElement}
 */
export function playoffMark(label, onDark) {
  const mark = el('span', 'rv-mark cfp-mark');
  mark.setAttribute('aria-hidden', 'true');
  mark.append(cfpMark({ onDark, title: label }));
  return mark;
}

/**
 * One two-line game cell: line 1 the kickoff and matchup, line 2 the booth (D-04, D-05, D-06).
 * Shared by the grid and the Time TBA strip.
 * @param {object} game
 * @param {object} ctx
 * @param {{service?: boolean, tail?: string|null, withDay?: boolean}} [opts] - `service`:
 *   network name right of line 1 (the Streaming row); `tail`: text right of line 1 (the strip);
 *   `withDay`: the weekday before the time, for a whole-week page's lists outside the day
 *   groups (the strip and Not on the map).
 */
export function buildCell(game, ctx, { tail = null, withDay = false } = {}) {
  const state = cellState(game, ctx.nowWall);
  const line = boothLine(game, state);
  const matchup = matchupText(game);
  const btn = el('button', 'wk-cell');
  btn.type = 'button';
  btn.dataset.wkId = `g:${game.key}`;
  btn.dataset.wkState = state;
  // The four CFB lead booths (one A booth per network family) get a thin outline.
  if (line.star && game.sport === 'cfb') btn.classList.add('wk-cell--lead');
  // On a whole-week page every cell's name carries its day; the day heading is visual only.
  btn.setAttribute('aria-label', accessibleName(game, state, line, { withDay: ctx.allDays }));
  const showDay = withDay && ctx.allDays && game.date != null;
  const day = showDay ? `${weekdayLabel(game.date)} ` : '';
  const when = game.kickoffMin == null ? 'Time TBA' : clock12(game.kickoffMin);
  const named = game.event?.full ?? game.playoff;
  btn.title = `${day}${when}, ${matchup}, ${line.text}${named ? `, ${named}` : ''}`;

  const l1 = el('span', 'wk-line wk-line1');
  const matchEl = el('span', 'wk-match', matchup);
  // The city goes in the tooltip only, so the fixed-height cell never grows; a child's
  // title wins over the button's while the pointer is on the matchup.
  const playedIn = neutralPlayedIn(game);
  if (playedIn) matchEl.title = playedIn;
  l1.append(
    el('span', 'wk-time', `${day}${game.kickoffMin == null ? 'Time TBA' : clockText(game.kickoffMin)}`),
    matchEl,
  );
  if (tail) l1.append(el('span', 'wk-tail', tail));
  const l2 = el('span', 'wk-line wk-line2');
  if (line.star) {
    const star = el('span', 'wk-star', '★');
    star.setAttribute('aria-hidden', 'true');
    l2.append(star);
  }
  const booth = el('span', 'wk-booth', line.text);
  booth.style.fontWeight = String(line.weight);
  l2.append(booth);
  btn.append(l1, l2);
  // The marks sit in the top-right corner (user pick B2, 2026-11-11): the ranked badge on the
  // matchup line, the rivalry swords in its place when alone, else under it on the booth line.
  // A line gives up room only for a mark drawn on it (rk-has / rv-has; style.css).
  if (isRankedMatchup(game)) {
    btn.classList.add('rk-has');
    btn.append(rankBadge({ hidden: true }));
  }
  if (game.rivalry) {
    btn.classList.add('rv-has');
    btn.append(rivalryMark(game.rivalry));
  }
  // A CFP game: the CFP mark in the swords' slot (the rv-has layout hook makes its room). A
  // known crew's cell is a deepened fill with white text in both themes.
  if (game.playoff) {
    btn.classList.add('rv-has');
    const onDark = game.networkId != null && state === 'known' ? true : ctx.theme === 'dark';
    btn.append(playoffMark(game.playoff, onDark));
  }
  // A game at a bowl (CFP or not): a bronze frame over any gold lead frame, and its name tag on
  // the bottom edge once the bowl has a name (the frame is the cell's ::after; style.css).
  if (game.event) {
    btn.classList.add('wk-cell--event');
    if (game.event.name) btn.append(eventTag(game.event));
  }

  if (game.networkId == null) {
    btn.classList.add('wk-cell--neutral');
  } else {
    const colors = cellColors(game.family, ctx.theme, state);
    btn.style.backgroundColor = colors.bg;
    btn.style.color = colors.fg;
    if (colors.edge) {
      btn.classList.add('wk-cell--tint');
      btn.style.setProperty('--wk-edge', colors.edge);
    }
  }
  btn.addEventListener('click', () => ctx.open(game, btn));
  return btn;
}

// ---- Control row: day tabs and week stepper ----

function stepButton(dir, label, disabled, title, onClick, id) {
  const b = el('button', `wk-step wk-step--${dir}`);
  b.type = 'button';
  b.setAttribute('aria-label', label);
  b.dataset.wkId = id;
  if (disabled) {
    b.setAttribute('aria-disabled', 'true');
    if (title) b.title = title;
  }
  b.append(makeCaretIcon());
  b.addEventListener('click', () => {
    if (!disabled) onClick();
  });
  return b;
}

/** The control row: day tabs (a second tablist) on the left, the week stepper on the right. */
function buildViewSwitch(ctx) {
  const group = el('div', 'wk-view-switch');
  group.setAttribute('role', 'group');
  group.setAttribute('aria-label', 'Weekend view');
  const map = ctx.opts.wview === 'map';
  for (const [id, label] of [['timeline', 'Timeline'], ['map', 'Map']]) {
    const pressed = (id === 'map') === map;
    const seg = el('button', 'wk-view-seg', label);
    seg.type = 'button';
    seg.dataset.wkId = `wview:${id}`;
    seg.setAttribute('aria-pressed', String(pressed));
    seg.addEventListener('click', () => {
      if (!pressed) ctx.opts.onView(id);
    });
    group.append(seg);
  }
  return group;
}

export function buildControls(ctx, api) {
  const { model, days, day } = ctx;
  const row = el('div', 'wk-controls');

  const tabs = el('div', 'wk-days');
  tabs.setAttribute('role', 'tablist');
  tabs.setAttribute('aria-label', 'Day');
  const buttons = [];
  for (const d of days) {
    const tab = el('button', 'chart-tab wk-day');
    tab.type = 'button';
    tab.setAttribute('role', 'tab');
    tab.dataset.wkId = `day:${d}`;
    tab.dataset.day = d;
    const selected = d === day;
    tab.setAttribute('aria-selected', String(selected));
    tab.tabIndex = selected ? 0 : -1;
    tab.append(document.createTextNode(dayLabel(d)));
    // The count always shows: the day's games with no pick, its matches under a pick (user,
    // Phase 24 sign-off, so the labels never sit beside a blank box). The box is always at
    // least as wide as the day's full count (one ch per character, tabular digits), so a pick's
    // count never widens the tab or shifts the next one (18-UI-REVIEW item 5). The leading
    // space lives inside the box.
    const shown = ctx.anyPick ? ctx.countFor(d) : ctx.totalFor(d);
    const count = el('span', 'wk-count', ` (${shown})`);
    count.style.minWidth = `${` (${ctx.totalFor(d)})`.length}ch`;
    tab.append(count);
    tab.addEventListener('click', () => api.setDay(d));
    buttons.push(tab);
    tabs.append(tab);
  }
  tabs.addEventListener('keydown', (ev) => {
    const at = buttons.indexOf(document.activeElement);
    if (at < 0) return;
    let to = null;
    if (ev.key === 'ArrowRight') to = (at + 1) % buttons.length;
    else if (ev.key === 'ArrowLeft') to = (at + buttons.length - 1) % buttons.length;
    else if (ev.key === 'Home') to = 0;
    else if (ev.key === 'End') to = buttons.length - 1;
    if (to == null) return;
    ev.preventDefault();
    api.setDay(buttons[to].dataset.day, buttons[to].dataset.wkId);
  });

  const weeks = model.weeks ?? [];
  const at = weeks.findIndex((w) => w.label === model.weekLabel);
  const prev = at > 0 ? weeks[at - 1] : null;
  const next = at >= 0 && at < weeks.length - 1 ? weeks[at + 1] : null;
  const stepper = el('div', 'wk-stepper');
  const latest = Boolean(model.isLatestWeek) || next == null;
  stepper.append(
    stepButton('prev', prev ? `Previous week, ${prev.label}` : 'Previous week', prev == null,
      prev == null ? 'First week' : null, () => ctx.opts.onWeek?.(-1), 'step:prev'),
    el('span', 'wk-week', model.weekLabel),
    stepButton('next', next ? `Next week, ${next.label}` : 'Next week', latest,
      latest ? 'Latest week' : null, () => ctx.opts.onWeek?.(1), 'step:next'),
  );
  const lead = days.length && !ctx.allDays ? tabs : el('div', 'wk-days');
  // Phase 24: the Timeline | Map switch shows only when the host opts in with onView (MLB never
  // does), left of the week stepper.
  if (typeof ctx.opts.onView === 'function') {
    const right = el('div', 'wk-controls-right');
    right.append(buildViewSwitch(ctx), stepper);
    row.append(lead, right);
  } else {
    row.append(lead, stepper);
  }
  return row;
}

// ---- Stamp, Time TBA strip, ESPN+ table and source line ----

const EMPTY = () => document.createDocumentFragment();

/**
 * The line above the grid, shown only when the reader needs it: the zero-match line under an
 * active pick (D-16), or the note that this week's crews are not posted yet. Otherwise nothing:
 * when the crews and schedule were saved is in buildFreshLine, at the bottom (user 2026-11-14).
 */
export function buildStampLine(ctx) {
  const { model } = ctx;
  const p = el('p', 'wk-stamp');
  p.setAttribute('aria-live', 'off');
  if (ctx.anyPick && ctx.inDay.length > 0 && !ctx.inDay.some((g) => ctx.passes(g) === true)) {
    p.classList.add('wk-stamp--picks');
    p.textContent = `No games match your picks${ctx.day != null ? ` on ${dayLabel(ctx.day)}` : ''}. `
      + `Try another ${ctx.allDays ? 'week' : 'day'} or clear a filter.`;
    return p;
  }
  const f = model.freshness ?? {};
  if (!model.past && !f.crews_506_saved_at && !f.crews_espnpr_saved_at) {
    p.textContent = 'Crews for this week are not posted yet. Games show Crew TBA until they are.';
    return p;
  }
  return EMPTY();
}

/** When the crews and the schedule were saved: a quiet line just above the source line. */
export function buildFreshLine(ctx) {
  const { model } = ctx;
  const p = el('p', 'wk-fresh');
  if (model.past) {
    // ESPN Press Room is a college-football crew backup only; the NFL has no such source.
    p.textContent = model.sport === 'nfl'
      ? 'Crews: 506 Sports, as saved.'
      : 'Crews: 506 Sports and ESPN Press Room, as saved.';
    return p;
  }
  const f = model.freshness ?? {};
  const segments = [];
  if (f.crews_506_saved_at) segments.push(`506 Sports saved ${etStamp(f.crews_506_saved_at)}`);
  if (f.crews_espnpr_saved_at) {
    const week = f.espnpr_week != null ? ` week ${f.espnpr_week}` : '';
    segments.push(`ESPN Press Room${week} saved ${etStamp(f.crews_espnpr_saved_at, { withTime: false })}`);
  }
  const updated = f.schedule_updated_at ? `updated ${etStamp(f.schedule_updated_at)}` : null;
  if (segments.length) {
    p.textContent = `Crews: ${[...segments, ...(updated ? [`schedule ${updated}`] : [])].join('; ')}`;
  } else if (updated) {
    p.textContent = `Schedule ${updated}`;
  } else {
    return EMPTY();
  }
  return p;
}

/** One strip cell: the shared two-line cell with the network (or Network TBA) at the right. */
function stripCell(game, ctx) {
  const cell = buildCell(game, ctx, { tail: game.networkName ?? 'Network TBA', withDay: true });
  applyPick(cell, game, ctx, ctx.rowFaded([game]));
  return cell;
}

/** The collapsible Time or network to be announced strip (D-13); nothing is dropped. */
export function buildTbaStrip(ctx, api) {
  const games = ctx.dayModel.tba;
  if (!games.length) return EMPTY();
  const open = ctx.state.stripOpen ?? !stripCollapsedByDefault(games.length);
  const section = el('section', 'wk-tba');
  const head = el('button', 'wk-tba-head');
  head.type = 'button';
  head.dataset.wkId = 'strip';
  head.setAttribute('aria-expanded', String(open));
  head.setAttribute('aria-controls', 'wk-tba-body');
  head.append(makeCaretIcon(),
    el('span', 'wk-tba-title', `Time or network to be announced (${games.length})`));
  head.addEventListener('click', () => {
    ctx.state.stripOpen = !open;
    api.rerender();
  });
  const body = el('div', 'wk-tba-body');
  body.id = 'wk-tba-body';
  body.hidden = !open;
  for (const g of games) body.append(stripCell(g, ctx));
  section.append(head, body);
  return section;
}

function activateOnKey(node, fn) {
  node.addEventListener('keydown', (ev) => {
    if (ev.key === 'Enter' || ev.key === ' ') {
      ev.preventDefault();
      fn();
    }
  });
}

/** The ESPN+ table's matchup; a neutral-site game adds its city: "TCU vs. Kansas State (Arlington, TX)". */
function compactMatchup(g) {
  const city = g.neutral ? venueCity(g.venue) : null;
  const sides = matchupSides(g);
  return city ? { ...sides, home: `${sides.home} (${city})` } : sides;
}

/** The CFB ESPN+ and regional booktabs table (D-10); absent when empty and for the NFL. */
export function buildCompactTable(ctx) {
  const games = ctx.dayModel.compact;
  if (ctx.model.sport !== 'cfb' || !games.length) return EMPTY();
  const section = el('section', 'wk-compact');
  section.append(el('h3', 'wk-compact-title', 'ESPN+ and regional'));
  const table = el('table', 'games-table wk-compact-table');
  const headRow = el('tr');
  for (const label of ['Date', 'Time', 'Game', 'Network', 'Booth']) {
    const th = el('th', null, label);
    th.scope = 'col';
    headRow.append(th);
  }
  const thead = el('thead');
  thead.append(headRow);
  const tbody = el('tbody');
  for (const g of games) {
    const state = cellState(g, ctx.nowWall);
    const line = boothLine(g, state);
    const tr = el('tr', 'wk-crow');
    tr.setAttribute('role', 'button');
    tr.tabIndex = 0;
    tr.dataset.wkId = `g:${g.key}`;
    tr.setAttribute('aria-label', accessibleName(g, state, line));
    const net = el('td', 'wk-c-net');
    if (g.networkId != null) {
      net.append(networkMark({ id: g.networkId, name: g.networkName ?? g.networkId, family: g.family }));
    }
    const booth = el('td', 'wk-c-booth', line.text);
    booth.style.fontWeight = String(line.weight);
    const gameTd = el('td', 'wk-c-game');
    fillTableMatchup(gameTd, compactMatchup(g), isRankedMatchup(g) ? rankBadge({ hidden: true }) : null);
    tr.append(
      el('td', 'wk-c-date', dayLabel(g.date)),
      el('td', 'wk-c-time', g.kickoffMin == null ? 'Time TBA' : clock12(g.kickoffMin)),
      gameTd,
      net,
      booth,
    );
    applyPick(tr, g, ctx, ctx.rowFaded([g]));
    if (tr.classList.contains('is-match')) booth.style.fontWeight = '600';
    tr.addEventListener('click', () => ctx.open(g, tr));
    activateOnKey(tr, () => ctx.open(g, tr));
    tbody.append(tr);
  }
  table.append(thead, tbody);
  section.append(table);
  return section;
}

/** A link through safeHref; an unsafe or missing href leaves plain text. */
function sourceLink(text, href) {
  const safe = safeHref(href);
  if (safe == null) return document.createTextNode(text);
  const a = el('a', null, text);
  a.href = safe;
  a.target = '_blank';
  a.rel = 'noopener noreferrer';
  return a;
}

/** The public table whose source_url column lists every Wikipedia article a stadium cites. */
const NFL_STADIUM_LIST_URL = 'https://github.com/benboro/booth-review/blob/main/data/reference/nfl_stadium_locations.csv';

/** The credit line at the bottom: only the sources this sport actually uses (RT-01, RT-03). */
export function buildSourceLine(ctx) {
  const { model } = ctx;
  const links = model.links ?? {};
  const press = links.espnPressRoom ?? ESPN_PRESS_ROOM;
  const p = el('p', 'wk-source');
  const text = (t) => document.createTextNode(t);
  if (model.sport === 'nfl') {
    p.append(text('Schedule: '), sourceLink('nflverse', 'https://www.nflverse.com/'),
      text('; crews: '), sourceLink('506 Sports', 'https://506sports.com'));
    const mapMode = ctx.opts.wview === 'map';
    if (links.wikipedia && mapMode) {
      // Both Wikipedia uses keep a link: the networks article and the table of venue articles.
      p.append(text('; networks and '), sourceLink('stadium locations', NFL_STADIUM_LIST_URL),
        text(': '), sourceLink('Wikipedia', links.wikipedia), text(' (CC BY-SA 4.0)'));
    } else if (links.wikipedia) {
      p.append(text('; networks: '), sourceLink('Wikipedia', links.wikipedia),
        text(' (CC BY-SA 4.0)'));
    } else if (mapMode) {
      p.append(text('; stadium locations: '), sourceLink('Wikipedia', NFL_STADIUM_LIST_URL),
        text(' (CC BY-SA 4.0)'));
    }
  } else {
    const cfbd = 'https://collegefootballdata.com';
    p.append(text('Schedule: '), sourceLink('CollegeFootballData.com', cfbd),
      text('; crews: '), sourceLink('506 Sports', 'https://506sports.com'), text(' and '),
      sourceLink('ESPN Press Room', press), text('; networks: '),
      sourceLink('CollegeFootballData.com', cfbd), text(' and '),
      sourceLink('506 Sports', 'https://506sports.com'));
  }
  return p;
}

// ---- The grid ----

/** Lane width a tick label needs ("12 am" in the caption face plus its left pad). */
const TICK_LABEL_ROOM = 44;

function buildAxis(ctx, laneWidth) {
  const { axis, pxh } = ctx.dayModel;
  const bar = el('div', 'wk-axis');
  bar.append(el('div', 'wk-corner', 'All times ET'));
  const ticks = el('div', 'wk-ticks');
  ticks.style.width = `${laneWidth}px`;
  for (const t of axis.ticks) {
    const left = Math.round(((t.min - axis.start) * pxh) / 60);
    // A label too close to the lane's right edge would be clipped; its gridline still shows.
    if (laneWidth - left < TICK_LABEL_ROOM) continue;
    const tick = el('span', 'wk-tick', t.label);
    tick.style.left = `${left}px`;
    ticks.append(tick);
  }
  bar.append(ticks);
  return bar;
}

function buildRow(row, ctx, lanes) {
  const first = row.cells[0].game;
  const games = row.cells.map((c) => c.game);
  const faded = ctx.rowFaded(games);
  const wrap = el('div', 'wk-row');
  wrap.dataset.row = row.network;
  if (row.date != null) wrap.dataset.date = row.date;
  const head = el('div', 'wk-rowhead');
  if (row.network === 'streaming') {
    head.append(el('span', 'wk-rowname', row.label));
  } else {
    head.append(networkMark({ id: first.networkId, name: first.networkName ?? row.label,
      family: first.family }));
  }
  if (faded) {
    head.classList.add('is-faded');
    head.style.opacity = String(WEEKEND_FADED_OPACITY);
  }
  const lane = el('div', 'wk-lane');
  lane.style.height = `${row.height}px`;
  lane.style.width = `${ctx.dayModel.laneWidth}px`;
  const bySub = [];
  for (const c of row.cells) {
    const cell = buildCell(c.game, ctx, { tail: row.network === 'streaming' ? c.game.networkName : null });
    cell.style.left = `${c.left}px`;
    cell.style.top = `${c.subRow * ctx.dayModel.subRowPitch}px`;
    cell.style.width = `${c.width}px`;
    cell.dataset.left = String(c.left);
    applyPick(cell, c.game, ctx, faded);
    if (cell.classList.contains('is-faded')) {
      // An opaque underlay, so the faded cell blends with the page and not the hour hairlines.
      const under = el('div', 'wk-underlay');
      under.style.left = cell.style.left;
      under.style.top = cell.style.top;
      under.style.width = cell.style.width;
      if (c.game.event) under.classList.add('wk-underlay--event');
      lane.append(under);
    }
    lane.append(cell);
    (bySub[c.subRow] ??= []).push(cell);
  }
  for (const sub of bySub) {
    sub.sort((a, b) => Number(a.dataset.left) - Number(b.dataset.left));
    lanes.push(sub);
  }
  wrap.append(head, lane);
  return wrap;
}

function wireRoving(grid, lanes) {
  const all = lanes.flat();
  if (!all.length) return;
  const setStop = (cell) => {
    for (const c of all) c.tabIndex = c === cell ? 0 : -1;
  };
  const stop = all.find((c) => c.classList.contains('is-match')) ?? all[0];
  setStop(stop);
  grid.addEventListener('focusin', (ev) => {
    const cell = ev.target.closest?.('.wk-cell');
    if (cell && all.includes(cell)) setStop(cell);
  });
  grid.addEventListener('keydown', (ev) => {
    const cell = ev.target.closest?.('.wk-cell');
    if (!cell) return;
    const laneAt = lanes.findIndex((l) => l.includes(cell));
    if (laneAt < 0) return;
    const lane = lanes[laneAt];
    const at = lane.indexOf(cell);
    let to = null;
    if (ev.key === 'ArrowRight') to = lane[Math.min(at + 1, lane.length - 1)];
    else if (ev.key === 'ArrowLeft') to = lane[Math.max(at - 1, 0)];
    else if (ev.key === 'Home') to = lane[0];
    else if (ev.key === 'End') to = lane[lane.length - 1];
    else if (ev.key === 'ArrowDown' || ev.key === 'ArrowUp') {
      const other = lanes[laneAt + (ev.key === 'ArrowDown' ? 1 : -1)];
      if (other) {
        const x = Number(cell.dataset.left);
        to = other.reduce((best, c) => (Math.abs(Number(c.dataset.left) - x)
          < Math.abs(Number(best.dataset.left) - x) ? c : best), other[0]);
      }
    }
    if (ev.key.startsWith('Arrow') || ev.key === 'Home' || ev.key === 'End') ev.preventDefault();
    if (to && to !== cell) {
      setStop(to);
      to.focus();
    }
  });
}

/** The timeline: sticky axis and network column, one row per network. */
export function buildGrid(ctx, api) {
  const { pxh, rows, laneWidth } = ctx.dayModel;
  // A long whole-week page (CFB Bowls) scrolls inside its own box, so the time axis stays in
  // view at the top while the days scroll under it.
  const scroller = el('div', ctx.model.scrollY ? 'wk-scroll wk-scroll--tall' : 'wk-scroll');
  const grid = el('div', 'wk-grid');
  grid.setAttribute('role', 'group');
  grid.setAttribute('aria-label', 'Games by network and kickoff time, all times ET');
  grid.style.width = `${ROW_HEAD_WIDTH + laneWidth}px`;
  grid.style.setProperty('--wk-pxh', `${pxh}px`);
  const axisEl = buildAxis(ctx, laneWidth);
  const body = el('div', 'wk-body');
  const lanes = [];
  if (ctx.allDays) {
    // One group per date, in date order: a day heading, then that day's network rows. Each day
    // is its own box, so in the Bowls scroll box its sticky heading stays under the axis while
    // the day's rows pass and the next day's heading pushes it away.
    let group = null;
    for (const row of rows) {
      if (row.dayStart) {
        const day = el('div', 'wk-daygroup');
        const band = el('div', 'wk-dayband');
        band.append(el('span', 'wk-dayband-label', row.date != null ? dayLabel(row.date) : 'Date TBA'));
        group = el('div', 'wk-dayrows');
        if (row.date != null) group.dataset.date = row.date;
        day.append(band, group);
        body.append(day);
      }
      group.append(buildRow(row, ctx, lanes));
    }
  } else {
    for (const row of rows) body.append(buildRow(row, ctx, lanes));
  }
  grid.append(axisEl, body);
  scroller.append(grid);
  wireRoving(grid, lanes);
  api.onDispose(attachScrollCue(scroller, null));
  return scroller;
}

function buildDesktopBody(ctx, api) {
  const nodes = [buildStampLine(ctx)];
  const m = ctx.dayModel;
  if (m.axis && m.rows.length) nodes.push(buildGrid(ctx, api));
  nodes.push(buildTbaStrip(ctx, api), buildCompactTable(ctx), buildFreshLine(ctx), buildSourceLine(ctx));
  return nodes;
}

/**
 * Opens a whole-week box at today's games: the first day heading dated today or later sits
 * just under the sticky axis, or the last day's once every day is past (the title game).
 */
function scrollToToday(scroller, ctx) {
  const today = etParts(ctx.nowDate).date;
  const groups = [...scroller.querySelectorAll('.wk-dayrows[data-date]')];
  const group = groups.find((g) => g.dataset.date >= today) ?? groups[groups.length - 1];
  const band = group?.previousElementSibling;
  if (!band) return;
  const axis = scroller.querySelector('.wk-axis')?.offsetHeight ?? 0;
  const offset = band.getBoundingClientRect().top - scroller.getBoundingClientRect().top;
  scroller.scrollTop = Math.max(0, scroller.scrollTop + offset - axis);
}

// ---- Mount lifecycle (shared with the phone list) ----

const MOUNTED = new WeakMap();
/** Focus remembered from a view switch whose old instance was destroyed before the new mount. */
const ORPHAN_FOCUS = new WeakMap();

/**
 * What the clock changes in a render: every game's cell state. The minute timer rebuilds only
 * when this changes (WR-02).
 */
function clockKey(ctx) {
  return ctx.model.games.map((g) => cellState(g, ctx.nowWall)).join();
}

/**
 * Mounts one weekend view in `host`, replacing any earlier mount there and keeping focus on the
 * same control or cell across the rebuild. The theme, the clock and the width rebuild it.
 * @param {HTMLElement} host
 * @param {object} model
 * @param {object} opts
 * @param {(ctx: object, api: object) => Node[]} buildBody
 * @param {string} kind - 'grid' or 'list' (a class hook).
 * @returns {{destroy: () => void}}
 */
export function mountWeekend(host, model, opts, buildBody, kind) {
  // Held across the previous mount's destroy, which empties the host.
  return holdPage(() => mountNow(host, model, opts, buildBody, kind));
}

function mountNow(host, model, opts, buildBody, kind) {
  const previous = MOUNTED.get(host);
  const carriedFocus = previous ? previous.activeId() : (ORPHAN_FOCUS.get(host) ?? null);
  // A remount of the Bowls page (a pick, a filter) keeps the box where the reader left it.
  let carriedTop = host.querySelector('.wk-scroll--tall')?.scrollTop ?? null;
  ORPHAN_FOCUS.delete(host);
  previous?.destroy();

  const state = { day: model.day ?? null, width: opts.width ?? (host.clientWidth || FALLBACK_WIDTH),
    stripOpen: null };
  let disposers = [];
  let focusId = carriedFocus;
  let forceFocus = null;
  let shownDay = null;
  let shownClock = null;

  const api = {
    onDispose(fn) {
      disposers.push(fn);
    },
    setDay(day, focus = null) {
      state.day = day;
      forceFocus = focus;
      render();
      opts.onDay?.(day);
    },
    rerender: () => render(),
    state,
  };

  function activeId() {
    const a = document.activeElement;
    return a && host.contains(a) ? (a.dataset?.wkId ?? null) : null;
  }

  // A day pick, resize, theme or clock tick rebuilds here without passing through the app.
  const render = () => holdPage(renderNow);

  function renderNow() {
    focusId = forceFocus ?? activeId() ?? focusId;
    forceFocus = null;
    for (const fn of disposers) fn();
    disposers = [];
    const ctx = makeContext(model, opts, state);
    // A rebuild of the same day keeps the grid's and the day tabs' sideways scroll (WR-02).
    const keepGrid = ctx.day === shownDay ? (host.querySelector('.wk-scroll')?.scrollLeft ?? 0) : 0;
    const keepTabs = host.querySelector('.wk-days')?.scrollLeft ?? 0;
    // The Bowls box keeps its up-and-down place across every rebuild (clock, width, theme).
    const keepTop = host.querySelector('.wk-scroll--tall')?.scrollTop ?? carriedTop;
    carriedTop = null;
    const root = el('div', `wk-root wk-root--${kind}`);
    root.dataset.sport = model.sport;
    root.append(buildControls(ctx, api));
    if (model.missing) {
      const weeks = model.weeks ?? [];
      const at = weeks.findIndex((w) => w.label === model.weekLabel);
      const back = at > 0 ? weeks[at - 1].label : null;
      root.append(el('p', 'wk-error', `This build has no schedule for ${model.weekLabel}. `
        + `Reload the page${back ? ` or step back to ${back}` : ''}.`));
    } else if (model.games.length === 0) {
      const empty = el('div', 'wk-empty');
      empty.append(
        el('p', 'wk-empty-title', 'No games this weekend'),
        el('p', 'wk-empty-body', `The schedule has no games for ${model.weekLabel} yet. `
          + 'Step back to a past week to see final crews.'),
      );
      root.append(empty);
    } else {
      for (const node of buildBody(ctx, api)) root.append(node);
    }
    host.replaceChildren(root);
    const scroller = host.querySelector('.wk-scroll');
    if (scroller && keepGrid) scroller.scrollLeft = keepGrid;
    if (scroller?.classList.contains('wk-scroll--tall')) {
      if (keepTop != null) scroller.scrollTop = keepTop;
      else scrollToToday(scroller, ctx);
    }
    const tabs = host.querySelector('.wk-days');
    if (tabs && keepTabs) tabs.scrollLeft = keepTabs;
    shownDay = ctx.day;
    shownClock = clockKey(ctx);
    if (focusId) {
      const target = [...host.querySelectorAll('[data-wk-id]')].find((n) => n.dataset.wkId === focusId);
      target?.focus({ preventScroll: true });
    }
    focusId = null;
  }

  // Resize rebuilds with the new pixels per hour; rows keep their heights.
  let resizeTimer = null;
  let seenWidth = host.clientWidth;
  const resizeObserver = new ResizeObserver(() => {
    const w = host.clientWidth;
    if (w === 0 || Math.abs(w - seenWidth) < 1) return;
    seenWidth = w;
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => {
      state.width = w;
      render();
    }, RESIZE_DEBOUNCE_MS);
  });
  resizeObserver.observe(host);
  const stopTheme = onThemeChange(() => render());
  // A fixed Date is a test clock, and nothing in a past week moves with the clock; otherwise
  // the view re-reads the clock every minute and rebuilds only when a cell state changed.
  const tick = () => {
    if (clockKey(makeContext(model, opts, state)) !== shownClock) render();
  };
  const clockTimer = opts.now instanceof Date || model.past ? null : setInterval(tick, TICK_MS);

  const instance = {
    activeId,
    destroy() {
      clearTimeout(resizeTimer);
      if (clockTimer != null) clearInterval(clockTimer);
      resizeObserver.disconnect();
      stopTheme();
      for (const fn of disposers) fn();
      disposers = [];
      // A host that destroys one view and mounts the next (Map to Timeline) leaves no previous
      // instance to carry focus from, so a focused view switch is remembered for this tick.
      const focused = activeId();
      if (focused?.startsWith('wview:')) {
        ORPHAN_FOCUS.set(host, focused);
        queueMicrotask(() => ORPHAN_FOCUS.delete(host));
      }
      host.replaceChildren();
      if (MOUNTED.get(host) === instance) MOUNTED.delete(host);
    },
  };
  MOUNTED.set(host, instance);
  render();
  return { destroy: instance.destroy };
}

/**
 * Desktop timeline view (481px and up).
 * @returns {{destroy: () => void}}
 */
export function renderWeekend(host, model, opts = {}) {
  return mountWeekend(host, model, opts, buildDesktopBody, 'grid');
}
