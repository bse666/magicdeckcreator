// Mock API answers for the layout tests: long card, deck and player names on purpose,
// so a page that cannot wrap them shows up as horizontal overflow.
const now = '2026-12-16T12:00:00Z'
const names = ['Lightning Bolt', 'Kozilek, the Great Distortion', 'Asmoranomardicadaistinaculdacar', 'Mountain', 'Island', 'Sphinx of the Final Word', 'Thalia, Guardian of Thraben', 'Uro, Titan of Nature\'s Wrath', 'Esika, God of the Tree // The Prismatic Bridge', 'Counterspell', 'Brainstorm', 'Sword of Feast and Famine']
const types = ['Instant', 'Legendary Creature — Eldrazi', 'Legendary Creature — Human Wizard', 'Basic Land — Mountain', 'Basic Land — Island', 'Creature — Sphinx', 'Legendary Creature — Human Soldier', 'Legendary Creature — Elder Giant', 'Legendary Creature — God // Legendary Enchantment', 'Instant', 'Instant', 'Legendary Artifact — Equipment']
const costs = ['{R}', '{8}{C}{C}', '{B/R}{B/R}', null, null, '{5}{U}{U}', '{1}{W}', '{1}{G}{U}', '{1}{G}', '{U}{U}', '{U}', '{3}']
const syn = { kind: 'theme', value: 'spellslinger', members: names.slice(0, 6), enablers: names.slice(6, 9), payoffs: names.slice(9) }
const overview = {
  archetype: 'midrange', archetype_inferred: true, colors: ['W', 'U', 'B', 'R', 'G'], lands: 24, spells: 36,
  average_mana_value: 3.12, curve: { 0: 1, 1: 8, 2: 10, 3: 8, 4: 5, 5: 3, 6: 2, '7+': 2 },
  interaction: { removal: 6, counter: 4, draw: 5, sweeper: 2, ramp: 3 },
  early: names.slice(0, 4), mid: names.slice(4, 8), late: names.slice(8), key_cards: names.slice(1, 6),
  synergies: [syn, { ...syn, kind: 'keyword', value: 'Flying' }], keep_lands_min: 2, keep_lands_max: 4,
  commanders: [{ name: names[2], mana_value: 4, color_identity: ['B', 'R'], themes: [{ kind: 'theme', value: 'sacrifice' }, { kind: 'type', value: 'Wizard' }], support: names.slice(5, 10) }],
  mana: { deck_size: 60, lands: 24, recommended_lands: 24, sources: { W: 5, U: 12, R: 10 }, required_sources: { W: 9, U: 14, R: 13 }, early_plays: 6,
    issues: [{ code: 'too_few_sources', color: 'W', have: 5, need: 9, swap_from: 'Mountain' }, { code: 'high_curve', color: null, have: 5, need: 3, swap_from: null }] },
}
const deckCards = names.map((name, i) => ({ name, quantity: i % 4 + 1, board: i === 11 ? 'side' : 'main', mana_cost: costs[i], mana_value: i, type_line: types[i], scryfall_oracle_id: null, produces: types[i].includes('Land') ? ['R'] : [], owned: i % 3 }))
export const deck = { id: 'd1', name: 'Izzet Spellslinger Extravaganza Deluxe Edition', format: 'commander', notes: 'Some notes https://example.com/a/very/long/url/that/does/not/break/anywhere/at/all/really', created_at: now, updated_at: now,
  cards: [{ ...deckCards[1], board: 'commander', quantity: 1 }, ...deckCards], decklist: '', validation: { legal: false, main_count: 59, side_count: 1, issues: [{ code: 'too_few_cards', card: null, count: 59, limit: 99 }, { code: 'not_legal', card: 'Asmoranomardicadaistinaculdacar', count: null, limit: null }] },
  tags: [{ kind: 'theme', value: 'spellslinger' }], archetype: 'midrange', overview, game_code: 'ABCD12', game_name: 'Freitagsrunde', collection_id: 'c1', collection_name: 'ManaBox Sammlung', suggest_unowned: true }
const formatIds = ['standard', 'pioneer', 'modern', 'legacy', 'vintage', 'pauper', 'limited', 'commander']
export const formats = { rules_updated: '2026-12-01', banned_list_url: 'https://magic.wizards.com/en/banned-restricted-list', tournament_rules_url: 'https://x', formats: formatIds.map((id) => ({ id, min_main_deck: 60, max_sideboard: 15, max_copies: 4, rarity: null, rotating: false, official_url: 'https://x', commander: id === 'commander', banned: names, restricted: [], legal_card_count: 30000 })) }
const built = (archetype: string) => ({ archetype, colors: ['U', 'R'], missing_cards: 0, over_budget: true, unowned_cards: 3, unowned_price_eur: 12.5,
  cards: deckCards.map((c, i) => ({ ...c, functions: ['removal', 'draw'], theme: [{ kind: 'theme', value: 'spellslinger', roles: ['payoff'], score: 1 }], missing: i % 3 })),
  stats: { lands: 24, spells: 36, creatures: 12, average_mana_value: 3.1, curve: overview.curve, functions: { removal: 6, draw: 4 }, theme_cards: 20, price_eur: 123.45 },
  validation: deck.validation, overview })
export const build = { format: 'commander', colors: ['U', 'R'], variants: [built('aggro'), built('midrange'), built('control')], commander_options: names.slice(1, 4).map((name, i) => ({ name, mana_cost: costs[i + 1], type_line: types[i + 1], color_identity: ['U'], scryfall_oracle_id: null })) }
export const match = { total: 500, cards: names.map((name, i) => ({ name, mana_cost: costs[i], mana_value: i, type_line: types[i], color_identity: ['U'], scryfall_oracle_id: null, score: 1, matches: [{ kind: 'theme', value: 'spellslinger', roles: ['member', 'enabler', 'payoff'], score: 1 }, { kind: 'keyword', value: 'Flying', roles: ['member'], score: 1 }] })) }
export const editSuggestions = { archetype: 'midrange', colors: ['U', 'R'], target_size: 99, main_count: 59, lands: 20, target_lands: 37,
  needs: [{ code: 'cards_missing', have: 59, need: 99, role: null }, { code: 'lands_short', have: 20, need: 37, role: null }, { code: 'role_short', have: 1, need: 8, role: 'removal' }],
  add: names.map((name, i) => ({ name, mana_cost: costs[i], mana_value: i, type_line: types[i], scryfall_oracle_id: null, functions: ['removal'], score: 1, reasons: [{ code: 'theme', value: 'spellslinger' }, { code: 'synergy', value: 'Flying' }, { code: 'unowned', value: null }], price_eur: 3.5, produces: [], owned: 0 })),
  cut: names.slice(0, 4).map((name) => ({ name, quantity: 1, reasons: [{ code: 'off_theme', value: null }, { code: 'high_cost', value: null }] })) }
const commanders = names.slice(0, 9).map((name, i) => ({ name, mana_cost: costs[i], type_line: types[i], color_identity: ['W', 'U', 'B', 'R', 'G'].slice(0, i % 6), scryfall_oracle_id: null, owned: null, mana_value: i, power: '2', toughness: '2', matches: [{ kind: 'theme', value: 'sacrifice', roles: ['member', 'payoff'], score: 5 }] }))
const tip = (name: string, i: number) => ({ name, mana_cost: costs[i], mana_value: i, type_line: types[i], scryfall_oracle_id: null, functions: ['removal'], price_eur: 3.5, produces: [], owned: i % 2,
  reasons: [{ code: 'feeds', kind: 'theme', value: 'sacrifice', role: null }, { code: 'role', kind: null, value: null, role: 'removal' }] })
export const commanderTips = { commanders: [commanders[2]], colors: ['B', 'R'],
  tags: [{ kind: 'theme', value: 'sacrifice', roles: ['payoff'] }, { kind: 'type', value: 'Wizard', roles: ['payoff'] }],
  groups: [{ id: 'synergy', tag: { kind: 'theme', value: 'sacrifice' }, have: null, need: null, cards: names.slice(5, 8).map(tip) },
    { id: 'removal', tag: null, have: 2, need: 10, cards: names.slice(8, 10).map(tip) }] }
export const commanderAdvice = { strategy: 'Discard your hand, then cast the commander for {B}.', picks: [{ ...tip(names[10], 10), explanation: 'Fills the hand again after discarding.' }] }
export const collection = { id: 'c1', name: 'ManaBox Sammlung vom Dezember mit einem sehr langen Namen', created_at: now, updated_at: now, card_count: 4000, unique_count: 2500,
  cards: names.map((name, i) => ({ name, quantity: i + 1 })), unknown: ['Somecardnamethatisunknownandverylongwithoutspaces', 'Other'] }
export const game = { id: 'g1', code: 'ABCD12', name: 'Freitagsrunde bei Sven im Keller', created_at: now, me: { id: 'p1', display_name: 'Sven', is_host: true },
  players: [{ id: 'p1', display_name: 'Sven', is_host: true }, { id: 'p2', display_name: 'Averyveryverylongplayernamewithoutspaces', is_host: false }],
  decks: [{ id: 'd1', name: deck.name, format: 'commander', player: 'Sven', updated_at: now }] }
const draftCard = (name: string, i: number) => ({ name, mana_cost: costs[i], mana_value: i, type_line: types[i], colors: ['U'], rarity: ['common', 'uncommon', 'rare', 'mythic'][i % 4], keywords: ['Flying'], roles: ['removal'] })
export const draft = { id: 'dr1', game_code: 'ABCD12', set_code: 'DSK', set_name: 'Duskmourn: House of Horror', status: 'drafting', is_host: true, seat_count: 8, round: 1, rounds: 3, total_picks: 14,
  seats: Array.from({ length: 8 }, (_, i) => ({ name: i ? `Bot ${i}` : 'Sven', bot: i > 0, picks: 3, waiting: 1 })), my_seat: 0,
  pack: { id: 1, cards: names.map(draftCard) }, pool: names.map(draftCard), version: 1 }
const packs = names.slice(0, 6).map((name, i) => ({ id: i, name: `${name} ${i}`, theme: 'Spellslinger Extravaganza', product_code: 'J25', colors: ['U'], card_count: 20 }))
export const jsProducts = [{ code: 'J25', name: 'Foundations Jumpstart', release_date: '2024-11-15', pack_count: 120, theme_count: 60 }, { code: 'JMP', name: 'Jumpstart', release_date: '2020-07-17', pack_count: 121, theme_count: 46 }]
export const jsCombined = { name: 'Combined', packs, cards: deckCards, tags: deck.tags, overview }
export function mockApi(path: string, method: string): unknown {
  const p = path.split('?')[0]
  if (p === '/api/health') return { status: 'ok', version: '0.27.0', llm_enabled: true }
  if (p === '/api/formats') return formats
  if (p === '/api/decks' && method === 'GET') return Array.from({ length: 3 }, (_, i) => ({ id: 'd1', name: deck.name + i, format: 'commander', updated_at: now, main_count: 99, side_count: 0 }))
  if (p.startsWith('/api/decks/') && !p.includes('export')) return deck
  if (p === '/api/builder/decks') return build
  if (p === '/api/builder/edit-suggestions') return editSuggestions
  if (p === '/api/builder/alternatives') return editSuggestions.add.slice(0, 5)
  if (p === '/api/commanders') return commanders
  if (p === '/api/commanders/tips') return commanderTips
  if (p === '/api/assistant/commander-tips') return commanderAdvice
  if (p === '/api/themes/match') return match
  if (p === '/api/themes/related') return [{ kind: 'theme', value: 'counterspells', label: 'Counterspells', matched: '', card_count: 300, shared: 40 }, { kind: 'keyword', value: 'Prowess', label: 'Prowess', matched: '', card_count: 120, shared: 30 }]
  if (p === '/api/themes/suggest') return []
  if (p === '/api/themes/info') return null
  if (p === '/api/collections' ) return [{ ...collection, cards: undefined }]
  if (p.startsWith('/api/collections/')) return collection
  if (p === '/api/cards/images') return {}
  if (p.match(/^\/api\/games\/[^/]+\/drafts$/)) return [{ id: 'dr1', set_code: 'DSK', set_name: 'Duskmourn: House of Horror', status: 'drafting', seat_count: 8, seated: 2 }]
  if (p.startsWith('/api/games/')) return game
  if (p === '/api/drafts/sets') return [{ code: 'DSK', name: 'Duskmourn: House of Horror', set_type: 'expansion', release_date: '2024-09-27' }]
  if (p.startsWith('/api/drafts/dr2')) return { ...draft, id: 'dr2', status: 'done', pack: null }
  if (p.startsWith('/api/drafts/')) return draft
  if (p === '/api/jumpstart/products') return jsProducts
  if (p === '/api/jumpstart/packs') return packs
  if (p === '/api/jumpstart/combined') return jsCombined
  if (p === '/api/jumpstart/deal') return [{ player: 'Sven', packs: packs.slice(0, 2) }, { player: 'Averyveryverylongplayernamewithoutspaces', packs: packs.slice(2, 4) }]
  return undefined
}
