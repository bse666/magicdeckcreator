# Changelog

All notable changes to this project are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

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
