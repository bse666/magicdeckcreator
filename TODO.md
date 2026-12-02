# TODO

## Planning
- [x] Draft MVP and later feature list
- [x] Collect required attributions (NOTICE.md)
- [ ] Decide formats for v1
- [ ] Decide on LLM usage
- [ ] Decide single user vs. accounts
- [x] Decide hosting (Docker Compose, images on GHCR)
- [ ] Finalize tech stack

## Repository setup
- [ ] Choose a license
- [ ] Project skeleton (backend, frontend, Docker Compose)
- [ ] CI with GitHub Actions (lint, type check, tests)
- [ ] Dependabot for all ecosystems
- [ ] CHANGELOG and release workflow (semantic versioning)
- [ ] `docker-compose.yml` for app + PostgreSQL
- [ ] GitHub Actions: build and push Docker images to GHCR on release
- [ ] Update instructions in README (`docker compose pull && docker compose up -d`)
- [ ] Localization files (English default)

## MVP
- [ ] Card data import (MTGJSON) with daily refresh
- [ ] Scryfall bulk data import (images, prices)
- [ ] Fuzzy search for themes, tags and card names
- [ ] Theme matching and card scoring
- [ ] Deck building rules engine
- [ ] Deck variants (2 to 3 per request)
- [ ] Deck overview page
- [ ] Game plan and synergy section
- [ ] Exports: .txt, .dec, .cod, .dek, CSV, Moxfield/Archidekt
- [ ] Attribution footer in the app

## Later
- [ ] Swap or reroll single cards
- [ ] Collection import
- [ ] Sample hand and goldfish simulation
- [ ] EDHREC / MTGGoldfish data
- [ ] Accounts, saved decks, share links
- [ ] Localized card names and UI translations
