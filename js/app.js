/* The Sydney Adventure — adults-only NSW going-out guide PWA.
 * Dependency-free vanilla JS, single IIFE.
 *
 * Pure helpers live at the top (no DOM access) so they can be unit-tested
 * in node: `node -e "const t=require('./js/app.js'); ..."`. The DOM app
 * only boots when `document` exists.
 *
 * Privacy rule: the postcode is held in memory only (postcodeCode /
 * postcodeLoc) and is NEVER written to localStorage, cookies, or any
 * server. Only three localStorage keys are used: tsa-settings,
 * tsa-favourites, tsa-plan.
 */
(() => {
'use strict';

/* ==================== pure helpers ==================== */

const DAY_NAMES = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const MONTH_NAMES = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

const CATEGORIES = [
  ['food-drink', 'Food & Drink'],
  ['live', 'Live'],
  ['arts-culture', 'Arts & Culture'],
  ['outdoors', 'Outdoors'],
  ['water', 'Water'],
  ['markets', 'Markets'],
  ['experiences', 'Experiences']
];

const INTERESTS = [
  ['music', 'Live music'],
  ['comedy', 'Comedy'],
  ['theatre', 'Theatre'],
  ['film', 'Film'],
  ['art', 'Art & galleries'],
  ['history', 'History'],
  ['food', 'Food'],
  ['drinks', 'Drinks'],
  ['markets', 'Markets'],
  ['hiking', 'Hiking'],
  ['beach', 'Beaches'],
  ['adventure', 'Adventure'],
  ['wildlife', 'Wildlife'],
  ['stargazing', 'Stargazing'],
  ['classes', 'Classes & workshops'],
  ['nightlife', 'Nightlife']
];
const INTEREST_KEYS = INTERESTS.map(x => x[0]);

/* ---- decorative category photos (illustrations, never venue lookalikes) ---- */
const U = 'https://images.unsplash.com/';
const Q = '?auto=format&fit=crop&w=800&q=60';
const CATEGORY_PHOTOS = {
  'food-drink': [
    U + 'photo-1517248135467-4c7edcad34c4' + Q, // restaurant dining room
    U + 'photo-1414235077428-338989a2e8c0' + Q, // plated fine dining
    U + 'photo-1514362545857-3bc16c4c7d1b' + Q  // cocktails at a bar
  ],
  live: [
    U + 'photo-1501281668745-f7f57925c3b4' + Q, // concert crowd
    U + 'photo-1470229722913-7c0e2dbbafd3' + Q, // stage lights
    U + 'photo-1514525253161-7a46d19cd819' + Q  // gig, hands in the air
  ],
  'arts-culture': [
    U + 'photo-1554907984-15263bfd63bd' + Q,    // gallery wall
    U + 'photo-1566127444979-b3d2b654e3d7' + Q, // museum hall
    U + 'photo-1531058020387-3be344556be6' + Q  // exhibition space
  ],
  outdoors: [
    U + 'photo-1551632811-561732d1e306' + Q, // hiking trail
    U + 'photo-1470071459604-3b5ec3a7fe05' + Q, // misty hills
    U + 'photo-1506905925346-21bda4d32df4' + Q  // mountain peak
  ],
  water: [
    U + 'photo-1507525428034-b723cf961d3e' + Q, // beach
    U + 'photo-1502680390469-be75c86b636f' + Q, // surfer
    U + 'photo-1530549387789-4c1017266635' + Q  // pool lanes
  ],
  markets: [
    U + 'photo-1488459716781-31db52582fe9' + Q, // produce market
    U + 'photo-1542838132-92c53300491e' + Q     // market shelves
  ],
  experiences: [
    U + 'photo-1556910103-1c02745aae4d' + Q, // cooking class kitchen
    U + 'photo-1452860606245-08befc0ff44b' + Q  // craft supplies
  ]
};

/* Deterministic photo pick per activity so cards are stable across renders. */
function photoFor(a) {
  const pack = CATEGORY_PHOTOS[(a && a.category)] || CATEGORY_PHOTOS['food-drink'];
  const s = String((a && a.id) || '');
  let h = 0;
  for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) >>> 0;
  return pack[h % pack.length];
}

function esc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  }[c]));
}

function parseDay(s) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(s || '').trim());
  if (!m) return null;
  const d = new Date(+m[1], +m[2] - 1, +m[3], 12, 0, 0); // noon: immune to DST edges
  if (d.getFullYear() !== +m[1] || d.getMonth() !== +m[2] - 1 || d.getDate() !== +m[3]) return null;
  return d;
}

function startOfDay(d) {
  const x = new Date(d);
  x.setHours(0, 0, 0, 0);
  return x;
}

function daysBetween(a, b) {
  return Math.round((startOfDay(b) - startOfDay(a)) / 86400000);
}

function addDays(d, n) {
  const x = new Date(d);
  x.setDate(x.getDate() + n);
  return x;
}

function fmtDay(d) {
  return DAY_NAMES[d.getDay()] + ' ' + d.getDate() + ' ' + MONTH_NAMES[d.getMonth()];
}

function fmtDayYear(d) {
  return fmtDay(d) + ' ' + d.getFullYear();
}

function isoDay(d) {
  const p = n => String(n).padStart(2, '0');
  return d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate());
}

function haversineKm(lat1, lon1, lat2, lon2) {
  const R = 6371;
  const toRad = Math.PI / 180;
  const dLat = (lat2 - lat1) * toRad;
  const dLon = (lon2 - lon1) * toRad;
  const a = Math.sin(dLat / 2) ** 2 +
    Math.cos(lat1 * toRad) * Math.cos(lat2 * toRad) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(a));
}

const DRIVE_KMH = 40; // honest heuristic: suburban driving with lights

function driveMinutes(km) {
  return (km / DRIVE_KMH) * 60;
}

function driveLabel(mins) {
  const r = Math.max(5, Math.round(mins / 5) * 5);
  return '~' + r + ' min drive (est.)';
}

function activityDrive(a, loc) {
  if (!loc || a.lat == null || a.lng == null) return null;
  return driveMinutes(haversineKm(loc.lat, loc.lng, a.lat, a.lng));
}

function base64urlEncode(str) {
  let b64;
  if (typeof btoa !== 'undefined') {
    b64 = btoa(unescape(encodeURIComponent(str)));
  } else {
    b64 = Buffer.from(str, 'utf8').toString('base64');
  }
  return b64.replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

function base64urlDecode(s) {
  let b64 = String(s).replace(/-/g, '+').replace(/_/g, '/');
  while (b64.length % 4) b64 += '=';
  if (typeof atob !== 'undefined') {
    return decodeURIComponent(escape(atob(b64)));
  }
  return Buffer.from(b64, 'base64').toString('utf8');
}

function priceLabel(a) {
  if (a.price_aud === 0) return 'Free entry';
  if (a.price_aud == null) return 'Price: see official site';
  return '$' + a.price_aud;
}

function categoryLabel(c) {
  const f = CATEGORIES.find(x => x[0] === c);
  return f ? f[1] : String(c || 'Other');
}

function indoorLabel(v) {
  if (v === 'indoor') return 'Indoor';
  if (v === 'outdoor') return 'Outdoor';
  if (v === 'both') return 'Indoor & outdoor';
  return '';
}

function bucketMinutes(b) {
  if (b === '15') return 15;
  if (b === '30') return 30;
  if (b === '60') return 60;
  if (b === '120') return 120;
  return Infinity;
}

function bucketLabel(b) {
  if (b === '15') return '15 min';
  if (b === '30') return '30 min';
  if (b === '60') return '1 hour';
  if (b === '120') return '2 hours';
  return 'any distance';
}

function nextWiderBucket(b) {
  const order = ['15', '30', '60', '120', 'any'];
  const i = order.indexOf(b);
  return i >= 0 && i < order.length - 1 ? order[i + 1] : null;
}

/* ---- Sydney-local weekend math (NSW observes daylight saving) ---- */

function sydneyToday() {
  // Calendar date in Australia/Sydney, as YYYY-MM-DD.
  return new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Australia/Sydney', year: 'numeric', month: '2-digit', day: '2-digit'
  }).format(new Date());
}

function sydneyWeekend() {
  // This Fri–Sun in Sydney terms. Weekday arithmetic is calendar-based, so it
  // is identical in every device timezone.
  const today = parseDay(sydneyToday());
  const sinceFri = (today.getDay() - 5 + 7) % 7; // Fri=5
  const fri = addDays(today, -sinceFri);
  return { fri: fri, sat: addDays(fri, 1), sun: addDays(fri, 2) };
}

function weekendOverlap(a, wk) {
  // Evergreen listings (no dates) always count as "on this weekend".
  if (!a.date_start) return true;
  const s = parseDay(a.date_start);
  if (!s) return true;
  const e = a.date_end ? parseDay(a.date_end) : s;
  if (!e) return true;
  const fri = startOfDay(wk.fri), sun = startOfDay(wk.sun);
  return startOfDay(s) <= sun && startOfDay(e) >= fri;
}

function nextPublicHoliday(holidays, todayIso) {
  const periods = (holidays && holidays.periods) || [];
  const t = parseDay(todayIso);
  if (!t) return null;
  let best = null, bestAway = Infinity;
  for (const p of periods) {
    if (!p || p.type !== 'public_holiday') continue;
    const s = parseDay(p.start);
    if (!s) continue;
    const away = daysBetween(t, s);
    if (away >= 0 && away <= 21 && away < bestAway) { best = p; bestAway = away; }
  }
  return best;
}

function dateBadge(a) {
  const s = parseDay(a.date_start);
  if (!s) return '';
  const e = a.date_end ? parseDay(a.date_end) : null;
  if (e && isoDay(e) !== isoDay(s)) return fmtDay(s) + ' – ' + fmtDay(e);
  return fmtDay(s);
}

/* ---- filtering / sorting (pure; f = filter args) ---- */

function filterActivities(list, f) {
  const q = (f.q || '').trim().toLowerCase();
  const interests = f.interests || [];
  const out = list.filter(a => {
    if (f.category && f.category !== 'all' && a.category !== f.category) return false;
    if (interests.length && !((a.interests || []).some(i => interests.includes(i)))) return false;
    if (f.indoor && f.indoor !== 'any') {
      const v = a.indoor || 'both';
      if (v !== 'both' && v !== f.indoor) return false;
    }
    if (f.freeOnly && a.price_aud !== 0) return false;
    if (f.weekendOnly && f.weekend && !weekendOverlap(a, f.weekend)) return false;
    if (q) {
      const hay = (a.name + ' ' + (a.description || '') + ' ' + (a.suburb || '')).toLowerCase();
      if (!hay.includes(q)) return false;
    }
    if (f.loc && f.bucketMin !== Infinity) {
      const mins = activityDrive(a, f.loc);
      if (mins == null || mins > f.bucketMin) return false;
    }
    return true;
  });

  const byName = (x, y) => String(x.name).localeCompare(String(y.name));

  if (f.sort === 'nearest' && f.loc) {
    out.sort((x, y) => {
      const dx = activityDrive(x, f.loc);
      const dy = activityDrive(y, f.loc);
      return (dx == null ? Infinity : dx) - (dy == null ? Infinity : dy) || byName(x, y);
    });
  } else if (f.sort === 'cheapest') {
    out.sort((x, y) =>
      (x.price_aud == null ? Infinity : x.price_aud) - (y.price_aud == null ? Infinity : y.price_aud) ||
      byName(x, y));
  } else if (f.sort === 'az') {
    out.sort(byName);
  } else {
    sortSuggested(out, f.matchInterests || []);
  }
  return out;
}

function sortSuggested(list, matchInterests) {
  // interest-match count (settings interests) desc → live first → A–Z.
  // Sample listings (live:false) always sort after live ones.
  const score = a => (a.interests || []).filter(i => matchInterests.includes(i)).length;
  list.sort((x, y) =>
    score(y) - score(x) ||
    ((y.live ? 1 : 0) - (x.live ? 1 : 0)) ||
    String(x.name).localeCompare(String(y.name)));
  return list;
}

function recommended(list, f) {
  // f: { matchInterests, loc, bucketMin }
  const ints = f.matchInterests || [];
  if (!ints.length) return [];
  return list.filter(a => {
    if (a.live !== true) return false; // never recommend sample listings
    if (!((a.interests || []).some(i => ints.includes(i)))) return false;
    if (f.loc && f.bucketMin !== Infinity) {
      const m = activityDrive(a, f.loc);
      if (m == null || m > f.bucketMin) return false;
    }
    return true;
  }).slice(0, 12);
}

/* ---- weekend planner blocks ---- */

function planBlocks() {
  // The next 8 Fri–Sun weekends in Sydney terms.
  const wk = sydneyWeekend();
  const blocks = [];
  for (let i = 0; i < 8; i++) {
    const fri = addDays(wk.fri, i * 7);
    const sun = addDays(fri, 2);
    blocks.push({
      start: isoDay(fri),
      end: isoDay(sun),
      label: 'Fri ' + fri.getDate() + ' – Sun ' + sun.getDate() + ' ' + MONTH_NAMES[sun.getMonth()]
    });
  }
  return blocks;
}

/* ---- plan sharing ---- */

function encodePlan(plan) {
  return base64urlEncode(JSON.stringify(plan));
}

function decodePlan(s) {
  const arr = JSON.parse(base64urlDecode(s));
  if (!Array.isArray(arr)) throw new Error('plan is not an array');
  return arr.filter(e =>
    e && typeof e.id === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(e.date || '') && parseDay(e.date));
}

function planText(blockLabel, days) {
  // days: [{ date: Date, items: [activity] }]
  const lines = ['The Sydney Adventure — weekend plan', blockLabel, ''];
  for (const d of days) {
    lines.push(fmtDay(d.date));
    if (!d.items.length) {
      lines.push('• Nothing planned yet');
    }
    for (const a of d.items) {
      lines.push('• ' + a.name + ' — ' + (a.suburb || 'NSW') + ' — ' + priceLabel(a) +
        (a.booking_url ? ' — ' + a.booking_url : ''));
    }
    lines.push('');
  }
  return lines.join('\n').trimEnd();
}

// Export pure API for node tests (no-op in browsers).
if (typeof module !== 'undefined' && module.exports) {
  module.exports = {
    esc, parseDay, startOfDay, daysBetween, addDays, fmtDay, fmtDayYear, isoDay,
    haversineKm, driveMinutes, driveLabel, activityDrive,
    base64urlEncode, base64urlDecode,
    priceLabel, categoryLabel, indoorLabel, bucketMinutes, bucketLabel, nextWiderBucket,
    sydneyToday, sydneyWeekend, weekendOverlap, nextPublicHoliday, dateBadge,
    filterActivities, sortSuggested, recommended,
    planBlocks, encodePlan, decodePlan, planText,
    CATEGORIES, INTERESTS, INTEREST_KEYS, CATEGORY_PHOTOS, photoFor
  };
}

/* ==================== app state & DOM ==================== */

const LS_SETTINGS = 'tsa-settings';
const LS_FAVS = 'tsa-favourites';
const LS_PLAN = 'tsa-plan';

let settings, favourites, plan;
let activities = null; // null = not loaded / load failed; [] = loaded but empty
let holidays = null;
let postcodes = null;
// Postcode is session-only: held in memory, never persisted anywhere.
let postcodeCode = null; // the raw 4-digit string the user typed, or null
let postcodeLoc = null;  // { suburb, lat, lng } | null
let postcodeState = 'unset'; // unset | ok | unknown | nolookup
let filters = {
  category: 'all', interests: new Set(), indoor: 'any',
  freeOnly: false, weekendOnly: false, q: '',
  bucket: 'any', sort: 'suggested'
};
let currentTab = 'find';
let planBlockIdx = 0;
let PLAN_BLOCKS = [];
let plandateActivityId = null;
let searchTimer = null;
let toastTimer = null;

function $(id) { return document.getElementById(id); }

/* ---------- storage (exactly three whitelisted keys) ---------- */

function loadSettings() {
  const out = { interests: [] };
  try {
    const raw = localStorage.getItem(LS_SETTINGS);
    if (!raw) return out;
    const s = JSON.parse(raw);
    if (s && Array.isArray(s.interests)) {
      out.interests = s.interests.filter(i => INTEREST_KEYS.includes(i));
    }
  } catch (e) { /* corrupted: fall back to defaults */ }
  return out;
}

function loadFavs() {
  try {
    const v = JSON.parse(localStorage.getItem(LS_FAVS) || '[]');
    return Array.isArray(v) ? v.filter(x => typeof x === 'string') : [];
  } catch (e) { return []; }
}

function loadPlan() {
  try {
    const v = JSON.parse(localStorage.getItem(LS_PLAN) || '[]');
    if (!Array.isArray(v)) return [];
    return v.filter(e => e && typeof e.id === 'string' && parseDay(e.date));
  } catch (e) { return []; }
}

function saveSettings() { try { localStorage.setItem(LS_SETTINGS, JSON.stringify(settings)); } catch (e) {} }
function saveFavs() { try { localStorage.setItem(LS_FAVS, JSON.stringify(favourites)); } catch (e) {} }
function savePlan() { try { localStorage.setItem(LS_PLAN, JSON.stringify(plan)); } catch (e) {} }

/* ---------- boot ---------- */

function boot() {
  settings = loadSettings();
  favourites = loadFavs();
  plan = loadPlan();
  filters.interests = new Set(settings.interests);
  PLAN_BLOCKS = planBlocks();

  bindUI();
  buildSettingsInterests();
  syncFilterUI();
  renderPostcodeNote(); // honest unset copy + travel gating before data arrives

  loadAll().then(() => {
    renderAll();
    checkSharedPlan();
  });
}

async function fetchJson(path) {
  try {
    const r = await fetch(path, { cache: 'no-store' });
    if (!r.ok) return null;
    return await r.json();
  } catch (e) {
    return null;
  }
}

async function loadAll() {
  const [a, h, p] = await Promise.all([
    fetchJson('data/activities.json'),
    fetchJson('data/holidays.json'),
    fetchJson('data/postcodes.json')
  ]);
  activities = (a && Array.isArray(a.activities)) ? a.activities : null;
  holidays = h;
  postcodes = p;
}

function renderAll() {
  if (activities === null) {
    $('results').innerHTML =
      '<div class="empty"><p>We couldn\u2019t load the listings. Check your connection and try again.</p>' +
      '<p><button type="button" class="btn" data-action="retry-load">Try again</button></p></div>';
    $('results-count').textContent = '';
    $('recommended').hidden = true;
    return;
  }
  renderBanner();
  renderPostcodeNote();
  renderResults();
  renderSaved();
  renderPlan();
  updateSavedCount();
}

/* ---------- weekend banner ---------- */

function renderBanner() {
  const wk = sydneyWeekend();
  let text = 'This weekend: ' + fmtDay(wk.fri) + ' – ' + fmtDay(wk.sun);
  const ph = nextPublicHoliday(holidays, sydneyToday());
  if (ph) text += ' · ' + ph.name + ' ' + fmtDay(parseDay(ph.start));
  $('weekend-banner-text').textContent = text;
  $('weekend-banner').hidden = false;
}

/* ---------- postcode (memory-only) ---------- */

function resolvePostcode() {
  postcodeLoc = null;
  postcodeState = 'unset';
  if (!postcodeCode) return;
  const table = postcodes && postcodes.postcodes;
  if (!table || Object.keys(table).length === 0) {
    postcodeState = 'nolookup';
    return;
  }
  const hit = table[postcodeCode];
  if (hit && hit.lat != null && hit.lng != null) {
    postcodeLoc = { suburb: hit.suburb || postcodeCode, lat: +hit.lat, lng: +hit.lng };
    postcodeState = 'ok';
  } else {
    postcodeState = 'unknown';
  }
}

function nswRangeWarn() {
  if (postcodeCode && (+postcodeCode < 1000 || +postcodeCode > 2999)) {
    return ' (Note: ' + postcodeCode + ' is outside the usual NSW 1000\u20132999 range \u2014 accepted anyway.)';
  }
  return '';
}

function renderPostcodeNote() {
  const note = $('postcode-note');
  const travel = $('travel-select');
  const sort = $('sort-select');
  const nearestOpt = sort.querySelector('option[value="nearest"]');
  const gated = postcodeState === 'ok';

  // Travel filter and nearest sort are hard-gated on a resolved postcode.
  travel.disabled = !gated;
  nearestOpt.disabled = !gated;
  if (!gated) {
    filters.bucket = 'any';
    travel.value = 'any';
    if (filters.sort === 'nearest') { filters.sort = 'suggested'; sort.value = 'suggested'; }
  }

  const warn = nswRangeWarn();
  if (postcodeState === 'ok') {
    note.textContent = 'Near ' + postcodeLoc.suburb + ' ' + postcodeCode +
      ' \u2014 drive times are estimates. Your postcode is never stored.' + warn;
  } else if (postcodeState === 'unknown' || postcodeState === 'nolookup') {
    note.textContent = 'We couldn\u2019t pin postcode ' + postcodeCode +
      ' \u2014 no location data for it. Drive times are off for now.' + warn;
  } else {
    note.textContent = 'Enter your postcode for drive-time estimates \u2014 it\u2019s used for this session only, never stored.';
  }
}

function handlePostcodeInput(raw) {
  const v = String(raw == null ? '' : raw).trim();
  if (v && !/^\d{4}$/.test(v)) {
    toast('Postcode must be 4 digits');
    $('postcode-input').value = postcodeCode || '';
    return;
  }
  postcodeCode = v || null;
  resolvePostcode();
  renderPostcodeNote();
  renderResults(); // re-gates Recommended, re-sorts, re-applies the travel bucket
}

/* ---------- filters UI ---------- */

function renderCategoryChips() {
  const el = $('category-chips');
  let html = '<button type="button" class="chip" data-action="set-category" data-category="all" aria-pressed="' +
    (filters.category === 'all' ? 'true' : 'false') + '">All</button>';
  for (const [val, label] of CATEGORIES) {
    html += '<button type="button" class="chip" data-action="set-category" data-category="' + val +
      '" aria-pressed="' + (filters.category === val ? 'true' : 'false') + '">' + esc(label) + '</button>';
  }
  el.innerHTML = html;
}

function renderInterestChips() {
  const el = $('interest-chips');
  el.innerHTML = INTERESTS.map(([val, label]) =>
    '<button type="button" class="chip" data-action="toggle-interest" data-interest="' + val +
    '" aria-pressed="' + (filters.interests.has(val) ? 'true' : 'false') + '">' + esc(label) + '</button>'
  ).join('');
}

function syncFilterUI() {
  renderCategoryChips();
  renderInterestChips();
  $('indoor-select').value = filters.indoor;
  $('travel-select').value = filters.bucket;
  $('sort-select').value = filters.sort;
  $('search-input').value = filters.q;
  $('free-toggle').setAttribute('aria-pressed', String(filters.freeOnly));
  $('weekend-toggle').setAttribute('aria-pressed', String(filters.weekendOnly));
}

function currentFilterArgs() {
  return {
    category: filters.category,
    interests: Array.from(filters.interests),
    indoor: filters.indoor,
    freeOnly: filters.freeOnly,
    weekendOnly: filters.weekendOnly,
    q: filters.q,
    bucketMin: bucketMinutes(filters.bucket),
    loc: postcodeState === 'ok' ? postcodeLoc : null,
    sort: filters.sort,
    matchInterests: settings.interests,
    weekend: sydneyWeekend()
  };
}

/* ---------- cards ---------- */

function cardHTML(a) {
  const fav = favourites.includes(a.id);
  const url = a.booking_url || (a.source && a.source.url) || '';

  const badges = ['<span class="badge">' + esc(categoryLabel(a.category)) + '</span>'];
  const indoor = indoorLabel(a.indoor);
  if (indoor) badges.push('<span class="badge">' + esc(indoor) + '</span>');
  if (a.price_aud === 0) badges.push('<span class="badge badge-free">Free entry</span>');
  if (a.date_start) {
    const db = dateBadge(a);
    if (db) badges.push('<span class="badge badge-date">' + esc(db) + '</span>');
  }
  if (a.live === false) badges.push('<span class="badge badge-sample">Sample listing</span>');

  const where = [a.suburb, a.zone].filter(Boolean).join(' · ');
  let meta = '';
  if (where) meta += '<p class="card-meta">' + esc(where) + '</p>';
  if (postcodeState === 'ok') {
    const mins = activityDrive(a, postcodeLoc);
    if (mins != null) meta += '<p class="card-meta">' + esc(driveLabel(mins)) + '</p>';
  }
  meta += '<p class="card-meta"><strong>' + esc(priceLabel(a)) + '</strong></p>';
  if (a.duration) meta += '<p class="card-meta">' + esc(a.duration) + '</p>';
  if (a.time_note) meta += '<p class="card-meta">' + esc(a.time_note) + '</p>';

  let actions = '';
  if (url) {
    actions += '<a class="btn btn-secondary" href="' + esc(url) +
      '" target="_blank" rel="noopener">Details</a>';
  }
  actions += '<button type="button" class="btn" data-action="open-plan-date" data-id="' +
    esc(a.id) + '">+ Plan</button>';

  return '<article class="card" data-card-id="' + esc(a.id) + '">' +
    '<div class="card-top"><h3>' +
    (url
      ? '<a href="' + esc(url) + '" target="_blank" rel="noopener">' + esc(a.name) + '</a>'
      : esc(a.name)) +
    '</h3>' +
    '<button type="button" class="fav-btn" data-action="toggle-fav" data-id="' + esc(a.id) +
    '" aria-pressed="' + (fav ? 'true' : 'false') +
    '" aria-label="' + (fav ? 'Remove from favourites' : 'Save to favourites') + '">' +
    (fav ? '♥' : '♡') + '</button></div>' +
    '<img class="card-photo" src="' + esc(photoFor(a)) + '" alt="" loading="lazy">' +
    '<div class="card-body">' +
    '<div class="card-badges">' + badges.join('') + '</div>' +
    (a.description ? '<p class="card-desc">' + esc(a.description) + '</p>' : '') +
    meta +
    '<div class="card-actions">' + actions + '</div>' +
    '</div></article>';
}

function recoCardHTML(a) {
  const lines = ['<p>' + esc([a.suburb, priceLabel(a)].filter(Boolean).join(' · ')) + '</p>'];
  if (postcodeState === 'ok') {
    const mins = activityDrive(a, postcodeLoc);
    if (mins != null) lines.push('<p>' + esc(driveLabel(mins)) + '</p>');
  }
  return '<div class="reco-card" data-action="open-reco" data-id="' + esc(a.id) +
    '" tabindex="0" role="button" aria-label="' + esc(a.name) + ' — show in results">' +
    '<img src="' + esc(photoFor(a)) + '" alt="" loading="lazy">' +
    '<div class="reco-card-body"><h3>' + esc(a.name) + '</h3>' + lines.join('') + '</div>' +
    '</div>';
}

function openReco(id) {
  const cards = document.querySelectorAll('#results .card');
  for (const el of cards) {
    if (el.dataset.cardId === id) {
      el.scrollIntoView({ behavior: 'smooth', block: 'center' });
      el.style.outline = '3px solid #131313';
      el.style.outlineOffset = '2px';
      setTimeout(() => { el.style.outline = ''; el.style.outlineOffset = ''; }, 1600);
      return;
    }
  }
  toast('Adjust filters to see it');
}

/* ---------- results ---------- */

function resultsCountHTML(n) {
  const parts = [n + (n === 1 ? ' place' : ' places')];
  if (filters.category !== 'all') parts.push(categoryLabel(filters.category));
  if (filters.freeOnly) parts.push('free entry');
  if (filters.weekendOnly) parts.push('on this weekend');
  if (filters.indoor !== 'any') parts.push(indoorLabel(filters.indoor).toLowerCase());
  if (filters.q) parts.push('matching \u201c' + filters.q + '\u201d');
  if (postcodeState === 'ok' && filters.bucket !== 'any') parts.push('under ' + bucketLabel(filters.bucket));
  return parts.join(' · ');
}

function emptyStateHTML() {
  const bits = ['Nothing found'];
  if (filters.category !== 'all') bits.push('in ' + categoryLabel(filters.category));
  if (filters.freeOnly) bits.push('with free entry');
  if (filters.weekendOnly) bits.push('on this weekend');
  if (filters.q) bits.push('matching \u201c' + filters.q + '\u201d');
  if (postcodeState === 'ok' && filters.bucket !== 'any') bits.push('under ' + bucketLabel(filters.bucket));

  let html = '<div class="empty"><p>' + esc(bits.join(' ') + '.') + '</p>';
  if (postcodeState === 'ok' && filters.bucket !== 'any') {
    html += '<p>Try a wider travel time.</p>';
  }
  const wider = nextWiderBucket(filters.bucket);
  html += '<p>';
  if (wider && postcodeState === 'ok') {
    html += '<button type="button" class="btn btn-secondary" data-action="set-bucket" data-bucket="' + wider +
      '">' + (wider === 'any' ? 'Try any distance' : 'Try under ' + esc(bucketLabel(wider))) + '</button> ';
  }
  html += '<button type="button" class="btn btn-secondary" data-action="reset-filters">Show everything</button></p></div>';
  return html;
}

function renderRecommended() {
  const box = $('recommended');
  // Hidden entirely when the user has picked no interests.
  if (!settings.interests.length) { box.hidden = true; return; }
  const recos = recommended(activities, {
    matchInterests: settings.interests,
    loc: postcodeState === 'ok' ? postcodeLoc : null,
    bucketMin: bucketMinutes(filters.bucket)
  });
  if (!recos.length) { box.hidden = true; return; }
  box.hidden = false;
  $('recommended-row').innerHTML = recos.map(recoCardHTML).join('');
}

function renderResults() {
  if (activities === null) return;
  const list = filterActivities(activities, currentFilterArgs());
  $('results-count').textContent = resultsCountHTML(list.length);
  renderRecommended();
  $('results').innerHTML = list.length
    ? list.map(cardHTML).join('')
    : emptyStateHTML();
}

/* ---------- saved tab ---------- */

function updateSavedCount() {
  const el = $('saved-count');
  el.hidden = favourites.length === 0;
  el.textContent = favourites.length;
}

function renderSaved() {
  const byId = Object.fromEntries((activities || []).map(a => [a.id, a]));
  const items = favourites.map(id => byId[id]).filter(Boolean);
  $('saved-empty').hidden = items.length > 0;
  $('saved-list').innerHTML = items.map(cardHTML).join('');
  updateSavedCount();
}

function toggleFav(id) {
  const i = favourites.indexOf(id);
  if (i >= 0) favourites.splice(i, 1);
  else favourites.push(id);
  saveFavs();
  renderResults();
  renderSaved();
}

/* ---------- plan tab ---------- */

function currentBlock() {
  return PLAN_BLOCKS[planBlockIdx] || PLAN_BLOCKS[0];
}

function renderPlan() {
  const sel = $('plan-block-select');
  sel.innerHTML = PLAN_BLOCKS.map((b, i) =>
    '<option value="' + i + '"' + (i === planBlockIdx ? ' selected' : '') + '>' +
    esc(b.label) + '</option>'
  ).join('');

  const block = currentBlock();
  const byId = Object.fromEntries((activities || []).map(a => [a.id, a]));
  const start = parseDay(block.start);

  $('plan-days').innerHTML = [0, 1, 2].map(n => {
    const date = addDays(start, n);
    const iso = isoDay(date);
    const items = plan.filter(e => e.date === iso).map(e => byId[e.id]).filter(Boolean);
    const body = items.length
      ? items.map(a =>
        '<div class="plan-item"><div><div class="plan-item-name">' + esc(a.name) + '</div>' +
        '<div class="plan-item-sub">' + esc([a.suburb, priceLabel(a)].filter(Boolean).join(' · ')) + '</div></div>' +
        '<button type="button" class="plan-remove" data-action="remove-plan" data-id="' + esc(a.id) +
        '" data-date="' + iso + '" aria-label="Remove ' + esc(a.name) + '">✕</button></div>'
      ).join('')
      : '<p class="plan-empty-day">Nothing planned yet</p>';
    return '<div class="plan-day"><h3>' + esc(fmtDay(date)) + '</h3>' + body + '</div>';
  }).join('');
}

function addToPlan(id, date) {
  if (!plan.some(e => e.id === id && e.date === date)) {
    plan.push({ id, date });
    savePlan();
  }
  renderPlan();
}

/* ---------- plan date dialog ---------- */

function openPlanDate(id) {
  const a = (activities || []).find(x => x.id === id);
  if (!a) return;
  plandateActivityId = id;
  $('plandate-activity').textContent = a.name;
  const block = currentBlock();
  const input = $('plandate-input');
  input.min = block.start;
  input.max = block.end;
  input.value = block.start;
  $('plandate-error').hidden = true;
  const dlg = $('plandate-dialog');
  if (typeof dlg.showModal === 'function') dlg.showModal();
}

function savePlanDate() {
  const err = $('plandate-error');
  err.hidden = true;
  const date = $('plandate-input').value;
  const block = currentBlock();
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date) || !parseDay(date)) {
    err.textContent = 'Pick a valid date.';
    err.hidden = false;
    return;
  }
  if (date < block.start || date > block.end) {
    err.textContent = 'Pick a day inside the selected weekend.';
    err.hidden = false;
    return;
  }
  addToPlan(plandateActivityId, date);
  $('plandate-dialog').close();
  toast('Added to your plan');
}

/* ---------- sharing ---------- */

async function copyText(str, okMsg) {
  let ok = false;
  try {
    await navigator.clipboard.writeText(str);
    ok = true;
  } catch (e) {
    try {
      const ta = document.createElement('textarea');
      ta.value = str;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      ok = document.execCommand('copy');
      document.body.removeChild(ta);
    } catch (e2) { ok = false; }
  }
  toast(ok ? okMsg : 'Copy failed \u2014 your browser blocked it');
}

function shareLink() {
  // file:// guard: location.origin is 'null' off http(s), so fall back to the
  // current href (minus any hash).
  const base = /^https?:$/.test(location.protocol)
    ? location.origin + location.pathname
    : location.href.split('#')[0];
  copyText(base + '#plan=' + encodePlan(plan), 'Share link copied');
}

function shareText() {
  const block = currentBlock();
  const byId = Object.fromEntries((activities || []).map(a => [a.id, a]));
  const start = parseDay(block.start);
  const days = [0, 1, 2].map(n => {
    const date = addDays(start, n);
    const iso = isoDay(date);
    return { date, items: plan.filter(e => e.date === iso).map(e => byId[e.id]).filter(Boolean) };
  });
  copyText(planText(block.label, days), 'Itinerary copied as text');
}

function checkSharedPlan() {
  const h = location.hash || '';
  if (!h.startsWith('#plan=')) return;
  const box = $('plan-import');
  let decoded = null;
  try { decoded = decodePlan(h.slice(6)); } catch (e) { /* fall through */ }
  try { history.replaceState(null, '', location.pathname + location.search); } catch (e) { /* file:// */ }
  if (!decoded || !decoded.length) {
    box.hidden = false;
    box.innerHTML = '<p>That plan link didn\u2019t contain anything usable.</p>' +
      '<button type="button" class="btn btn-secondary" data-action="dismiss-plan">Dismiss</button>';
    return;
  }
  box.hidden = false;
  box.dataset.sharedPlan = JSON.stringify(decoded);
  box.innerHTML = '<p>This link has a weekend plan (' + decoded.length +
    (decoded.length === 1 ? ' activity' : ' activities') + ').</p>' +
    '<button type="button" class="btn btn-secondary" data-action="load-plan">Load plan</button> ' +
    '<button type="button" class="btn btn-secondary" data-action="dismiss-plan">Keep mine</button>';
}

function loadSharedPlan() {
  const box = $('plan-import');
  try {
    const arr = JSON.parse(box.dataset.sharedPlan || '[]');
    plan = Array.isArray(arr) ? arr.filter(e => e && typeof e.id === 'string' && parseDay(e.date)) : [];
  } catch (e) { plan = []; }
  savePlan();
  box.hidden = true;
  box.innerHTML = '';
  renderPlan();
  switchTab('plan');
  toast('Plan loaded');
}

/* ---------- settings ---------- */

function buildSettingsInterests() {
  $('settings-interests').innerHTML = INTERESTS.map(([val, label]) =>
    '<label class="interest-check"><input type="checkbox" value="' + val + '"> ' + esc(label) + '</label>'
  ).join('');
}

function fillSettingsForm() {
  $('settings-interests').querySelectorAll('input').forEach(cb => {
    cb.checked = settings.interests.includes(cb.value);
  });
  $('settings-error').hidden = true;
}

function openSettings() {
  fillSettingsForm();
  const dlg = $('settings-dialog');
  if (typeof dlg.showModal === 'function') dlg.showModal();
}

function saveSettingsForm() {
  const err = $('settings-error');
  err.hidden = true;
  const checked = Array.from($('settings-interests').querySelectorAll('input:checked')).map(cb => cb.value);
  settings.interests = checked.filter(v => INTEREST_KEYS.includes(v));
  saveSettings();
  filters.interests = new Set(settings.interests);
  renderInterestChips();
  renderResults();
  $('settings-dialog').close();
  toast('Settings saved');
}

function resetSettings() {
  if (!window.confirm('Clear all your interests?')) return;
  settings.interests = [];
  saveSettings();
  fillSettingsForm();
  filters.interests = new Set();
  renderInterestChips();
  renderResults();
  toast('Interests cleared');
}

/* ---------- tabs & toast ---------- */

function switchTab(name) {
  currentTab = name;
  document.querySelectorAll('.tab').forEach(t => {
    t.setAttribute('aria-pressed', t.dataset.tab === name ? 'true' : 'false');
  });
  $('view-find').hidden = name !== 'find';
  $('view-saved').hidden = name !== 'saved';
  $('view-plan').hidden = name !== 'plan';
  window.scrollTo(0, 0);
}

function toast(msg) {
  const el = $('toast');
  el.textContent = msg;
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, 2600);
}

/* ---------- events ---------- */

function bindUI() {
  // Single delegated click handler for every data-action.
  document.addEventListener('click', e => {
    const el = e.target.closest('[data-action]');
    if (!el) return;
    const action = el.dataset.action;
    if (action === 'tab') switchTab(el.dataset.tab);
    else if (action === 'focus-search') {
      const s = $('search-input');
      s.scrollIntoView({ behavior: 'smooth', block: 'center' });
      s.focus({ preventScroll: true });
    }
    else if (action === 'open-settings') openSettings();
    else if (action === 'set-category') {
      filters.category = el.dataset.category;
      renderCategoryChips();
      renderResults();
    }
    else if (action === 'toggle-interest') {
      const v = el.dataset.interest;
      if (filters.interests.has(v)) filters.interests.delete(v);
      else filters.interests.add(v);
      renderInterestChips();
      renderResults();
    }
    else if (action === 'toggle-free') {
      filters.freeOnly = !filters.freeOnly;
      el.setAttribute('aria-pressed', String(filters.freeOnly));
      renderResults();
    }
    else if (action === 'toggle-weekend') {
      filters.weekendOnly = !filters.weekendOnly;
      el.setAttribute('aria-pressed', String(filters.weekendOnly));
      renderResults();
    }
    else if (action === 'toggle-fav') toggleFav(el.dataset.id);
    else if (action === 'open-plan-date') openPlanDate(el.dataset.id);
    else if (action === 'open-reco') openReco(el.dataset.id);
    else if (action === 'set-bucket') {
      filters.bucket = el.dataset.bucket;
      $('travel-select').value = filters.bucket;
      renderResults();
    }
    else if (action === 'reset-filters') {
      filters = {
        category: 'all', interests: new Set(), indoor: 'any',
        freeOnly: false, weekendOnly: false, q: '',
        bucket: 'any', sort: 'suggested'
      };
      syncFilterUI();
      renderPostcodeNote();
      renderResults();
    }
    else if (action === 'copy-plan-link') shareLink();
    else if (action === 'copy-plan-text') shareText();
    else if (action === 'load-plan') loadSharedPlan();
    else if (action === 'dismiss-plan') {
      const box = $('plan-import');
      box.hidden = true;
      box.innerHTML = '';
    }
    else if (action === 'remove-plan') {
      plan = plan.filter(p => !(p.id === el.dataset.id && p.date === el.dataset.date));
      savePlan();
      renderPlan();
    }
    else if (action === 'reset-settings') {
      // Inside a method="dialog" form: stop the submit so the dialog stays open.
      e.preventDefault();
      resetSettings();
    }
    else if (action === 'retry-load') {
      loadAll().then(() => {
        renderAll();
        checkSharedPlan();
      });
    }
  });

  // Keyboard access for the tappable recommendation cards (divs with role=button).
  document.addEventListener('keydown', e => {
    const el = e.target.closest && e.target.closest('[data-action="open-reco"]');
    if (!el) return;
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      openReco(el.dataset.id);
    }
  });

  // Search (debounced).
  $('search-input').addEventListener('input', e => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      filters.q = e.target.value;
      renderResults();
    }, 120);
  });

  // Postcode: memory-only, applied on change.
  $('postcode-input').addEventListener('change', e => {
    handlePostcodeInput(e.target.value);
  });

  $('travel-select').addEventListener('change', e => {
    filters.bucket = e.target.value;
    renderResults();
  });

  $('sort-select').addEventListener('change', e => {
    filters.sort = e.target.value;
    renderResults();
  });

  $('indoor-select').addEventListener('change', e => {
    filters.indoor = e.target.value;
    renderResults();
  });

  // Settings dialog form (method="dialog"): intercept submit, never auto-close.
  $('settings-form').addEventListener('submit', e => {
    e.preventDefault();
    saveSettingsForm();
  });

  // Plan date dialog form (method="dialog"): intercept submit, never auto-close.
  $('plandate-form').addEventListener('submit', e => {
    e.preventDefault();
    savePlanDate();
  });

  // Plan tab: weekend block picker.
  $('plan-block-select').addEventListener('change', e => {
    planBlockIdx = parseInt(e.target.value, 10) || 0;
    renderPlan();
  });
}

// Boot only in a browser (node test harness requires this file without a DOM).
if (typeof document !== 'undefined' && typeof window !== 'undefined') {
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
}

})();
