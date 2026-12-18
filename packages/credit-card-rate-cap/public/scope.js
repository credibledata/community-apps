export const MODEL = 'index.malloy'
export const SOURCE = 'plans'
// The headline question's scope in the model: plans in the latest survey release. The Overview runs its views bare.
export const HEADLINE = 'latest_plans'
export const SOURCES = 'CFPB Terms of Credit Card Plans survey; Federal Reserve G.19; CFPB Consumer Complaint Database'
export const TERMS = {
  APR: 'Annual percentage rate: the yearly interest a card charges on a balance that is carried over, before compounding.',
  'Card plan': 'One card product as an issuer reported it to the CFPB survey, such as one rewards card. A plan is a product, not an account: the survey does not say how many people hold it or what they owe.',
  'Lowest APR': 'The lowest rate the plan charges anyone who is approved for it. When it is above 10%, a 10% cap would cut the rate for every borrower on the plan.',
  '10% cap': 'The proposal, backed by Senator Sanders and President Trump, to limit card interest to 10% a year. It is not law.',
  'Score tier': 'The credit scores a plan is offered to: poor (619 or less), good (620 to 719) or great (720 or more). Most plans take several tiers.',
  'Card rate': 'The Federal Reserve\u2019s average interest rate on credit card accounts at commercial banks, from its G.19 release, the same yardstick back to 1994.',
  Complaint: 'A consumer\u2019s account of a problem, sent to the CFPB and passed to the company. It is not a finding that the company did wrong, and it is not a sample of all cardholders.',
  Release: 'The CFPB publishes the survey twice a year; each release is one half-year, such as 2025 H2.',
}

export const VIEWS = ['overview', 'explore', 'state', 'records', 'compare', 'about']
export const ENTITY = { view: 'issuer', field: 'issuer', label: (id) => id }
export const COMPARE_MAX = 4
export const LATEST = '2025 H2'

// release: the survey half-year, the latest by default, so no plan is counted twice.
// state: the state page's own pick, for complaints; it never filters the plans (local).
export const SCOPE = {
  release: { type: 'pick', field: 'release', label: (v) => `Survey ${v}`, word: 'In' },
  tier: { type: 'pick', field: 'tier_label', label: (v) => v, word: 'for' },
  rewards: { type: 'flag', field: 'has_rewards', label: () => 'Rewards cards only' },
  state: { type: 'pick', field: 'state', label: (v) => v, local: true },
}
const LOCAL = Object.keys(SCOPE).filter((key) => SCOPE[key].local)

export const ENTITY_KEYS = Object.keys(SCOPE).filter((key) => SCOPE[key].field === ENTITY.field)
export const skipFor = (view) => [...LOCAL, ...(view === ENTITY.view || view === 'compare' ? ENTITY_KEYS : [])]

export const DEFAULT_SCOPE = Object.freeze({
  ...Object.fromEntries(Object.entries(SCOPE).map(([k, s]) => [k, s.type === 'flag' ? false : null])),
  release: LATEST,
})

export const TILES = {
  totals: { view: 'totals', ignore: [] },
  tiers: { view: 'tiers', ignore: ['tier'] },
  issuers: { view: 'issuer_profile', ignore: [] },
  spread: { view: 'apr_spread', ignore: [] },
  rewards: { view: 'rewards', ignore: ['rewards'] },
  fees: { view: 'fees', ignore: [] },
  reach: { view: 'reach', ignore: [] },
  releases: { view: 'by_release', ignore: ['release'] },
  records: { view: 'records', ignore: [] },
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
    if (spec.local || ignore.includes(key) || !valid(key, scope[key], known)) continue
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
    // A key whose default is a value, such as the latest release, says "all" when the reader cleared it.
    if (v === null && DEFAULT_SCOPE[key] !== null) { p.set(key, 'all'); continue }
    if (v === null || v === undefined || v === false || v === DEFAULT_SCOPE[key]) continue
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
    if (s === 'all' && DEFAULT_SCOPE[key] !== null) { scope[key] = null; continue }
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
    .filter(([key, spec]) => !skip.includes(key) && (spec.type === 'flag' ? scope[key] === true : scope[key] !== null && scope[key] !== DEFAULT_SCOPE[key]))
    .map(([key, spec]) => ({ key, label: spec.label(scope[key]), clear: { [key]: DEFAULT_SCOPE[key] } }))
}
