# MagicDeckCreator

A web app that builds a Magic: The Gathering deck from a theme or a few tags.
Enter a theme (fuzzy search helps you find themes, tags and cards), pick one of
several suggested deck variants, and get a deck overview with a game plan,
key synergies and the usual export formats (.txt, .dec, Cockatrice .cod,
MTGO .dek, MTGA, CSV).

Pick a commander (search by name, theme, creature type, ability, colors,
rules text or mana value) and build around it: the app reads what the commander cares
about, suggests cards that fit (by synergy and by role, each with a reason)
and builds decks that contain the cards you chose. Or enter themes and get a
fitting commander. Import your collection and
build only from cards you own (or let it suggest the cards you still need), set a budget in euros and get cheaper
alternatives, check the mana base (land count, color sources, curve) with
suggestions, test decks with sample hands, goldfish games and an opening hand
simulation,
edit saved decks by hand (counts, swaps, sideboard; touch-friendly) with
suggestions after every change,
open a game and share its
code or link to work on decks together, shuffle
Jumpstart packs, or run a booster draft with friends (bots fill empty seats)
and build a 40-card deck from your picks. The interface is in English and
German, and card names are shown in your language where Scryfall has them.

Status: early development. See [docs/PLAN.md](docs/PLAN.md) and
[TODO.md](TODO.md).

## Run with Docker Compose

```sh
curl -O https://raw.githubusercontent.com/bse666/magicdeckcreator/main/docker-compose.yml
curl -o .env https://raw.githubusercontent.com/bse666/magicdeckcreator/main/.env.example
# edit .env: set POSTGRES_PASSWORD and SECRET_KEY
docker compose up -d
```

The app is then available at http://localhost:8000. On first start it
applies the database migrations and imports the card data from MTGJSON
(a few minutes); afterwards it checks for new card data every 30 days (`CARD_REFRESH_DAYS`).
Card images and prices come from Scryfall's bulk data in the same run
(`SCRYFALL_IMPORT=false` skips it). Each image is downloaded from Scryfall once,
on first view, and kept in the `image-cache` volume, so it survives restarts and
updates. `IMAGE_CACHE_MAX_MB` (default 4096) limits its size, dropping the least
recently viewed images first. `IMAGE_CACHE_MAX_AGE_DAYS` removes images not viewed
for that many days (0 keeps them). `IMAGE_CACHE=false` links to Scryfall directly.
If you mount a host folder instead of the named volume, it must be writable by
user id 1000. Otherwise the app falls back to Scryfall links and logs a warning.
Open games (join by code or link, no accounts) are deleted after 30 days without activity
(`GAME_EXPIRY_DAYS`); decks built in them stay available through their links. Player
cookies are signed with `SECRET_KEY`, so keep it secret and stable.
Unchanged data is never downloaded twice.

## Update

```sh
docker compose pull
docker compose up -d
```

The database and the image cache live in named volumes and are kept across updates.
Set `MDC_VERSION` in `.env` to pin a specific release instead of `latest`.
Releases are listed on the
[releases page](https://github.com/bse666/magicdeckcreator/releases).

`docker compose pull` updates the images, not `docker-compose.yml` itself. When
a release notes a change to the compose file, download it again (first command
under [Run with Docker Compose](#run-with-docker-compose)) before `up -d`.

### Database volume and PostgreSQL upgrades

The `db` service mounts the `db-data` volume at `/var/lib/postgresql`;
PostgreSQL 18 and later keep their data in a version folder below it
(`19/docker`). Compose files before 0.20.1 mounted it at
`/var/lib/postgresql/data`, which PostgreSQL 19 refuses to start with, so no
data can have been stored that way: download the current compose file and run
`docker compose up -d`; the existing volume is reused.

A later PostgreSQL major version (for example 19 to 20) cannot read the old
data folder. Back up first, then dump and restore:

```sh
docker compose exec -T db pg_dump -U mdc -Fc mdc > mdc.dump   # with the old version
docker compose down
# switch the db image to the new version in docker-compose.yml, then:
docker volume rm <project>_db-data   # only after checking mdc.dump exists
docker compose up -d db
docker compose exec -T db pg_restore -U mdc -d mdc --clean --if-exists < mdc.dump
docker compose up -d
```

## Claude assistant (optional)

Set `ANTHROPIC_API_KEY` in `.env` to enable three extra buttons:

- **Describe your idea**: Claude turns a free-text deck idea ("sneaky
  pirates that steal treasure") into tags for the theme finder.
- **Explain the game plan**: Claude writes how to play a built or saved deck,
  based on the rule-based analysis.
- **Let Claude pick and explain cards** (commander page and commander decks): Claude reads
  the commander, your themes, your deck and the rule-based candidates, then
  picks cards and explains why they fit. The app checks every name, legality
  and color identity before showing a pick.

Without a key nothing is sent anywhere and the rule-based features work as
before. Requests are billed to your Anthropic account; `ANTHROPIC_MODEL`
picks the model (default `claude-opus-5-5`) and
`ASSISTANT_REQUESTS_PER_HOUR` limits requests per client address. If Claude
declines a request, the API retries it on Anthropic's recommended fallback
model; if that fails too, the app keeps showing the rule-based results.
Only the idea text, the deck analysis, or the commander with its themes, deck
and candidate cards is sent, never game codes or names.

## MCP server for AI clients (optional)

Set `MCP_TOKEN` in `.env` to a long random string (for example
`openssl rand -hex 32`) to serve the
[Model Context Protocol](https://modelcontextprotocol.io) at
`https://your-host/mcp` (streamable HTTP). Every request needs the header
`Authorization: Bearer <MCP_TOKEN>`; without a token the endpoint is off.
Serve it over HTTPS only (for example behind a reverse proxy), since the
token travels with each request.

Tools: `search_cards`, `list_formats`, `list_themes`, `find_cards` (cards
for tags with their roles), `find_commanders`, `commander_tips` (what a
commander cares about and which cards fit), `build_deck` (also around a
commander and cards you name), `explain_synergies` (game plan for
any decklist), `export_deck` (Arena, MTGO, Cockatrice and other formats) and
`external_links` (links to EDHREC, MTGGoldfish, Scryfall and Commander
Spellbook for cards, a commander or a format; the server does not read those
sites, see [docs/EXTERNAL_DATA.md](docs/EXTERNAL_DATA.md)).

Claude Code:

```sh
claude mcp add --transport http magicdeckcreator https://your-host/mcp \
  --header "Authorization: Bearer $MCP_TOKEN"
```

Claude Desktop and other clients that start local servers, via
[mcp-remote](https://www.npmjs.com/package/mcp-remote), in the client's
MCP configuration file:

```json
{
  "mcpServers": {
    "magicdeckcreator": {
      "command": "npx",
      "args": ["mcp-remote", "https://your-host/mcp",
               "--header", "Authorization: Bearer ${MCP_TOKEN}"],
      "env": { "MCP_TOKEN": "your-token" }
    }
  }
}
```

Clients that support remote servers directly need the URL and the
`Authorization` header above.

## Development

Backend (Python 3.15, [uv](https://docs.astral.sh/uv/)):

```sh
cd backend
uv sync
export DATABASE_URL=postgresql+asyncpg://mdc:mdc@localhost:5432/mdc
uv run alembic upgrade head
uv run python -m app.cli import-cards   # or --file AtomicCards.json.gz
uv run fastapi dev app/main.py
TEST_DATABASE_URL=postgresql+asyncpg://mdc:mdc@localhost:5432/mdc_test uv run pytest
```

Frontend (Node 26 LTS, pnpm):

```sh
cd frontend
pnpm install
pnpm dev   # proxies /api to http://localhost:8000
pnpm test
# Browser checks with a mocked API: phone layout (390 px and 320 px) and
# form field contrast in light and dark mode:
pnpm build
pnpm exec playwright install chromium
pnpm test:e2e
```

## Releasing

1. Bump the version in `backend/pyproject.toml` and `frontend/package.json`.
2. Move the `Unreleased` entries in `CHANGELOG.md` to a new version section.
3. Merge to `main`, then either run the **Release** workflow manually
   (Actions → Release → Run workflow) or push a tag `vX.Y.Z`. The workflow
   builds and pushes `ghcr.io/bse666/magicdeckcreator` and creates the tag
   and GitHub release from the changelog.

## Security

See [SECURITY.md](SECURITY.md).

## Acknowledgements

This project is developed with the help of
[Claude Code](https://claude.com/claude-code) by Anthropic. Commits it
contributed to carry a `Co-Authored-By: Claude` trailer.

The mana symbols are built from the glyphs of the
[Mana font](https://mana.andrewgioia.com) by Andrew Gioia (SIL Open Font
License 1.1); card data comes from MTGJSON and card images from Scryfall.
See [NOTICE.md](NOTICE.md) for all notices.

## License

The code is licensed under the [MIT License](LICENSE). Card data, images
and other game content are not covered by it; see [NOTICE.md](NOTICE.md)
for data sources and notices.
