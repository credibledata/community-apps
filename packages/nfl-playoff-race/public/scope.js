export const MODEL = 'index.malloy' // ADAPT: the model file the app queries
export const SOURCE = 'teams' // one row per team
// ADAPT: the source that carries the headline question's scope in the model (SKILL.md, "The model comes first"). The
// Overview runs its views bare, with no filter added here, so it says what the model says to anyone who asks.
export const HEADLINE = 'swings'

// Where every number comes from, said on the back of each card.
export const SOURCES = 'nflverse-data schedules and teams releases (CC BY 4.0), played forward 100,000 times by this app’s simulation'

// The words cards use, with what each means to a reader who does not follow the NFL's rules closely.
export const TERMS = {
  'Playoff chance': 'How often a team makes the playoffs when the rest of the season is played out many thousands of times on a computer. 57 in 100 means it got in 57 of every 100 times.',
  'Play-through': 'One run of every game left in the season, and then the playoffs, on a computer. Each game is won by one side or the other, with the team that has played better so far winning more often. The app runs many thousands and counts what happens.',
  'Playoff places that move': 'Add up how far every team’s playoff chance moves between a game’s two results, and halve it. 1.00 means one whole place in the playoffs changes hands on that game.',
  Seed: 'A playoff team’s rank in its conference, 1 to 7. Seeds 1 to 4 are the four division winners; 5 to 7 are the best three of the rest.',
  Bye: 'The #1 seed in each conference skips the first round of the playoffs. That week off is the bye.',
  'Controls own fate': 'If the team wins every game it has left, it gets there whatever anyone else does.',
  'Needs help': 'The team can still get there, but only if other games also go its way.',
  'Wins the conference': 'The team wins every playoff game on its side of the draw and reaches the Super Bowl.',
  'Wins the Super Bowl': 'The team wins every playoff game it plays, the final included.',
  'First pick': 'The first choice of new players in next spring’s draft, which goes to the team with the worst record.',
  'Top-five pick': 'One of the first five choices in the draft, which go to the five worst records among the teams that miss the playoffs.',
}

// ADAPT: the app's views. `entity` is the route of one entity's page; its id is the second part of the path.
export const VIEWS = ['overview', 'explore', 'picks', 'about']
// Team names come from the model at boot; until then a team reads as its abbreviation.
export const NAMES = {}
export const ENTITY = { view: 'team', field: 'team', label: (id) => NAMES[id] || id }
export const COMPARE_MAX = 4

// ADAPT: one entry per scope key.
//   pick: field = one value from known[key]
//   from, to: field >= or <= a whole number within known[range]
//   flag: a boolean dimension of the model, on or off
//   word: the words before the filter when the app's look reads the filters as a sentence (design.md, "Looks")
export const SCOPE = {
  conference: { type: 'pick', field: 'conference', label: (v) => v, word: 'in the' },
  division: { type: 'pick', field: 'division', label: (v) => v, word: 'in the' },
}

// Scope keys on the entity's own field, such as a `state` pick when the entity is a state. A key counts only when its
// `field` is the entity's `field`, name for name. An entity's page and Compare choose the entity themselves, so they
// leave these keys out of every query and of their scope bar: pass skipFor(route.view) as `ignore` or `skip`.
export const ENTITY_KEYS = Object.keys(SCOPE).filter((key) => SCOPE[key].field === ENTITY.field)
export const skipFor = (view) => (view === ENTITY.view || view === 'compare' ? ENTITY_KEYS : [])

export const DEFAULT_SCOPE = Object.freeze(
  Object.fromEntries(Object.entries(SCOPE).map(([k, s]) => [k, s.type === 'flag' ? false : null]))
)

// ADAPT: one entry per tile. `ignore` lists the scope keys the tile sets itself when clicked.
export const TILES = {
  standings: { view: 'standings', ignore: [] },
  fate: { view: 'control_own_fate', ignore: [] },
  bracket: { view: 'bracket_odds', ignore: [] },
  draft: { view: 'draft_odds', ignore: [] },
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
