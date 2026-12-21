// Every query the app runs and the app's address. No DOM code: it can be tested with node.
export const MODEL = 'index.malloy'
export const SOURCE = 'county' // one row per county
// The source the first screen's numbers come from: every county scored for the reader, by the model's givens.
export const HEADLINE = 'match'
export const SOURCES = 'Census ACS 2020-2024, NOAA, PRISM, NOAA CRIS, FEMA National Risk Index, EPA, HRSA, Zillow, Census building permits, IRS migration, Meta, Overture Maps, NPS, FAA and USDA, shaped by this app'
// Every word a stranger may not know, in one or two plain sentences. Cards list the ones they use; About lists all.
export const TERMS = {
  'Match score': 'How well a county fits what you asked for, from 0 to 100. Each thing you care about gets a fit, counted as much as you said it matters. Anything never measured in the county counts as an average 50.',
  'Fit': 'How well one thing about a county matches what you asked for, from 0 (not at all) to 100 (just right).',
  'No data': 'Nobody measured this for the county, so it counts as an average 50 in the match score.',
  'County': 'The level of government below a state. The 50 states and DC are split into them. Louisiana calls them parishes, and some cities in Virginia count as their own county.',
  'Place among counties': 'Where a county sits when all of them are lined up, from 0 (the lowest) to 100 (the highest). 80 means it is higher than 80 in 100 counties.',
  'Typical county': 'The county in the middle when all of them are lined up by this number. Half are above it and half below.',
  'Hot day': 'A day with a high of 95°F or more.',
  'Mid-century': 'The average of the years 2040 to 2069, on a middle path for greenhouse gas emissions.',
  'Climate models': 'Computer simulations of the climate. The app averages 16 of them. They run a little hotter than the weather actually recorded, so it compares their future with their own past, never with the record.',
  'Dew point': 'The temperature at which the air would be saturated. Above about 65°F summer air feels sticky, and above 70°F it feels oppressive.',
  'Normal': 'The average for 1991 to 2020, the period weather services use as normal.',
  'Disaster losses for its size': 'FEMA’s estimate of what natural disasters destroy in a typical year, as a share of the homes, people and crops there, compared across counties. It does not grow just because a county is big.',
  'Expected yearly loss': 'What FEMA expects a hazard to destroy in an average year, in dollars, over many years of good and bad ones.',
  'Typical home value': 'Zillow’s estimate of the value of a middle-priced home in the county, updated every month.',
  'Building permits': 'Approvals to build new homes. A permit is a home that is planned, not yet finished.',
  'Net moves': 'People who moved into the county from elsewhere in the US, minus people who moved out. It leaves out moves from abroad.',
  'Friendship tie': 'How likely a Facebook user here and one there are friends, from Meta. It is a comparison between pairs of places, not a count of friends.',
  'Everyday places': 'Shops, cafés, parks and the like listed on Overture Maps, a free map made by several companies. Listings run high and include some closed places, so the app compares counties rather than counting.',
  'Coverage': 'The share of what you care about that has data for the county.',
}

export const VIEWS = ['overview', 'explore', 'future', 'moves', 'compare', 'about']
export const PATHS = { future: '2050' } // a view's address where it differs from its name
export const ENTITY = { view: 'county', field: 'fips', label: (id) => NAMES.get(String(id)) || 'A county' }
export const COMPARE_MAX = 4
/** fips -> "Travis County, TX", filled at boot from the model. */
export const NAMES = new Map()

// Explore's filters: a state and a kind of place.
export const SCOPE = {
  state: { type: 'pick', field: 'state_name', title: 'State', label: (v) => v, word: 'In' },
  type: { type: 'pick', field: 'place_type', title: 'Kind of place', label: (v) => v, word: 'in a' },
}
export const ENTITY_KEYS = Object.keys(SCOPE).filter((key) => SCOPE[key].field === ENTITY.field)
export const skipFor = (view) => (view === ENTITY.view || view === 'compare' ? ENTITY_KEYS : [])
export const DEFAULT_SCOPE = Object.freeze(Object.fromEntries(Object.entries(SCOPE).map(([k, s]) => [k, s.type === 'flag' ? false : null])))
export const TILES = {}

// ---- The reader: what they want from a place, each a Malloy given in match.malloy ----

export const PLACE_KEYS = ['grocery', 'coffee', 'restaurants', 'bars', 'gyms', 'parks', 'trails', 'libraries', 'bookstores', 'pharmacies', 'hospitals', 'farmers_markets', 'dog_parks']
/** How much a factor matters: the weight sent as its W_ given. The defaults are the model's own. */
export const LEVELS = { no: 0, some: 0.5, lot: 1 }
const WEIGHTS = {
  summer: 1, winter: 1, snow: 0.5, muggy: 0.5, future_heat: 0.5, housing: 1, property_tax: 0.5, place: 1, crowd: 0.5,
  growth: 0.5, risk: 1, air: 0.5, doctors: 0.5, broadband: 0.5, commute: 0.5, park: 0.5, airport: 0.5, places: 0.5,
}
export const FACTORS = Object.keys(WEIGHTS)
export const READER = {
  july: { given: 'SUMMER_HIGH_F', type: 'num', def: 85, min: 65, max: 100 },
  jan: { given: 'WINTER_LOW_F', type: 'num', def: 25, min: -10, max: 55 },
  snow: { given: 'SNOW', type: 'enum', def: 'some', values: ['none', 'some', 'lots'] },
  housing: { given: 'HOUSING', type: 'enum', def: 'buy', values: ['rent', 'buy'] },
  rent: { given: 'RENT_BUDGET_USD', type: 'num', def: 1600, min: 500, max: 5000 },
  home: { given: 'HOME_BUDGET_USD', type: 'num', def: 350000, min: 75000, max: 2000000 },
  place: { given: 'PLACE_TYPE', type: 'enum', def: 'suburb', values: ['big_city', 'suburb', 'small_town', 'rural'] },
  crowd: { given: 'CROWD_AGE', type: 'enum', def: 'mixed', values: ['younger', 'mixed', 'older'] },
  growth: { given: 'GROWTH', type: 'enum', def: 'growing', values: ['growing', 'steady'] },
  places: { given: 'PLACES', type: 'set', def: 'grocery,coffee,parks', values: PLACE_KEYS },
  ...Object.fromEntries(FACTORS.map((f) => [`w_${f}`, { given: `W_${f.toUpperCase()}`, type: 'weight', def: WEIGHTS[f] }])),
}
const levelOf = (w) => Object.keys(LEVELS).find((k) => LEVELS[k] === w)
export const READER_DEFAULT = Object.freeze(Object.fromEntries(Object.entries(READER).map(([k, s]) => [k, s.def])))

// Other settings a view keeps in the address: Explore's map layer, Moves' county and span, the County page's span.
export const EXTRA = {
  layer: { values: ['july_high_f', 'jan_low_f', 'july_dewpoint_f', 'annual_snow_in', 'hot_days_95f_added', 'median_home_value_usd', 'median_gross_rent_usd', 'property_tax_rate', 'median_age', 'pop_density_per_sqmi', 'net_migration_per_1k_yearly', 'loss_rate_percentile', 'doctors_per_100k_steadied', 'share_broadband', 'mean_commute_min', 'dist_airport_mi', 'dist_national_park_mi'], def: 'july_high_f' },
  c: { entity: true, def: null },
  span: { values: ['latest', '5yr'], def: 'latest' },
}

let reader = { ...READER_DEFAULT }
let extra = Object.fromEntries(Object.entries(EXTRA).map(([k, s]) => [k, s.def]))
export const getReader = () => ({ ...reader })
export const getExtra = () => ({ ...extra })

function readerValid(key, v) {
  const s = READER[key]
  if (v === null || v === undefined) return false
  if (s.type === 'num') return Number.isFinite(v) && v >= s.min && v <= s.max
  if (s.type === 'enum') return s.values.includes(v)
  if (s.type === 'weight') return Object.values(LEVELS).includes(v)
  if (s.type === 'set') return v === '' || v.split(',').every((p) => s.values.includes(p))
  return false
}
/** Change the reader's settings; values that fail their check are ignored. */
export function setReader(patch) {
  for (const [k, v] of Object.entries(patch)) if (READER[k] && readerValid(k, v)) reader[k] = v
  return getReader()
}
export function setExtra(patch, known = {}) {
  for (const [k, v] of Object.entries(patch)) {
    const s = EXTRA[k]
    if (!s) continue
    if (v === null || v === s.def) extra[k] = s.def
    else if (s.entity ? (known.entity || []).includes(v) : s.values.includes(v)) extra[k] = v
  }
  return getExtra()
}
/** The givens that differ from the model's defaults: what this reader adds to a match query. */
export function givens(r = reader) {
  const out = {}
  for (const [k, s] of Object.entries(READER)) if (r[k] !== s.def) out[s.given] = r[k]
  return out
}
/** A match query carries the reader's givens on a last comment line, which the app's query() sends as givens. The
 *  comment keeps the text distinct per reader, so the cache and a card's back show what was asked. */
export function withGivens(q, r = reader) {
  const g = givens(r)
  return Object.keys(g).length ? `${q}\n// reader: ${JSON.stringify(g)}` : q
}
/** Split a query into the text Malloy runs and the givens it carries. */
export function splitGivens(q) {
  const m = /\n\/\/ reader: (\{.*\})$/.exec(q)
  return m ? { text: q.slice(0, m.index), givens: JSON.parse(m[1]) } : { text: q, givens: null }
}

// ---- Queries ----

/** A Malloy string literal. Malloy escapes with a backslash; it does not accept SQL's doubled quote. */
export function lit(s) {
  return "'" + String(s).replace(/\\/g, '\\\\').replace(/'/g, "\\'") + "'"
}
function valid(key, v, known) {
  const spec = SCOPE[key]
  if (v === null || v === undefined) return false
  return (known[key] || []).includes(v)
}
const isEntity = (id, known) => (known.entity || []).includes(id)
export function scopeClauses(scope, known, ignore = []) {
  const out = []
  for (const [key, spec] of Object.entries(SCOPE)) {
    if (ignore.includes(key) || !valid(key, scope[key], known)) continue
    out.push(`${spec.field} = ${lit(scope[key])}`)
  }
  return out
}
function refine(clauses, extraText) {
  if (/\blimit\s*:/.test(extraText) && !/\border_by\s*:/.test(extraText)) throw new Error(`A limit needs its order_by beside it: ${extraText}`)
  const parts = []
  if (clauses.length) parts.push(`where: ${clauses.join(' and ')}`)
  if (extraText) parts.push(extraText)
  return parts.length ? ` + { ${parts.join('; ')} }` : ''
}
const fipsIs = (id, known, field = 'fips') => {
  if (!isEntity(id, known)) throw new Error(`Unknown county: ${id}`)
  return `${field} = ${lit(id)}`
}
const fipsIn = (ids, known, field = 'fips') => {
  const ok = ids.filter((id) => isEntity(id, known))
  if (!ok.length) throw new Error('No counties')
  return `(${field} = ${ok.map(lit).join(' | ')})`
}

/** run: <source> -> <view>, refined by Explore's filters. */
export function viewQuery(view, scope, known, ignore = [], extraText = '') {
  return `run: ${SOURCE} -> ${view}${refine(scopeClauses(scope, known, ignore), extraText)}`
}
/** The reader's match: a view of `match`, with the reader's givens. */
export const matchQuery = (view, extraText = '') => withGivens(`run: match -> ${view}${refine([], extraText)}`)
/** One county's match, every factor. */
export const countyFitQuery = (id, known) => withGivens(`run: match -> county_fit${refine([fipsIs(id, known)], '')}`)
export const compareFitQuery = (ids, known) => withGivens(`run: match -> county_fit${refine([fipsIn(ids, known)], 'order_by: ranking_score desc')}`)
/** A view of a long source for one county (field names the county's column). */
export const longQuery = (source, view, id, known, field = 'fips', extraText = '') => `run: ${source} -> ${view}${refine([fipsIs(id, known, field)], extraText)}`
export const profileQuery = (id, known) => `run: county -> profile${refine([fipsIs(id, known)], '')}`
export const compareProfileQuery = (ids, known) => `run: county -> profile${refine([fipsIn(ids, known)], 'order_by: population desc')}`
export const compareClimateQuery = (ids, known) =>
  `run: climate_monthly -> { where: ${fipsIn(ids, known)}; group_by: fips, month_number, month_name; aggregate: high_f, low_f; order_by: fips, month_number }`
/** Every county's mid-century heat and its two ends, for the reader's top matches. */
export const heatThenNowQuery = (ids, known) =>
  `run: heat_future -> { where: scenario = 'ssp245' and ${fipsIn(ids, known)}; group_by: fips; aggregate: days_now is hot_days_95f { where: period = '1991-2020' }, days_mid is hot_days_95f { where: period = '2040-2069' } }`
/** One field of every county in Explore's scope, for the map. The field is checked against EXTRA.layer's list. */
export function layerQuery(field, scope, known) {
  if (!EXTRA.layer.values.includes(field)) throw new Error(`Unknown layer: ${field}`)
  return `run: county -> { ${scopeClauses(scope, known).length ? `where: ${scopeClauses(scope, known).join(' and ')}; ` : ''}select: fips, county_label, value is ${field}; order_by: fips; limit: 5000 }`
}
/** The layer's average over the counties of each kind of place, in Explore's scope. */
export function layerByTypeQuery(field, scope, known) {
  if (!EXTRA.layer.values.includes(field)) throw new Error(`Unknown layer: ${field}`)
  return `run: county -> { ${refineWhere(scopeClauses(scope, known, ['type']))}group_by: place_type; aggregate: counties is count(), avg_value is avg(${field}) { where: ${field} is not null }, people is total_population; order_by: place_type }`
}
/** The layer's average over each state's counties, and its people, in Explore's scope. */
export function layerByStateQuery(field, scope, known) {
  if (!EXTRA.layer.values.includes(field)) throw new Error(`Unknown layer: ${field}`)
  return `run: county -> { ${refineWhere(scopeClauses(scope, known, ['state']))}group_by: state_name; aggregate: counties is count(), avg_value is avg(${field}) { where: ${field} is not null }; order_by: avg_value desc }`
}
/** The counties at the top of the layer, in scope. */
export function layerTopQuery(field, scope, known, dir = 'desc') {
  if (!EXTRA.layer.values.includes(field)) throw new Error(`Unknown layer: ${field}`)
  const w = [...scopeClauses(scope, known), `${field} is not null`, 'population >= 10000']
  return `run: county -> { where: ${w.join(' and ')}; select: fips, county_label, population, value is ${field}; order_by: value ${dir === 'asc' ? 'asc' : 'desc'}; limit: 15 }`
}
const refineWhere = (clauses) => (clauses.length ? `where: ${clauses.join(' and ')}; ` : '')
/** Counties in each fifth by home value, and where they sit among all counties on what a home buyer gives up. */
export const tradeoffQuery = (scope, known) =>
  `run: county -> { where: ${['pct.median_home_value_usd is not null', ...scopeClauses(scope, known)].join(' and ')}; group_by: fifth is floor(pct.median_home_value_usd / 20.0001) + 1; aggregate: counties is count(), doctors is avg(pct.doctors_per_100k_steadied), internet is avg(pct.share_broadband), airport is avg(100 - pct.dist_airport_mi), income is avg(pct.median_household_income_usd), heat is avg(pct.july_high_f), moving_in is avg(pct.net_migration_per_1k_yearly); order_by: fifth }`
/** Cheap counties that still have doctors and home internet: the exceptions to the trade-off. */
export const exceptionsQuery = (scope, known) =>
  `run: county -> { where: ${['pct.median_home_value_usd < 40', 'pct.doctors_per_100k_steadied >= 70', 'pct.share_broadband >= 60', 'population >= 20000', ...scopeClauses(scope, known)].join(' and ')}; select: fips, county_label, population, median_home_value_usd, doctors_per_100k, share_broadband; order_by: population desc; limit: 15 }`
/** Counties of 100,000+ people adding the most hot days by mid-century, against their own models' past. */
export const heatGainersQuery = () =>
  `run: county -> { where: hot_days_95f_added is not null and population >= 100000; select: fips, county_label, population, hot_days_95f_added, hot_days_95f_models_now; order_by: hot_days_95f_added desc; limit: 20 }`

// ---- The address ----

const viewPath = (v) => PATHS[v] || v
const pathView = (p) => Object.keys(PATHS).find((v) => PATHS[v] === p) || p

export function buildHash(route, scope) {
  const p = new URLSearchParams()
  for (const key of Object.keys(SCOPE)) {
    const v = scope[key]
    if (v === null || v === undefined || v === false) continue
    p.set(key, String(v))
  }
  // Explore's, Moves' and the County page's own settings, only on their views.
  if (route.view === 'explore' && extra.layer !== EXTRA.layer.def) p.set('layer', extra.layer)
  if (route.view === 'moves' && extra.c) p.set('c', extra.c)
  if ((route.view === 'moves' || route.view === ENTITY.view) && extra.span !== EXTRA.span.def) p.set('span', extra.span)
  if (route.view === 'compare' && route.compare?.length) p.set('ids', route.compare.join(','))
  // The reader's settings, where they differ from the model's defaults, on every view: a link shares the list.
  for (const [k, s] of Object.entries(READER)) {
    if (reader[k] === s.def) continue
    p.set(k, s.type === 'weight' ? levelOf(reader[k]) : String(reader[k]))
  }
  const path = route.view === ENTITY.view ? `${ENTITY.view}/${encodeURIComponent(route.id)}` : viewPath(route.view)
  const q = p.toString().replace(/%2C/g, ',')
  return `#/${path === 'overview' ? '' : path}${q ? `?${q}` : ''}`
}

export function parseHash(hash, known) {
  const raw = String(hash || '').replace(/^#\/?/, '')
  const [path, query = ''] = raw.split('?')
  const decode = (s) => { try { return decodeURIComponent(s) } catch { return s } }
  const [first, id] = path.split('/').map(decode)
  const view = pathView(first)
  let route = { view: 'overview', id: null, compare: [] }
  if (view === ENTITY.view && isEntity(id, known)) route = { view, id, compare: [] }
  else if (VIEWS.includes(view)) route = { view, id: null, compare: [] }
  const p = new URLSearchParams(query)
  if (route.view === 'compare') route.compare = [...new Set((p.get('ids') || '').split(','))].filter((x) => isEntity(x, known)).slice(-COMPARE_MAX)
  const scope = { ...DEFAULT_SCOPE }
  for (const key of Object.keys(SCOPE)) if (p.has(key) && valid(key, p.get(key), known)) scope[key] = p.get(key)
  const r = { ...READER_DEFAULT }
  for (const [k, s] of Object.entries(READER)) {
    if (!p.has(k)) continue
    const t = p.get(k)
    const v = s.type === 'num' ? (/^-?\d+$/.test(t) ? Number(t) : null) : s.type === 'weight' ? (t in LEVELS ? LEVELS[t] : null) : t
    if (readerValid(k, v)) r[k] = v
  }
  reader = r
  extra = Object.fromEntries(Object.entries(EXTRA).map(([k, s]) => [k, s.def]))
  setExtra({ layer: p.get('layer'), c: p.get('c'), span: p.get('span') }, known)
  return { route, scope }
}

export function scopeChips(scope, skip = []) {
  return Object.entries(SCOPE)
    .filter(([key]) => !skip.includes(key) && scope[key] !== null)
    .map(([key, spec]) => ({ key, label: spec.label(scope[key]), clear: { [key]: DEFAULT_SCOPE[key] } }))
}
