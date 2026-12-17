/**
 * The College Football Playoff national championship emblem: the CFP football mark (two gold
 * arcs around four laces) from the title game's logo, its NATIONAL CHAMPIONSHIP lettering
 * removed (see site/logos/README.md), shown beside the trophy icon on the
 * title game only, in the Crews game list, the hover tooltip and the game panel.
 *
 * Always decorative: the text beside it (or the cell's hidden label) says "CFP championship".
 * The `<img>` cannot see page CSS, so a theme flip swaps it to the generated dark file, as the
 * network and conference logos do.
 */

import { gameTypeInfo } from './format.js';
import { currentTheme, onThemeChange } from './theme.js';

const FILE = 'logos/marks/cfp-national-championship.svg';
const DARK_FILE = 'logos/dark/marks/cfp-national-championship.svg';
// The emblem's viewBox is 99.2 x 132.4; drawn 16px high it is 12px wide.
const WIDTH = 12;
const HEIGHT = 16;

/** True when telecast `i` is the CFP national championship game. */
export function isTitleGame(data, i) {
  return gameTypeInfo(data, i)?.kind === 'playoff' && data.t.playoff_round?.[i] === 'championship';
}

let themeWatch = null;

function watchTheme() {
  if (themeWatch) return;
  themeWatch = onThemeChange((theme) => {
    for (const img of document.querySelectorAll('img.title-mark')) img.src = theme === 'dark' ? DARK_FILE : FILE;
  });
}

/**
 * The emblem as a decorative `<img class="title-mark">`. A file that fails to load is removed,
 * never left as a broken image; the trophy icon beside it still marks the game.
 * @returns {HTMLImageElement}
 */
export function titleGameMark() {
  const img = document.createElement('img');
  img.className = 'title-mark';
  img.addEventListener('error', () => img.remove(), { once: true });
  img.src = currentTheme() === 'dark' ? DARK_FILE : FILE;
  watchTheme();
  img.alt = '';
  img.setAttribute('aria-hidden', 'true');
  img.title = 'CFP national championship';
  img.setAttribute('width', String(WIDTH));
  img.setAttribute('height', String(HEIGHT));
  img.decoding = 'async';
  return img;
}

/**
 * The CFP football mark for a This weekend cell or phone row (user 2026-12-16: every CFP game
 * carries the official CFP mark in its box). The caller picks the file by the ground the mark
 * sits on, not the page theme: a deepened network fill with white text takes the dark-theme
 * file (light laces) in both themes. The weekend view rebuilds on a theme flip, so this mark
 * is not on the `title-mark` theme watch. Decorative; a failed load removes it.
 * @param {{onDark: boolean, title: string}} opts
 * @returns {HTMLImageElement}
 */
export function cfpMark({ onDark, title }) {
  const img = document.createElement('img');
  img.className = 'cfp-mark-img';
  img.addEventListener('error', () => img.remove(), { once: true });
  img.src = onDark ? DARK_FILE : FILE;
  img.alt = '';
  img.setAttribute('aria-hidden', 'true');
  img.title = title;
  img.setAttribute('width', String(WIDTH));
  img.setAttribute('height', String(HEIGHT));
  img.decoding = 'async';
  return img;
}
