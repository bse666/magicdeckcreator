# External Data Sources

This page records which outside Magic data sources MagicDeckCreator may use,
and how. It is a reading of each source's published terms (checked on
2026-12-03), not legal advice. Check the terms again before building
anything on a source; they change.

## Decision

Popularity data from EDHREC and MTGGoldfish is **not** built into the app
(decided by the maintainer on 2026-12-03). The deck builder keeps using its
own data plus what Scryfall and MTGJSON provide (Scryfall already includes an
EDHREC popularity rank per card in its bulk data).

Instead, the MCP server gets **extension points** so that an AI client can
look such things up later, in ways each source allows. See
[MCP lookup tools](#mcp-lookup-tools) below.

## Sources

| Source | Official API or data license | Automated access | Recommendation |
| --- | --- | --- | --- |
| Scryfall | Yes, [API guidelines](https://scryfall.com/docs/api) | Allowed with User-Agent and rate limits | In use (see [NOTICE.md](../NOTICE.md)) |
| MTGJSON | Yes, open data | Allowed | In use |
| EDHREC | No | Not allowed | Links only |
| MTGGoldfish | No | Not allowed in practice | Links only |
| Commander Spellbook | Source code MIT, public REST API | API terms and data license not published | Possible later, after asking the maintainers |
| 17Lands | Public datasets page exists | Terms could not be read automatically | Check by hand before use |

### EDHREC

[Terms of Service](https://edhrec.com/terms) (effective 2024-08-06):

- Users may not "generate automated searches, requests, or queries to the
  Site", nor create an undue burden on its servers.
- Access is licensed "solely for your own personal, noncommercial use"; no
  part of the site may be copied, reproduced, distributed or republished
  without permission.
- Users may not access the site "to build a similar or competitive website".
- No public API or data license is offered. The `json.edhrec.com` endpoints
  used by its own front end are not a public API.

**Consequence:** no fetching, scraping or caching of EDHREC pages or JSON, not
from the server and not from an MCP tool running on the server. Linking to
EDHREC pages (for example a commander's page) is fine. Scryfall's
`edhrec_rank` field is Scryfall data and stays usable under Scryfall's terms.

### MTGGoldfish

[Terms of Use](https://www.mtggoldfish.com/policies/terms-of-use) (version
1.1; the site notes an update that may be newer):

- The site is "intended solely for personal, non-commercial use"; content
  may be downloaded "for your personal use only" and may not be reproduced,
  published, transmitted or distributed.
- Page footer: "All original content on this page is © MTGGoldfish, Inc. and
  may not be used or reproduced without consent."
- No public API or data license is offered. There is no explicit scraping
  clause, but redistribution through another service is not allowed.

**Consequence:** same as EDHREC. Link to metagame and deck pages, never fetch
or copy their content. Using their data would need written permission
(contact form on the site).

### Commander Spellbook

[About page](https://commanderspellbook.com/about):

- Website and backend source are open source under the MIT license; the
  backend exposes a public REST API and an npm client
  (`@space-cow-media/spellbook-client`). EDHREC uses it for its combo pages.
- It is itself Fan Content under the Wizards Fan Content Policy.
- The terms for the API (rate limits) and a license for the combo data are
  not published. The MIT license covers the code, not necessarily the data.

**Consequence:** the best candidate for a real lookup tool (combos for a card
or deck). Before building one, ask the maintainers (GitHub
`SpaceCowMedia/commander-spellbook-backend` or their Discord) whether an
open-source fan tool may query the API, at what rate, and how they want to be
credited. Until then: links only.

### 17Lands

17Lands publishes [public datasets](https://www.17lands.com/public_datasets)
and [usage guidelines](https://www.17lands.com/usage_guidelines) for draft
data. Both pages render only in a browser and could not be read
automatically, so the license and attribution terms are **unverified**.
Read them by hand before using the data (relevant for the booster draft bots,
not for constructed decks).

### Wizards of the Coast

Everything above sits under the
[Fan Content Policy](https://company.wizards.com/en/legal/fancontentpolicy):
the app must stay free (no paywall, no required email sign-up), carry the
disclaimer in [NOTICE.md](../NOTICE.md), not use Wizards logos, and not be
sold. Ads, sponsorships and donations would be allowed.

## MCP lookup tools

Extension points in the MCP server. Points 1 and 3 are built (0.21.0,
`backend/app/external/sources.py`); point 2 waits for permission.

1. **`external_links(card | commander | deck)`**: returns ready-made links to
   EDHREC, MTGGoldfish, Scryfall and Commander Spellbook for a card, a
   commander or the cards of a deck. The server only builds URLs and never
   requests these sites, so it stays within their terms. An AI client can
   show the links, or open them itself on behalf of its user (that is the
   user's own personal visit, under the client's and the user's
   responsibility).
2. **`find_combos(cards)`** (later, only after Commander Spellbook agrees):
   queries their API with a descriptive User-Agent, a low request rate and a
   short cache, and returns combos with a link and the credit line they ask
   for. Disabled unless configured.
3. **A provider interface** (`ExternalSource` with `name`, `links()` and an
   optional `lookup()`), so that new sources are added as a small module with
   a terms note here, and lookups that need permission stay switched off by
   default.

New attribution duties only come up when a lookup (point 2) is built; links
alone need none. Add the source to [NOTICE.md](../NOTICE.md) at that point.
