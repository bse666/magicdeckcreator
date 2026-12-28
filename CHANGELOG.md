# Changelog

All notable changes to this project are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.30.0] - 2026-12-28

### Added
- Search commanders by properties, not only by name: themes, creature types
  and keywords, color identity (exactly, at most or at least the chosen
  colors, or colorless), words in the rules text, card type, mana value,
  power and toughness. Properties can be combined with each other, a name and
  a collection.
- Commanders that reward a chosen theme or type are listed first, and each
  result says how it fits. "Show more commanders" lists up to 60.
- The search is still there after looking at a commander.
- The MCP tool `find_commanders` accepts the same properties.

## [0.29.1] - 2026-12-28

### Fixed
- Legendary Vehicles, legendary Spacecraft with power and toughness, and
  Grist, the Hunger Tide can lead Commander decks: they are found in the
  commander search, offered for your collection and pass the deck check.

## [0.29.0] - 2026-12-27

### Added
- Build around a commander: search one by name (any language, typos allowed)
  and see what it cares about, read from its rules text. Change the themes as
  you like.
- Card tips for the commander, grouped by synergy and by role (ramp, card
  draw, removal, board wipes, protection, lands), each with a reason and how
  many the deck has and needs. Tips respect color identity, legality and your
  collection. They also show while you edit a saved Commander deck.
- Cards you pick from the tips are in every deck built around the commander.
- Claude can pick and explain cards for the commander (needs
  `ANTHROPIC_API_KEY`). Names, legality and colors are checked before a pick
  is shown. The game plan text now knows the commander's rules text.
- MCP tools `find_commanders` and `commander_tips`; `build_deck` accepts a
  commander without tags and cards to include.

### Changed
- `build_deck` over MCP: `tags` is optional and comes after `format`. Clients
  that pass arguments by name are not affected.

### Fixed
- Cards that exile your own creature to return it no longer count as removal.
- The server status shows the released version again.

## [0.28.0] - 2026-12-16

### Added
- Draft cards show their rarity at a glance: each card in the pack has a
  frame in the rarity's color (common gray, uncommon blue, rare gold,
  mythic orange with a glow, special teal, bonus pink), the rarity's name
  stays written under the card, and a small legend above the pack lists
  the colors. Your picks and the deck builder show a colored letter badge
  (C/U/R/M/S/B) with the full name on hover and for screen readers.
- All rarity colors meet a 4.5:1 contrast in the light and the dark theme;
  a browser test checks the frames in both schemes.

## [0.27.2] - 2026-12-16

### Fixed
- In dark mode, search fields, selects and text areas now stand out from the
  page: they get their own background, a clearly visible border, readable
  placeholder text and a purple focus ring. Contrast meets WCAG AA in light
  and dark mode (borders at least 3:1 against the page, text and
  placeholders at least 4.5:1). Red warnings and highlighted card names are
  brighter in dark mode so they stay readable.

### Added
- Browser test that checks form field contrast in light and dark mode.

### Changed
- CI, security scan and release builds pull all Docker Hub images (BuildKit,
  base images, Postgres for the compose checks) through Google's public
  mirror (mirror.gcr.io),
  because Docker Hub rate-limits GitHub's shared runners.

## [0.27.1] - 2026-12-16

### Fixed
- Phones (e.g. iPhone 13, 390 px wide) no longer need zooming out: every
  page now fits the screen without horizontal scrolling. The main column
  used to grow to the width of its widest content; it now takes the screen
  width and long card names, tables, form fields and the game plan wrap.
- The game plan's phase list stacks under its headings on small screens,
  format rules open full width below the format buttons, and mana symbols
  in draft cards without an image keep their normal size.

### Added
- Browser layout tests (Playwright, Chromium) that open every page at
  390 px and 320 px with a mocked API and fail on horizontal overflow;
  they run in CI.

## [0.27.0] - 2026-12-16

### Added
- Interactive deck editing: on a deck you can edit, every card has large,
  touch-friendly buttons to change its count (− / +), swap it (⇄ or 🎲),
  move it between main deck and sideboard, or remove it. Changes stay local
  until you save; a bar at the bottom of the screen shows the live card and
  land counts (and copies you don't own) with "Save changes" and "Discard".
  The page warns before leaving with unsaved changes.
- Suggestions after every change: the editor shows what the deck needs now
  (cards missing or too many, too few or too many lands, roles such as
  removal or card draw below the archetype's usual count), cards to add
  with the reason (fits the tags, works with a card you just added, adds a
  missing role, land in the deck's colors) and, for oversized decks, the
  weakest cards to cut. One tap adds or removes a copy.
  - API: `POST /api/builder/edit-suggestions`.
- Decks remember the collection they were built from (`collection_id`,
  `suggest_unowned` on decks; migration 0010). Owned cards come first in
  suggestions and swaps, and cards you don't own are marked in the deck,
  also on the read-only view. The collection can be chosen or changed in
  the editor.

### Changed
- The deck page layout adapts to small screens: card rows wrap into name
  and controls, buttons are at least 44 px on touch screens.

## [0.26.1] - 2026-12-16

### Fixed
- Swap suggestions (⇄) open in a floating list above the page instead of
  inside the card columns, so they are no longer cut off or wrapped in the
  creature and land columns. The list stays inside the window, scrolls when
  long and closes with Escape or a click elsewhere.
- Swap suggestions show the card on hover or keyboard focus, like the deck
  list, and use localized card names.

## [0.26.0] - 2026-12-16

### Added
- Building from a collection can also suggest cards you do not own yet
  ("Also suggest cards I don't own"). Your own cards come first; other cards
  are only added where they improve the deck. Every card you lack is marked
  "not in your collection" (or how many copies are missing), and the deck
  shows how many cards you still need and roughly what they cost. Swap
  suggestions follow the same choice and mark unowned cards.
  - API: `suggest_unowned` in `POST /api/builder/decks` and
    `/api/builder/alternatives`; cards get `missing`, variants
    `unowned_cards` and `unowned_price_eur`, alternatives `owned`.
  - MCP: `build_deck` takes `suggest_unowned` and lists `not_owned` cards;
    `find_cards` takes `collection`.

### Fixed
- Building from an imported collection now uses the collection everywhere:
  the matching cards list and the follow-up tag suggestions only show cards
  you own (`collection` in `POST /api/themes/match` and `/api/themes/related`),
  so they agree with the built decks.
- Changing the collection (or the new option) no longer keeps showing decks
  that were built before the change.
- The "Build decks" button is shown as soon as a collection is chosen (for
  example after "Build a deck from this collection"), with a hint when a
  format or a tag is still missing, instead of being hidden.
- Collections whose cards do not fit the tags no longer fail: the deck colors
  then follow the cards you own instead of defaulting to red.
- Clear messages when a collection has no usable cards for the format or
  colors, no possible commander, or lacks the chosen commander
  (`no_cards_in_collection`, `no_commander_in_collection`,
  `commander_not_owned`), and a hint when no card of the deck fits the tags.
- A deleted collection (or one from an old link) is no longer kept selected.
- Budget mode with a collection counts only the cards you still have to buy.
- Swapping a card in a collection deck marks copies you do not own.

### Changed
- Real collection exports are ignored by Git; tests use a small synthetic
  ManaBox-style CSV.

## [0.25.1] - 2026-12-05

### Security
- Runtime image ships OpenSSL 3.5.10 (Debian security update for
  CVE-2026-107494 and CVE-2026-124709).
- The security scan now builds the image without the build cache, and
  releases always rebuild the runtime stage, so a cached `apt-get upgrade`
  layer can no longer hide new Debian security fixes.

## [0.25.0] - 2026-12-04

### Added
- Colored mana symbols instead of `{B}`-style text: mana costs in card lists,
  the deck page, the theme finder, swap suggestions, commanders, drafts and
  the game plan text from Claude show symbols for colors, generic numbers,
  X, hybrid, Phyrexian, snow, tap/untap and more. Color names (color filter,
  deck colors, mana check, Jumpstart packs, theme hints) get their symbol
  too. Every symbol has a spoken name for screen readers and a tooltip.
  Text exports stay plain text.
- Symbols are bundled SVGs built from the Mana font by Andrew Gioia
  (SIL OFL 1.1); see NOTICE.md.

## [0.24.0] - 2026-12-03

### Added
- Mana check in the game plan of built and saved decks: land count against a
  recommendation (by deck size, average mana value and ramp), color sources
  against what the colored spells need, and warnings for few early plays or a
  high curve. Every warning comes with a suggestion, e.g. which basic lands to
  swap.
- Budget mode: a price limit in EUR when building decks (expensive cards are
  left out until each variant fits; basic lands count as free), the price of
  each variant, and a budget on the deck page with the most expensive cards.
  With a budget, the swap button suggests only cheaper cards for the same job
  and shows their prices.
- Opening hand simulation: 10,000 hands show how often the opening hand is
  playable (2 to 5 lands and a spell castable by turn 3 with the colors of
  those lands), how often after one mulligan, and why hands fail.
- A back link on every page except the start page.
- Commander choices in the builder show the card on hover.

### Fixed
- Choosing another commander now shows the new commander and deck; the
  variant view kept the previous one.

## [0.23.1] - 2026-12-03

### Fixed
- Mulligan in the sample hand: after a mulligan you now pick the cards to put
  on the bottom of the library (London mulligan) by clicking them; before,
  the hand stayed at seven cards. Drawing waits until they are chosen.
- Saving a deck after a draft: the deck is saved into the draft's game (it
  used the game last opened in this browser, or none), the deck page confirms
  it, the draft page links to the saved deck, the button shows that it is
  saving, and errors name the problem.

### Changed
- Draft: the pick counter shows the total ("pick 5 of 42"), a line explains
  the goal (pick all cards, then build at least 40 cards from about 23 picks
  and 17 free basic lands), and deck building shows picks, lands and how many
  cards are still missing.

## [0.23.0] - 2026-12-03

### Added
- Card images in draft packs and sample hands show the card enlarged next to
  the pointer on hover or keyboard focus, so the rules text is readable.
- Draft: a short line under each card with what it does (removal, card draw,
  counterspell, ramp, board wipe) and up to three keywords, next to the
  rarity. It can be switched off; the choice is remembered in the browser.
- German names for rarities and common keywords.

### Changed
- Card previews are larger (up to 400 px wide, limited by the screen) so the
  text stays readable at normal resolutions.

## [0.22.1] - 2026-12-03

### Fixed
- The container runs as numeric user `1000:1000` instead of the user name
  `app`, so hosts that fail to look the name up ("unable to find user app: no
  matching entries in passwd file") can start it. Existing image cache
  volumes keep working (same user id).

### Changed
- Releases start the just-published image with Docker Compose, once with new
  volumes and once more with the same volumes as after an update, and check
  the health endpoint and the image cache before the release is created.

## [0.22.0] - 2026-12-03

### Added
- Tag explanations: hovering (or focusing) a theme, creature type or keyword in
  the search shows what it is, how many cards have it, their main colors and
  example cards. Curated texts for themes and common keywords in English and
  German; other keywords show their reminder text. The suggestion picked with
  the arrow keys is described below the list.
- Follow-up tags: after choosing a tag, the search suggests tags that many of
  the best-fitting cards share (for example "Warrior" after "Goblin"), so the
  deck can be narrowed down with one click.
- API: `GET /api/themes/info` and `POST /api/themes/related`.

### Changed
- Card previews open next to the pointer instead of over the list, never
  leave the visible screen (they flip sides near the edges and scale down on
  small screens) and let clicks through to the cards behind them. They appear
  after a short delay to avoid flicker, follow the pointer, close with Escape
  or on scrolling, open on keyboard focus and on tap, and show both faces of
  double-faced cards.

## [0.21.0] - 2026-12-03

### Added
- MCP tool `external_links`: links to EDHREC, MTGGoldfish, Scryfall and
  Commander Spellbook for cards (names in any language), a commander or a
  format. The server only builds the links and never requests those sites.

## [0.20.1] - 2026-12-03

### Fixed
- Docker Compose: the database did not start with PostgreSQL 19, which
  refuses a volume at `/var/lib/postgresql/data`. The `db-data` volume is now
  mounted at `/var/lib/postgresql`. Download `docker-compose.yml` again; the
  existing volume is reused (no data could have been stored with the old
  mount). The README explains PostgreSQL major upgrades with dump and restore.
- CI starts the whole stack with Docker Compose, restarts it and checks the
  health endpoint, so such start-up errors are caught before a release.

### Documentation
- Terms review of external Magic data sources (EDHREC, MTGGoldfish,
  Commander Spellbook, 17Lands) and a plan for MCP lookup tools that stay
  within them (docs/EXTERNAL_DATA.md).

## [0.20.0] - 2026-12-03

### Added
- Localized card names: with the interface in German (or another language
  Scryfall knows), card names are shown in that language where a printed
  translation exists. The English name stays available as a tooltip.
- Decklists and collections can use foreign card names, for example German
  names from a printed card list; they are matched to the English card.

## [0.19.0] - 2026-12-03

### Added
- Share links:
  - The deck search (format, tags, colors and collection) is kept in the
    address, so a search can be bookmarked or shared. "Copy link to this
    search" copies it.
  - Deck links show a preview in chat apps and social networks: Open Graph
    and Twitter tags with the deck name, format, card count, key cards and
    a card image.
  - Deck pages have a "Share" button in browsers that support it (mostly
    phones).

## [0.18.0] - 2026-12-03

### Added
- Collections: import the cards you own from a CSV export or a card list.
  - CSV exports of Moxfield, Deckbox, ManaBox, Archidekt, Dragon Shield and
    similar apps work, as do card lists like decklists or bare names. All
    printings of a card are added up.
  - Collections are stored like decks: anyone with the view link can see
    them, and only the edit link can add cards, replace them or delete the
    collection (`/api/collections`, migration `0009`).
- Build decks only from a collection: choose it next to the tags, or follow
  "Build a deck from this collection". Copies are limited to the owned ones,
  and basic lands are always available. Swaps stay within the collection.
  When too few fitting cards are owned, the builder says how many slots
  basic lands filled.
  - Also available as `collection` in `POST /api/builder/decks`,
    `/api/builder/alternatives` and the MCP `build_deck` tool.

## [0.17.0] - 2026-12-03

### Added
- Test the deck, on deck pages and for built decks:
  - Draw a sample hand, take a mulligan or draw more cards.
  - Play 1000 goldfish games, which are games without an opponent. Each turn
    plays one land, then the most expensive spells the lands can pay for.
    They show how often opening hands are keepable, and for turns 1 to 8 how
    often the land drop was made, the lands in play, the mana used and the
    spells cast.

## [0.16.0] - 2026-12-03

### Added
- Swap or reroll single cards: next to each card of a built deck, ⇄ shows
  similar cards and 🎲 picks one of the best five at random.
  - Similar cards do the same job (removal, card draw, ramp and so on), have
    the same card type and a close mana value, and fit the deck's tags and
    colors.
  - Saved decks with an edit link offer the same buttons and save the swap
    right away.
  - The suggestions come from `POST /api/builder/alternatives`.

### Fixed
- Built decks with modal cards that have a land face (for example
  "Spell // Land") had one card too many per such card.
- The opening hand advice no longer shows a minimum above the maximum for
  decks with very many lands.

## [0.15.0] - 2026-12-03

### Added
- Commander format: 100-card singleton decks with one commander (or two
  with Partner, Friends forever, Choose a Background or Doctor's companion).
  - Validation checks the exact deck size, the commander, the color identity,
    single copies and the Commander banned list.
  - Decks have a commander board (migration `0008`). Decklists read and write
    a `Commander` section, as in MTGA exports.
  - Exports put the commander where each client expects it: a Commander
    section in Arena and .txt, the sideboard in MTGO, `[Commander{top}]` in
    Archidekt, and first in the main deck elsewhere.
- Commander deck builder: the legendary creature that fits the tags best leads
  the deck, and its color identity sets the card pool. The deck has more ramp
  and card draw, 34 to 37 lands with the dual lands in its colors and Command
  Tower, and one copy of each card.
  - Up to eight other fitting commanders are offered to rebuild around
    (`commander` in `POST /api/builder/decks` and in the MCP `build_deck` tool).
- Link to the Magic Tournament Rules next to the official format rules
  (`tournament_rules_url` in `/api/formats`).

## [0.14.0] - 2026-12-03

### Added
- Card image cache: images are fetched from Scryfall once, on first view, and
  kept in the new `image-cache` Docker volume (`/data/images`), so they survive
  restarts and image updates. The app serves them at
  `/api/cards/images/{oracle_id}/{small|normal|back}`.
  - Fetches send a User-Agent, run four at a time with a short pause between
    them, and failed images are not retried for ten minutes.
  - Settings: `IMAGE_CACHE`, `IMAGE_CACHE_MAX_MB` (least recently viewed images
    go first) and `IMAGE_CACHE_MAX_AGE_DAYS`.
  - `/api/health` reports `image_cache`.

### Fixed
- Card images load lazily in the draft pack view, and a card image that fails
  to load falls back to the card name or text.

## [0.13.0] - 2026-12-02

### Added
- Booster draft inside a game: the host opens a draft lobby for a set
  (2 to 8 seats), players take seats, empty seats are filled with bots, and
  everyone picks from real booster packs built from MTGJSON booster
  definitions (a 10/3/1 fallback for sets without one). Packs pass left,
  right, left over three rounds; picks update live over a WebSocket.
- Deck building from the drafted pool with a 17-land suggestion; the deck is
  saved to the game in the new `limited` format (40 cards, no copy limits).
- `import-sets` imports the list of draftable sets after each card data
  check (migration `0007`); `draft-sim SET` simulates a bot draft.
- `GET /api/drafts/sets`, `/api/games/{code}/drafts`, `/api/drafts/{id}`
  with seat, start and pick endpoints and `/api/drafts/{id}/live`.
- MCP server for AI clients at `/mcp` (streamable HTTP, official MCP Python
  SDK), enabled by `MCP_TOKEN` and protected by a bearer token. Tools:
  `search_cards`, `list_formats`, `list_themes`, `find_cards`, `build_deck`,
  `explain_synergies` and `export_deck`. Setup for Claude Code, Claude
  Desktop and other clients in the README.
- `/api/health` reports `mcp_enabled`.

## [0.12.0] - 2026-12-02

### Added
- Jumpstart: pack lists of all Jumpstart products (Jumpstart, Jumpstart 2022,
  Foundations Jumpstart and the Jumpstart boosters of other sets) are imported
  from MTGJSON deck data after each card data check (`import-jumpstart`,
  migration `0006`; set `JUMPSTART_IMPORT=false` to skip).
- Jumpstart page (`/jumpstart`): deal random packs to a list of players or
  choose packs by product and theme, then see the shuffled deck with its game
  plan, synergies and card list and download it in every export format.
  Shuffled decks have shareable links (`/jumpstart?packs=1&packs=2`).
- `GET /api/jumpstart/products`, `/packs`, `/combined`, `/export` and
  `POST /api/jumpstart/deal`.

## [0.11.0] - 2026-12-02

### Added
- Optional Claude assistant, active only when `ANTHROPIC_API_KEY` is set:
  "Find tags with Claude" turns a free-text deck idea into theme, type and
  keyword tags (validated against the catalog and card data), and "Explain
  the game plan with Claude" writes a game plan from the deck analysis, in
  English or German (`POST /api/assistant/interpret`, `/api/assistant/game-plan`).
- `ANTHROPIC_MODEL` (default `claude-opus-5-5`) and
  `ASSISTANT_REQUESTS_PER_HOUR` (default 30 per client address) settings.
  Declined requests are retried on Anthropic's recommended fallback model;
  failures leave the rule-based results in place.

## [0.10.0] - 2026-12-02

### Added
- Scryfall oracle card bulk import (`python -m app.cli import-scryfall`):
  image links and daily prices per card (migration `0005`), run after each
  card data check unless `SCRYFALL_IMPORT=false`; unchanged bulk files are
  skipped.
- `GET /api/cards/images?names=...` for image links and prices.
- Card names in deck lists, built variants and theme results show the card
  image (both faces for double-faced cards) on hover or keyboard focus.
- Approximate deck price in USD and EUR on the deck page.

## [0.9.0] - 2026-12-02

### Added
- Open games without accounts: a host opens a game with a display name and
  shares its six-character code or invite link; others join with a display
  name (unique per game, up to 16 players). Membership is kept in an
  HMAC-signed, HTTP-only cookie per game (`SECRET_KEY`).
- Decks saved while a game is active are listed in that game with the
  player's name; only members see the game's decks.
- Inactive games are deleted after `GAME_EXPIRY_DAYS` (default 30); their
  decks stay reachable through their links. Migration `0004`.
- "Play together" section on the home page and a game page with players,
  decks, invite link and leave button (English and German).

## [0.8.0] - 2026-12-02

### Added
- Deck exports via `GET /api/decks/{id}/export?format=...`: MTG Arena and
  plain text, Magic Online `.dek`, classic `.dec`, Cockatrice `.cod`,
  Moxfield and Archidekt text, and CSV. Double-faced cards use their front
  face name in game client formats; split cards keep both halves.
- Export section on the deck page with a short import hint per format.

## [0.7.0] - 2026-12-02

### Added
- Deck overview with a game plan: archetype (given or recognized from the
  cards), early, mid and late game cards, key cards, interaction counts,
  mulligan guidance and synergies per tag (part of it, enabled by, rewarded
  by). Shown for built variants and on every saved deck page.
- Decks store the tags and archetype they were built for (migration `0003`);
  updates without tags keep them.
- Prettier configuration matching the existing frontend code style.

### Fixed
- Frontend files reformatted by a default Prettier run in 0.6.0 are back in
  the project style.

## [0.6.0] - 2026-12-02

### Added
- Rule-based deck builder (`backend/app/builder`): builds 60-card aggro,
  midrange and control variants from tags. It picks colors from the best theme
  cards (or uses the given colors), reserves slots for theme cards while
  balancing payoffs with enablers, fills role quotas (creatures, removal,
  counterspells, card draw, sweepers, finishers) within a mana curve, respects
  copy limits and restricted cards, and adds dual and basic lands by color
  requirements.
- `POST /api/builder/decks` returns the variants with stats (curve, roles,
  theme cards) and format validation.
- "Build decks" on the home page shows the variants in tabs with a mana curve
  and saves the chosen one as a deck with view and edit links.
- `python -m app.cli build-deck` and real-data deck builds in the card data
  workflow.

## [0.5.1] - 2026-12-02

### Security
- Decklist parsing no longer uses a regular expression that could backtrack
  polynomially on crafted input (CodeQL `py/polynomial-redos`). Lines are now
  parsed piece by piece and limited to 200 characters.

## [0.5.0] - 2026-12-02

### Added
- Theme catalog (`backend/app/themes/themes.json`) with 17 curated deck themes
  such as tokens, lifegain, sacrifice, graveyard and blink, including German
  search aliases.
- `GET /api/themes` and `GET /api/themes/suggest`: typo-tolerant suggestions
  across curated themes, card subtypes (e.g. creature types) and keywords.
- `POST /api/themes/match`: scores cards by how well they fit up to five tags,
  with a role per tag (part of it, enables it, rewards it), filtered by format
  and colors. Cards fitting several tags get a synergy bonus.
- In-memory card index for matching, reloaded after each card data import.
- `python -m app.cli match-themes` and a real-data theme check in the card
  data workflow.
- Theme finder on the home page with suggestions, tag chips, color filter and
  ranked results (English and German).

## [0.4.0] - 2026-12-02

### Added
- Deck storage in PostgreSQL (`decks`, `deck_cards`; migration `0002`).
- Deck API: create, read, list by ids, update and delete. Viewing needs only
  the deck id; changing or deleting needs the secret edit token
  (`X-Edit-Token`), which is stored only as a hash.
- Plain-text decklist parsing (MTGA/MTGO style, `SB:` lines, sideboard
  section) with case-insensitive and front-face name matching.
- Deck validation against the format: deck and sideboard size, copy limit,
  banned, restricted and not-legal cards.
- Web app: "My decks" on the start page, deck page with view link and edit
  link, editor with decklist text, notes and format.
- Client-side routes are served by the backend (single-page app fallback).

### Removed
- The placeholder "Open game" button (comes back with the game feature).

## [0.3.0] - 2026-12-02

### Added
- Format rules for Standard, Pioneer, Modern, Legacy, Vintage and Pauper
  (`backend/app/formats/formats.json`): deck size, sideboard, copy limit,
  rarity and rotation. Banned and restricted lists come from the card data
  and update with each import.
- `GET /api/formats` and `GET /api/formats/{id}`.
- Format picker in the web app with rules on hover or keyboard focus and a
  details panel with banned/restricted lists and links to the official rules.
- Optional German UI translation (`frontend/src/locales/de.json`).

## [0.2.1] - 2026-12-02

### Changed
- Card data is imported on start and then checked every 30 days instead of
  every 24 hours. Configure with `CARD_IMPORT_ON_START` and
  `CARD_REFRESH_DAYS` (replaces `CARD_REFRESH_HOURS`).

## [0.2.0] - 2026-12-02

### Added
- Card database with PostgreSQL migrations (Alembic) and `pg_trgm` indexes.
- MTGJSON AtomicCards import: streamed download and parse, upsert of all
  cards, removal of cards no longer listed, version tracking. Runs on start
  and every `CARD_REFRESH_HOURS` (default 24) and skips unchanged versions.
- `python -m app.cli import-cards [--force] [--file PATH]` for manual imports.
- `GET /api/cards/search?q=` typo-tolerant card name search and
  `GET /api/cards/status` for the last import.
- Database migrations run automatically when the container starts.

## [0.1.0] - 2026-12-02

### Added
- Project plan, todo list, attribution notices and MIT license.
- FastAPI backend with health endpoint and settings from environment.
- React + TypeScript frontend with English localization file and
  attribution footer.
- Docker image (frontend built into the backend image) and
  `docker-compose.yml` with PostgreSQL.
- CI, Dependabot and a release workflow that publishes images to GHCR.
- Runtimes on current stable releases: Python 3.15, Node 26 LTS,
  PostgreSQL 19, pnpm 12.
- Daily security workflow (pip-audit, pnpm audit, Trivy, CodeQL) that
  opens an issue on findings, and a security policy.
