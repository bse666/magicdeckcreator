# Project Plan

## Goal

Build a Magic: The Gathering deck from a theme or a few striking tags. The
user picks one of several suggested deck variants and gets an overview with
a game plan, key synergies and common export formats. Several users can use
the app, draft together, and play Jumpstart.

## Decisions

- **Hosting/deployment** (2026-12-02): self-hosted via `docker-compose.yml`.
  Updates through GitHub + Docker: versioned GitHub releases trigger image
  builds pushed to GHCR. Claude may cut versioned releases.
- **Formats in v1** (2026-12-02): 60-card constructed formats with a focus on
  synergies. Commander and tournament-level rules come later.
- **Users** (2026-12-02): multi-user without password accounts. A host
  clicks "Open game" and shares a join code or link; players join with a
  display name. Identity is a signed session cookie per game.
- **Format rules** (2026-12-02): always use the current official rules
  (deck size, copy limit, sideboard, legal sets, banned/restricted lists) and
  show them in the format selection (summary on hover, details on click).
- **LLM usage** (2026-12-02): rule-based core that works without any API
  key. If `ANTHROPIC_API_KEY` is set in the Compose environment, the Claude
  API improves theme interpretation and writes the game plan text.
- **Deck storage** (2026-12-02): decks are stored in PostgreSQL and can be
  opened and edited again. Without password accounts, each deck gets a
  public view link (read-only, shareable) and a private edit link with a
  secret token. The browser remembers the edit tokens of its own decks
  ("My decks"); decks built inside an open game are also listed in that
  game. Whoever has the edit link can change or delete the deck.
- **License** (2026-12-02): MIT.
- **Tech stack** (2026-12-02): see below.

## MVP features

1. **Input with fuzzy search**: typo-tolerant autocomplete for themes, tags
   (creature types, keywords, mechanics) and card names. Format selection,
   optional colors and budget.
2. **Card database**: import from MTGJSON (card data, legalities, foreign
   names, preconstructed decks) and Scryfall bulk data (images, prices).
   Stored locally, refreshed daily.
3. **Format rules**: current rules per format (Standard, Pioneer, Modern,
   Legacy, Vintage, Pauper as candidates). Legalities and banned lists come
   from the daily data refresh; rule summaries live in data files and are
   shown in the UI on hover, with a link to the official Wizards page.
4. **Theme matching**: map themes and tags to cards via types, subtypes,
   keywords and oracle text; score cards by theme fit and synergy.
5. **Deck building rules**: format legality, 60-card minimum, 4-copy limit,
   15-card sideboard, color balance, mana curve, land count, role quotas
   (removal, card advantage, threats, win conditions).
6. **Deck variants**: suggest 2 to 3 variants (e.g. aggro, midrange,
   control); the user chooses one.
7. **Deck overview**: list grouped by type, card images, mana curve, color
   distribution.
8. **Game plan and synergies**: early, mid and late game plan, key cards,
   mulligan hints, and a synergy section explaining which cards work together
   and why.
9. **Exports**: .txt (MTGA/MTGO), .dec, Cockatrice .cod, MTGO .dek, CSV,
   Moxfield/Archidekt import text.
10. **Open game**: a host opens a game and gets a short join code and a
    shareable link. Players join with a display name, no password. Decks
    built in a game are stored with it and can be downloaded at any time.
    Games expire after a configurable period of inactivity.
11. **Deck storage**: save, list, open, edit (cards, quantities, sideboard,
    name, notes) and delete decks. Each deck has a view link and a private
    edit link; the browser keeps a "My decks" list. Exports work from any
    saved deck.

## Version 2 features

1. **Draft**: multi-user booster draft in the app. Create a draft lobby,
   choose a set, players join, pick cards from passed packs in real time
   (WebSockets), bots fill empty seats, deck building from the pool, export.
2. **Jumpstart**: category for Jumpstart products (JMP, J22, J25 and newer).
   - Random mode: each player gets random Jumpstart packs with theme
     description and download.
   - Choose mode: browse packs by product/booster theme and pick.
   - Pack lists come from MTGJSON deck data.
3. **MCP server**: expose the app to AI clients (Claude Desktop, Claude Code
   and others) via the Model Context Protocol. Tools such as `search_cards`,
   `list_formats`, `build_deck`, `explain_synergies` and `export_deck`,
   served over streamable HTTP from the same FastAPI app with the official
   Python MCP SDK. Access is protected by a token set in the Docker Compose
   environment (`MCP_TOKEN`); no user accounts needed.

## Later

- Commander and tournament rules (singleton, color identity, commander
  banned list, match/tournament regulations)
- Swap or reroll single cards
- Import own collection, build only from owned cards
- Sample hand and goldfish simulation
- EDHREC / MTGGoldfish data: not built in (decided 2026-12-03). Instead,
  MCP lookup tools for external sources within their terms; see
  [EXTERNAL_DATA.md](EXTERNAL_DATA.md)
- Share links
- Localized card names (MTGJSON foreign data) and UI translations

## Tech stack

| Area | Choice | Why |
| --- | --- | --- |
| Backend | Python 3.15, FastAPI, SQLAlchemy 2, Alembic | Best fit for data import, scoring logic and optional LLM use; native WebSockets for the draft |
| Database | PostgreSQL 19 with `pg_trgm` | Fuzzy search in the database, solid multi-user support |
| Frontend | TypeScript, React, Vite, TanStack Query, react-i18next | Large ecosystem, typed UI, localization files with English fallback |
| Identity | Open-game sessions: join code/link, display name, signed session cookie | No passwords to manage; fits game nights |
| MCP | Official Python MCP SDK, mounted in FastAPI | Reuses the same services as the web API; no extra container |
| Realtime | FastAPI WebSockets (single instance) | Enough for drafts; Redis only if we ever scale out |
| Tooling | uv, ruff, mypy, pytest; pnpm, oxlint, Vitest | Standard, fast, pinned via lock files |
| Packaging | One app image (API serves the built frontend) + PostgreSQL in Docker Compose | Minimal setup for users |
| Maintenance | Semantic versioning, CHANGELOG, Dependabot (uv, npm, Docker, Compose, Actions), GitHub Actions CI, releases build images to GHCR | Updates via GitHub + Docker |

## License

MIT (decided 2026-12-02). Card data, images and game content remain the
property of their owners; see [NOTICE.md](../NOTICE.md).

## Attribution

All data sources must be credited; see [NOTICE.md](../NOTICE.md). Any new
source gets its notice before it is used.
