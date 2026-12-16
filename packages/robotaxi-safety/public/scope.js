export const MODEL = 'index.malloy'
// The record-grain source: every crash report under NHTSA's Standing General Order. The scope filters it.
export const SOURCE = 'crashes'
// The headline question's source: Waymo's crash rates against human drivers on the same roads. Run bare.
export const HEADLINE = 'waymo_benchmarks'
export const SOURCES = 'Waymo Safety Impact data hub; NHTSA Standing General Order crash reports; NHTSA FARS'
export const TERMS = {
  'Rider-only miles': 'Miles a Waymo drove with no one in the driver’s seat, carrying riders or empty. Waymo counts them per county.',
  'Benchmark': 'How many crashes human drivers would be expected to have over the same miles on the same kinds of roads, from police and insurance data, as Waymo’s researchers estimate it.',
  'Percent fewer': 'One minus Waymo’s crashes over the benchmark’s. 84% fewer means 16 Waymo crashes for every 100 the benchmark expects.',
  'Confidence interval': 'The range the true percent fewer most likely lies in (95%), given how few crashes there are. Few miles make a wide range.',
  'Injury crash': 'A crash in which anyone involved was reported hurt, however slightly.',
  'Standing General Order': 'NHTSA’s rule that companies testing automated driving report every crash their vehicles are in, whoever caused it.',
  'Crash report': 'One report a company filed under the Standing General Order. A crash with two automated vehicles can have two.',
  'FARS': 'NHTSA’s Fatality Analysis Reporting System: every crash on a US public road in which someone died within 30 days.',
  'County': 'The US county the crash or the miles were in, by its five-digit FIPS code.',
}

export const VIEWS = ['overview', 'explore', 'records', 'about']
// County names, filled by boot() from the model; the id is the county FIPS code.
export const NAMES = {}
export const ENTITY = { view: 'county', field: 'county_fips', label: (id) => NAMES[id] || `County ${id}` }
export const COMPARE_MAX = 4

export const SCOPE = {
  company: { type: 'pick', field: 'company', label: (v) => v, word: 'Showing reports by' },
  partner: { type: 'pick', field: 'partner', label: (v) => `With ${v.toLowerCase()}`, word: 'in crashes with' },
  severity: { type: 'pick', field: 'severity', label: (v) => `Injury: ${v}`, word: 'and injury' },
}

export const ENTITY_KEYS = Object.keys(SCOPE).filter((key) => SCOPE[key].field === ENTITY.field)
export const skipFor = (view) => (view === ENTITY.view || view === 'compare' ? ENTITY_KEYS : [])

export const DEFAULT_SCOPE = Object.freeze(
  Object.fromEntries(Object.entries(SCOPE).map(([k, s]) => [k, s.type === 'flag' ? false : null]))
)

// One entry per tile. A tile on another source than SOURCE (`source`) is not filtered by the scope: the scope's
// fields are the crash reports' own.
export const TILES = {
  kpis: { view: 'kpis', ignore: [] },
  companies: { view: 'by_company', ignore: ['company'] },
  partners: { view: 'by_partner', ignore: ['partner'] },
  severity: { view: 'by_severity', ignore: ['severity'] },
  avState: { view: 'by_av_state', ignore: [] },
  months: { view: 'by_month', ignore: [] },
  counties: { view: 'by_county', ignore: [] },
  records: { view: 'records', ignore: [] },
  forest: { source: 'waymo_benchmarks', view: 'by_county' },
  outcomes: { source: 'waymo_benchmarks', view: 'outcome_by_county' },
  crashTypes: { source: 'waymo_benchmarks', view: 'by_crash_type' },
  headline: { source: 'waymo_benchmarks', view: 'kpis' },
  waymoMonths: { source: 'waymo_crashes', view: 'by_month' },
  deaths: { source: 'fars', view: 'by_year' },
  reported: { source: 'reported', view: 'figures' },
}

/** A Malloy string literal. Malloy escapes with a backslash; it does not accept SQL's doubled quote. */
export function lit(s) {
  return "'" + String(s).replace(/\\/g, '\\\\').replace(/'/g, "\\'") + "'"
}

function valid(key, v, known) {
  const spec = SCOPE[key]
  if (spec.type === 'flag') return v === true
  if (v === null || v === undefined) return false
  if (spec.type === 'pick') return (known[key] || []).includes(v)
  const [lo, hi] = known[spec.range] || []
  return Number.isInteger(v) && v >= lo && v <= hi
}

const isEntity = (id, known) => (known.entity || []).includes(id)

/** The scope as Malloy filter expressions, leaving out the keys in `ignore`. */
export function scopeClauses(scope, known, ignore = []) {
  const out = []
  for (const [key, spec] of Object.entries(SCOPE)) {
    if (ignore.includes(key) || !valid(key, scope[key], known)) continue
    if (spec.type === 'pick') out.push(`${spec.field} = ${lit(scope[key])}`)
    else if (spec.type === 'from') out.push(`${spec.field} >= ${scope[key]}`)
    else if (spec.type === 'to') out.push(`${spec.field} <= ${scope[key]}`)
    else out.push(spec.field)
  }
  return out
}

function refine(clauses, extra) {
  // A refinement that adds a limit can drop the view's order (Publisher before 0.11): give the order beside it.
  if (/\blimit\s*:/.test(extra) && !/\border_by\s*:/.test(extra)) throw new Error(`A limit needs its order_by beside it: ${extra}`)
  const parts = []
  if (clauses.length) parts.push(`where: ${clauses.join(' and ')}`)
  if (extra) parts.push(extra)
  return parts.length ? ` + { ${parts.join('; ')} }` : ''
}

/** run: <source> -> <view> + { where: <scope>; <extra> } */
export function viewQuery(view, scope, known, ignore = [], extra = '') {
  return `run: ${SOURCE} -> ${view}${refine(scopeClauses(scope, known, ignore), extra)}`
}

export function tileQuery(id, scope, known, extra = '', skip = []) {
  const t = TILES[id]
  if (!t) throw new Error(`Unknown tile: ${id}`)
  if (t.source && t.source !== SOURCE) return `run: ${t.source} -> ${t.view}${refine([], extra)}`
  return viewQuery(t.view, scope, known, [...t.ignore, ...skip], extra)
}

/** One entity's query: the same view, refined by the entity and the rest of the scope. */
export function entityQuery(view, id, scope, known, extra = '') {
  if (!isEntity(id, known)) throw new Error(`Unknown ${ENTITY.view}: ${id}`)
  const clauses = [`${ENTITY.field} = ${lit(id)}`, ...scopeClauses(scope, known, ENTITY_KEYS)]
  return `run: ${SOURCE} -> ${view}${refine(clauses, extra)}`
}

/** Several entities side by side: the view grouped by the entity, limited to the ids being compared. */
export function compareQuery(view, ids, scope, known, extra = '') {
  const ok = ids.filter((id) => isEntity(id, known)).slice(-COMPARE_MAX)
  if (!ok.length) throw new Error('Nothing to compare')
  // In brackets: Malloy reads `a = 'x' | 'y' and b = 'z'` as `a = 'x' | ('y' and b = 'z')`, which it refuses.
  const clauses = [`(${ENTITY.field} = ${ok.map(lit).join(' | ')})`, ...scopeClauses(scope, known, ENTITY_KEYS)]
  return `run: ${SOURCE} -> ${view}${refine(clauses, extra)}`
}


/** Build an address. `route` is { view, id, compare }. Default scope values are left out. */
export function buildHash(route, scope) {
  const p = new URLSearchParams()
  for (const key of Object.keys(SCOPE)) {
    const v = scope[key]
    if (v === null || v === undefined || v === false) continue
    p.set(key, v === true ? '1' : String(v))
  }
  if (route.view === 'compare' && route.compare?.length) p.set('ids', route.compare.join(','))
  const path = route.view === ENTITY.view ? `${ENTITY.view}/${encodeURIComponent(route.id)}` : route.view
  const q = p.toString()
  return `#/${path === 'overview' ? '' : path}${q ? `?${q}` : ''}`
}

/** Read an address someone may have edited by hand. Anything not in `known` falls back to the default. */
export function parseHash(hash, known) {
  const raw = String(hash || '').replace(/^#\/?/, '')
  const [path, query = ''] = raw.split('?')
  const [view, id] = path.split('/').map((s) => (s === undefined ? s : decodeURIComponent(s)))
  let route = { view: 'overview', id: null, compare: [] }
  if (view === ENTITY.view && isEntity(id, known)) route = { view, id, compare: [] }
  else if (VIEWS.includes(view)) route = { view, id: null, compare: [] }
  const p = new URLSearchParams(query)
  if (route.view === 'compare') {
    route.compare = [...new Set((p.get('ids') || '').split(','))].filter((x) => isEntity(x, known)).slice(-COMPARE_MAX)
  }
  const scope = { ...DEFAULT_SCOPE }
  for (const [key, spec] of Object.entries(SCOPE)) {
    if (!p.has(key)) continue
    const s = p.get(key)
    const v = spec.type === 'flag' ? s === '1' : spec.type === 'pick' ? s : /^-?\d+$/.test(s) ? Number(s) : null
    if (valid(key, v, known)) scope[key] = v
  }
  const from = Object.keys(SCOPE).find((k) => SCOPE[k].type === 'from')
  const to = Object.keys(SCOPE).find((k) => SCOPE[k].type === 'to')
  if (from && to && scope[from] !== null && scope[to] !== null && scope[from] > scope[to]) {
    ;[scope[from], scope[to]] = [scope[to], scope[from]]
  }
  return { route, scope }
}

/** One chip per active scope key, with the patch that clears it. */
export function scopeChips(scope, skip = []) {
  return Object.entries(SCOPE)
    .filter(([key, spec]) => !skip.includes(key) && (spec.type === 'flag' ? scope[key] === true : scope[key] !== null))
    .map(([key, spec]) => ({ key, label: spec.label(scope[key]), clear: { [key]: DEFAULT_SCOPE[key] } }))
}
