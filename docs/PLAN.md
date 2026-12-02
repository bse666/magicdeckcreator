# Project Plan

## Goal

Build a Magic: The Gathering deck from a theme or a few striking tags. The
user picks one of several suggested deck variants and gets an overview with
a game plan, key synergies and common export formats.

## MVP features

1. **Input with fuzzy search**: typo-tolerant autocomplete for themes, tags
   (creature types, keywords, mechanics) and card names. Format selection,
   optional colors and budget.
2. **Card database**: import from MTGJSON (card data, legalities, foreign
   names) and Scryfall bulk data (images, prices). Stored locally, refreshed
   daily.
3. **Theme matching**: map themes and tags to cards via types, subtypes,
   keywords and oracle text; score cards by theme fit and synergy.
4. **Deck building rules**: format legality, color identity, mana curve, land
   count, role quotas (ramp, card draw, removal, win conditions), singleton
   for Commander.
5. **Deck variants**: suggest 2 to 3 variants (e.g. aggro, control, combo);
   the user chooses one.
6. **Deck overview**: list grouped by type, card images, mana curve, color
   distribution.
7. **Game plan and synergies**: early, mid and late game plan, key cards,
   mulligan hints, and a synergy section explaining which cards work together
   and why.
8. **Exports**: .txt (MTGA/MTGO), .dec, Cockatrice .cod, MTGO .dek, CSV,
   Moxfield/Archidekt import text.

## Later

- Swap or reroll single cards
- Import own collection, build only from owned cards
- Sample hand and goldfish simulation
- EDHREC / MTGGoldfish data (needs extra attribution and terms review)
- Accounts, saved decks, share links
- Localized card names (MTGJSON foreign data) and UI translations

## Tech stack (proposed, pending open decisions)

- **Backend**: Python 3.12+ with FastAPI. Best fit for data import, scoring
  logic and optional LLM integration.
- **Database**: PostgreSQL with `pg_trgm` for fuzzy search.
- **Frontend**: TypeScript.
- **Deployment**: Docker Compose (app + PostgreSQL). Images are built by
  GitHub Actions and published to GitHub Container Registry (GHCR) on each
  release; updating means `docker compose pull && docker compose up -d`.
- **Maintenance**: semantic versioning, CHANGELOG, Dependabot, GitHub Actions
  CI, GitHub releases.

## Open decisions

1. Formats in v1: Commander only, or 60-card formats as well?
2. LLM (Claude API) for theme interpretation and game plan text, or rule-based
   only?
3. Single user without login, or multi-user with accounts?

## Decisions

- **Hosting/deployment** (2026-12-02): self-hosted via `docker-compose.yml`.
  Updates through GitHub + Docker: versioned GitHub releases trigger image
  builds pushed to GHCR. Claude may cut versioned releases.

## Attribution

All data sources must be credited; see [NOTICE.md](../NOTICE.md). Any new
source gets its notice before it is used.
