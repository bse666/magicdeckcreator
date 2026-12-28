# TODO

## Planning
- [x] Draft MVP and later feature list
- [x] Collect required attributions (NOTICE.md)
- [x] Decide formats for v1 (60-card constructed)
- [x] Decide on LLM usage (rule-based, optional Claude API)
- [x] Decide identity model (open game with join code/link, no passwords)
- [x] Decide hosting (Docker Compose, images on GHCR)
- [x] Finalize tech stack

## Repository setup
- [x] Choose a license (MIT)
- [x] Project skeleton (FastAPI backend, React frontend)
- [x] `docker-compose.yml` for app + PostgreSQL
- [x] CI with GitHub Actions (lint, type check, tests)
- [x] Dependabot for uv, npm, Docker, Compose and Actions
- [x] CHANGELOG and release workflow (semantic versioning)
- [x] GitHub Actions: build and push Docker images to GHCR on release
- [x] Update instructions in README (`docker compose pull && docker compose up -d`)
- [x] Localization files (English default)
- [x] Security workflow: dependency audits, Trivy, CodeQL, issue on failure

## MVP
- [x] Card data import (MTGJSON) with daily refresh
- [x] Scryfall bulk data import (images, prices)
- [x] Format rules data (current legalities, banned lists, rule summaries)
- [x] Deck storage: decks table, save/load/edit/delete API, view and edit links
- [x] "My decks" list in the browser and deck editor page
- [x] Format selection UI with rules on hover
- [x] Fuzzy search for card names (API)
- [x] Fuzzy search for themes and tags
- [x] Theme matching and card scoring
- [x] Deck building rules engine (60-card formats)
- [x] Deck variants (2 to 3 per request)
- [x] Deck overview page
- [x] Game plan and synergy section
- [x] Optional Claude API integration (`ANTHROPIC_API_KEY`) for themes and game plan text
- [x] Exports: .txt, .dec, .cod, .dek, CSV, Moxfield/Archidekt
- [x] Open game: host creates game, join code and share link
- [x] Join game with display name (signed session cookie)
- [x] Store decks per game, expire inactive games
- [x] Attribution footer in the app

## Version 2
- [x] Draft: lobby, set selection, real-time picks via WebSockets
- [x] Draft: bots for empty seats
- [x] Draft: deck building from pool and export
- [x] Jumpstart: import pack lists from MTGJSON
- [x] Jumpstart: random packs per player with description and download
- [x] Jumpstart: choose packs by product/booster theme
- [x] MCP server: card search, formats, deck building, synergies, export
- [x] MCP server: `MCP_TOKEN` auth and setup docs for AI clients

## Later
- [x] Commander and tournament rules
- [x] Swap or reroll single cards
- [x] Collection import
- [x] Sample hand and goldfish simulation
- [x] EDHREC / MTGGoldfish data: terms reviewed, not built in (see docs/EXTERNAL_DATA.md)
- [x] MCP tool `external_links` (links to EDHREC, MTGGoldfish, Scryfall, Commander Spellbook)
- [x] MCP provider interface for external sources (lookups off by default)
- [ ] Ask Commander Spellbook about API use, then MCP tool `find_combos`
- [ ] Read 17Lands usage guidelines by hand before using draft data
- [x] Share links
- [x] Persistent card image cache (Docker volume)
- [x] Localized card names and UI translations
- [x] Tag explanations on hover and follow-up tag suggestions
- [x] Card preview next to the pointer, always on screen
- [x] Readable zoom for draft and hand images; ability hints under draft cards
- [x] Mana check with suggestions (land count, color sources, curve)
- [x] Budget mode: EUR price limit for built decks, cheaper alternatives
- [x] Opening hand simulation (playable hands, with reasons)
- [x] Back navigation on every page; hoverable commander choices
- [x] Colored mana symbols (SVG) in card lists, costs and texts
- [x] Collection builds: theme matches and follow-up tags from the collection
- [x] Collection builds: optionally suggest unowned cards, marked as missing
- [x] Interactive deck editing: counts, swaps, sideboard moves, save bar
- [x] Edit suggestions after each change (needs, cards to add and cut)
- [x] Decks remember their collection; unowned cards marked in the deck
- [x] Mobile layout for the rest of the app (builder, draft, collection pages)
- [x] Rarity-colored frames, badges and legend for draft cards
- [x] Readable form fields in dark mode (WCAG AA contrast in both themes)
- [x] Build around a chosen commander: card tips by synergy and role, Claude picks, MCP tools
- [x] Check Commander decks built from the collection with real card data
- [x] Legendary Vehicles and Spacecraft as commanders
- [ ] Commander search: leave out the back halves of meld cards (e.g. Brisela)
- [ ] Commander pairs (Partner, Background) on the commander page
- [ ] Commander search by properties (e.g. themes, abilities, creature type), not only by name
- [ ] Commander search by color identity (the API has a `colors` filter, the page does not offer it yet)
