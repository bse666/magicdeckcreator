export interface Health {
  status: string
  version: string
  llm_enabled: boolean
}

export interface FormatDetails {
  id: string
  min_main_deck: number
  max_sideboard: number
  max_copies: number
  rarity: string | null
  rotating: boolean
  official_url: string
  commander?: boolean
  banned: string[]
  restricted: string[]
  legal_card_count: number
}

export interface FormatList {
  rules_updated: string
  banned_list_url: string
  tournament_rules_url: string
  formats: FormatDetails[]
}

export async function getJson<T>(url: string): Promise<T> {
  const response = await fetch(url)
  if (!response.ok) throw new Error(`${response.status} ${response.statusText}`)
  return (await response.json()) as T
}

export interface DeckCard {
  name: string
  quantity: number
  board: 'main' | 'side' | 'commander'
  mana_cost: string | null
  mana_value: number | null
  type_line: string | null
  scryfall_oracle_id: string | null
  // Lands: the colors of mana they make.
  produces?: string[]
  // Decks with a collection: copies the collection holds.
  owned?: number | null
}

export interface Issue {
  code: string
  card: string | null
  count: number | null
  limit: number | null
}

export interface Deck {
  id: string
  name: string
  format: string
  notes: string
  created_at: string
  updated_at: string
  cards: DeckCard[]
  decklist: string
  validation: {
    legal: boolean
    main_count: number
    side_count: number
    issues: Issue[]
  } | null
  tags: Tag[]
  archetype: Archetype | null
  overview: Overview | null
  game_code: string | null
  game_name: string | null
  collection_id?: string | null
  collection_name?: string | null
  suggest_unowned?: boolean
}

export interface DeckCreated extends Deck {
  edit_token: string
}

export interface DeckSummary {
  id: string
  name: string
  format: string
  updated_at: string
  main_count: number
  side_count: number
}

export interface DeckInput {
  name: string
  format: string
  notes: string
  decklist: string
}

export class ApiError extends Error {
  status: number
  detail: unknown

  constructor(status: number, detail: unknown) {
    super(`API error ${status}`)
    this.status = status
    this.detail = detail
  }
}

export async function sendJson<T>(
  url: string,
  method: 'POST' | 'PUT' | 'DELETE',
  body?: unknown,
  editToken?: string,
): Promise<T> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
  }
  if (editToken) headers['X-Edit-Token'] = editToken
  const response = await fetch(url, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!response.ok) {
    let detail: unknown = null
    try {
      detail = ((await response.json()) as { detail?: unknown }).detail
    } catch {
      // no JSON body
    }
    throw new ApiError(response.status, detail)
  }
  return response.status === 204 ? (undefined as T) : ((await response.json()) as T)
}

export type TagKind = 'theme' | 'type' | 'keyword'
export type Role = 'member' | 'enabler' | 'payoff'

export interface Tag {
  kind: TagKind
  value: string
}

export interface Suggestion extends Tag {
  label: string
  matched: string
  card_count: number | null
}

export interface TagInfo extends Tag {
  card_count: number
  creature_share: number
  colors: string[]
  examples: string[]
  reminder: string | null
}

export interface RelatedTag extends Suggestion {
  shared: number
}

export interface TagMatch extends Tag {
  roles: Role[]
  score: number
}

export interface MatchedCard {
  name: string
  mana_cost: string | null
  mana_value: number
  type_line: string
  color_identity: string[]
  scryfall_oracle_id: string | null
  score: number
  matches: TagMatch[]
}

export interface MatchResult {
  total: number
  cards: MatchedCard[]
}

export type Archetype = 'aggro' | 'midrange' | 'control'

export interface BuiltCard {
  name: string
  quantity: number
  board: 'main' | 'side' | 'commander'
  mana_cost: string | null
  mana_value: number
  type_line: string
  scryfall_oracle_id: string | null
  produces?: string[]
  functions: string[]
  theme: TagMatch[]
  // Copies not in the collection (when cards it lacks may be suggested).
  missing?: number
}

export interface DeckStats {
  lands: number
  spells: number
  creatures: number
  average_mana_value: number
  curve: Record<string, number>
  functions: Record<string, number>
  theme_cards: number
  price_eur?: number | null
}

export interface Variant {
  archetype: Archetype
  colors: string[]
  missing_cards: number
  over_budget?: boolean
  unowned_cards: number
  unowned_price_eur?: number | null
  cards: BuiltCard[]
  stats: DeckStats
  validation: Deck['validation']
  overview: Overview
}

export interface CommanderOption {
  name: string
  mana_cost: string | null
  type_line: string
  color_identity: string[]
  scryfall_oracle_id: string | null
}

export interface BuildResult {
  format: string
  colors: string[]
  // The tags the decks were built for (from the commander if none were sent).
  tags?: Tag[]
  variants: Variant[]
  commander_options: CommanderOption[]
}

export interface Synergy extends Tag {
  members: string[]
  enablers: string[]
  payoffs: string[]
}

export type ManaIssueCode =
  | 'too_few_lands'
  | 'too_many_lands'
  | 'too_few_sources'
  | 'few_early_plays'
  | 'high_curve'

export interface ManaIssue {
  code: ManaIssueCode
  color: string | null
  have: number
  need: number
  swap_from: string | null
}

export interface ManaCheck {
  deck_size: number
  lands: number
  recommended_lands: number
  sources: Record<string, number>
  required_sources: Record<string, number>
  early_plays: number
  issues: ManaIssue[]
}

export interface Overview {
  archetype: Archetype
  archetype_inferred: boolean
  colors: string[]
  lands: number
  spells: number
  average_mana_value: number
  curve: Record<string, number>
  interaction: Record<string, number>
  early: string[]
  mid: string[]
  late: string[]
  key_cards: string[]
  synergies: Synergy[]
  keep_lands_min: number
  keep_lands_max: number
  mana?: ManaCheck | null
  commanders?: CommanderNote[]
}

/** What a commander means for the deck's game plan. */
export interface CommanderNote {
  name: string
  mana_value: number
  color_identity: string[]
  themes: Tag[]
  support: string[]
}

export interface Player {
  id: string
  display_name: string
  is_host: boolean
}

export interface GameDeck {
  id: string
  name: string
  format: string
  player: string | null
  updated_at: string
}

export interface Game {
  id: string
  code: string
  name: string
  created_at: string
  players: Player[]
  me: Player | null
  decks: GameDeck[] | null
}

/** The error code an API call failed with ("generic" if there is none). */
export function errorCode(error: unknown): string {
  if (error instanceof ApiError && error.detail && typeof error.detail === 'object') {
    return String((error.detail as { code?: string }).code ?? 'generic')
  }
  return 'generic'
}

export interface JumpstartProduct {
  code: string
  name: string
  release_date: string | null
  pack_count: number
  theme_count: number
}

export interface JumpstartPack {
  id: number
  name: string
  theme: string
  product_code: string
  colors: string[]
  card_count: number
}

export interface JumpstartCombined {
  name: string
  packs: JumpstartPack[]
  cards: { name: string; quantity: number; mana_cost: string | null; type_line: string | null }[]
  tags: Tag[]
  overview: Overview
}

export interface DealtHand {
  player: string
  packs: JumpstartPack[]
}

export interface Interpretation {
  tags: Suggestion[]
  explanation: string
}

export interface PlanText {
  paragraphs: string[]
}

export interface DraftSetInfo {
  code: string
  name: string
  set_type: string
  release_date: string | null
}

export interface DraftSummary {
  id: string
  set_code: string
  set_name: string
  status: 'lobby' | 'drafting' | 'done'
  seat_count: number
  seated: number
}

export interface DraftCard {
  name: string
  mana_cost: string | null
  mana_value: number
  type_line: string | null
  colors: string[]
  rarity: string
  keywords: string[]
  roles: string[]
}

export interface Draft {
  id: string
  game_code: string
  set_code: string
  set_name: string
  status: 'lobby' | 'drafting' | 'done'
  is_host: boolean
  seat_count: number
  round: number
  rounds: number
  total_picks: number
  seats: { name: string; bot: boolean; picks: number; waiting: number }[]
  my_seat: number | null
  pack: { id: number; cards: DraftCard[] } | null
  pool: DraftCard[]
  version: number
}

export interface CollectionSummary {
  id: string
  name: string
  created_at: string
  updated_at: string
  card_count: number
  unique_count: number
}

export interface Collection extends CollectionSummary {
  cards: { name: string; quantity: number }[]
  unknown: string[]
}

export interface CollectionCreated extends Collection {
  edit_token: string
}

export type EditRole = 'creature' | 'removal' | 'sweeper' | 'counter' | 'draw' | 'ramp' | 'threat'

export interface EditNeed {
  code: 'cards_missing' | 'cards_over' | 'lands_short' | 'lands_over' | 'role_short'
  have: number
  need: number
  role: EditRole | null
}

export interface EditReason {
  code:
    | 'theme'
    | 'synergy'
    | 'role'
    | 'land'
    | 'off_theme'
    | 'high_cost'
    | 'unowned'
    | 'extra_land'
  value: string | null
}

export interface EditAddition {
  name: string
  mana_cost: string | null
  mana_value: number
  type_line: string
  scryfall_oracle_id: string | null
  functions: EditRole[]
  score: number
  reasons: EditReason[]
  price_eur: number | null
  produces: string[]
  owned: number | null
}

export interface EditCut {
  name: string
  quantity: number
  reasons: EditReason[]
}

export interface EditSuggestions {
  archetype: Archetype
  colors: string[]
  target_size: number
  main_count: number
  lands: number
  target_lands: number
  needs: EditNeed[]
  add: EditAddition[]
  cut: EditCut[]
}

export interface CommanderFound extends CommanderOption {
  mana_value: number
  power: string | null
  toughness: string | null
  // How the commander fits the tags that were searched for.
  matches: (Tag & { roles: Role[] })[]
  // Copies in the collection (null without a collection).
  owned: number | null
}

export interface CommanderTag extends Tag {
  // What the commander does for the tag.
  roles: Role[]
}

export interface TipReason {
  code: 'feeds' | 'rewards' | 'shares' | 'role' | 'protects' | 'fixing' | 'staple'
  kind: TagKind | null
  value: string | null
  role: EditRole | null
}

export interface CommanderTip {
  name: string
  mana_cost: string | null
  mana_value: number
  type_line: string
  scryfall_oracle_id: string | null
  functions: EditRole[]
  reasons: TipReason[]
  price_eur: number | null
  produces: string[]
  owned: number | null
}

export interface CommanderTipGroup {
  id: 'synergy' | 'ramp' | 'draw' | 'removal' | 'sweeper' | 'protection' | 'lands'
  tag: Tag | null
  // Copies the deck has and usually wants.
  have: number | null
  need: number | null
  cards: CommanderTip[]
}

export interface CommanderTipsResult {
  commanders: CommanderOption[]
  colors: string[]
  tags: CommanderTag[]
  groups: CommanderTipGroup[]
}

export interface CommanderAdvice {
  strategy: string
  picks: (CommanderTip & { explanation: string })[]
}
