"""Command line entry points.

- ``python -m app.cli import-cards [--force|--file PATH]``
- ``python -m app.cli import-scryfall [--force|--file PATH]``
- ``python -m app.cli import-jumpstart [--force]``
- ``python -m app.cli jumpstart [--product CODE] [--top N]``
- ``python -m app.cli import-sets``
- ``python -m app.cli draft-sim SET [--seats N]``
- ``python -m app.cli match-themes [--format F] [--colors WUBRG] KIND:VALUE ...``
- ``python -m app.cli build-deck --format F [--colors WUBRG] KIND:VALUE ...``
- ``python -m app.cli commander-tips NAME [--top N]``
"""

import argparse
import asyncio
import logging
from pathlib import Path

from app.builder.build import build_commander_decks, build_decks
from app.builder.commander import commander_tags
from app.cards.importer import load_file, run_import
from app.cards.scryfall import load_scryfall_file, run_scryfall_import
from app.config import get_settings
from app.db import get_engine, get_sessionmaker
from app.formats.rules import get_rules
from app.jumpstart.importer import run_jumpstart_import
from app.themes.catalog import load_themes
from app.themes.index import get_card_index
from app.themes.matching import Tag, TagKind, rank_cards


async def _import_cards(force: bool, file: Path | None) -> None:
    try:
        if file is not None:
            await load_file(get_sessionmaker(), file)
        else:
            await run_import(get_sessionmaker(), get_settings(), force=force)
    finally:
        await get_engine().dispose()


async def _import_scryfall(force: bool, file: Path | None) -> None:
    try:
        if file is not None:
            await load_scryfall_file(get_sessionmaker(), file, version=f"file:{file.name}")
        else:
            await run_scryfall_import(get_sessionmaker(), get_settings(), force=force)
    finally:
        await get_engine().dispose()


async def _import_jumpstart(force: bool) -> None:
    try:
        await run_jumpstart_import(get_sessionmaker(), get_settings(), force=force)
    finally:
        await get_engine().dispose()


async def _show_jumpstart(product: str | None, top: int) -> None:
    from sqlalchemy import select

    from app.jumpstart.models import JumpstartPack, JumpstartProduct
    from app.jumpstart.service import describe

    themes = {t.id: t for t in load_themes().themes}
    try:
        async with get_sessionmaker()() as session:
            for item in await session.scalars(select(JumpstartProduct)):
                print(f"{item.code}: {item.name} ({item.release_date})")
            query = select(JumpstartPack).order_by(JumpstartPack.product_code, JumpstartPack.name)
            if product:
                query = query.where(JumpstartPack.product_code == product)
            packs = list(await session.scalars(query))
            print(f"{len(packs)} packs")
            index = await get_card_index(session)
            for pack in packs[:top]:
                described = describe([pack], index, themes)
                total = sum(n for _, n in described.cards)
                unknown = [n for n, _ in described.cards if n not in index.by_name]
                print(
                    f"{pack.product_code} {pack.name!r} theme={pack.theme!r} colors={pack.colors}"
                    f" cards={total} tags={[f'{t.kind}:{t.value}' for t in described.tags]}"
                    f" archetype={described.overview.archetype} key={described.overview.key_cards}"
                    f" unknown={unknown}"
                )
    finally:
        await get_engine().dispose()


async def _import_sets() -> None:
    from app.draft.sets import import_set_list

    try:
        await import_set_list(get_sessionmaker(), get_settings())
    finally:
        await get_engine().dispose()


async def _draft_sim(code: str, seats: int) -> None:
    """Load a set's boosters and let bots draft it, printing packs and pools."""
    import random

    from app.draft import engine
    from app.draft.api import _lookup, _rarities
    from app.draft.booster import pack_names
    from app.draft.sets import ensure_set_data

    try:
        async with get_sessionmaker()() as session:
            draft_set = await ensure_set_data(session, get_settings(), code.upper())
            if draft_set is None or not draft_set.cards:
                raise SystemExit(f"Set {code!r} is not available")
            index = await get_card_index(session)
        rng = random.Random(1)
        rarities = _rarities(draft_set)
        print(
            f"{draft_set.code} {draft_set.name}: {len(draft_set.cards)} cards,"
            f" booster definition: {draft_set.booster is not None}"
        )
        for i in range(3):
            pack = pack_names(draft_set.booster, draft_set.cards, rng)
            print(
                f"pack {i + 1} ({len(pack)}): "
                + ", ".join(f"{n} [{rarities.get(n, '?')}]" for n in pack)
            )
        unknown = sorted({n for n in rarities if n not in index.by_name})
        print(f"{len(unknown)} set cards missing from the card table: {unknown[:10]}")
        seat_list = [{"name": f"Bot {i + 1}", "player_id": None, "bot": True} for i in range(seats)]
        rounds = [
            [pack_names(draft_set.booster, draft_set.cards, rng) for _ in seat_list]
            for _ in range(3)
        ]
        state = engine.new_state(seat_list, rounds)
        engine.run_bots(state, _lookup(index, rarities))
        print(f"finished: {engine.finished(state)}")
        for seat in state["seats"][:3]:
            colors = sorted(
                {
                    c
                    for n in seat["pool"]
                    if n in index.by_name
                    for c in index.by_name[n].color_identity
                }
            )
            print(
                f"{seat['name']}: {len(seat['pool'])} picks, colors {colors}: "
                + ", ".join(seat["pool"][:8])
            )
    finally:
        await get_engine().dispose()


def _parse_tag(raw: str) -> Tag:
    kind, _, value = raw.partition(":")
    if kind not in ("theme", "type", "keyword") or not value:
        raise argparse.ArgumentTypeError("expected theme:ID, type:NAME or keyword:NAME")
    tag_kind: TagKind = kind  # type: ignore[assignment]
    return Tag(tag_kind, value)


async def _match_themes(
    tags: list[Tag], format_id: str | None, colors: str | None, top: int
) -> None:
    themes = {t.id: t for t in load_themes().themes}
    try:
        async with get_sessionmaker()() as session:
            index = await get_card_index(session)
        allowed = set(colors.upper()) if colors else None
        cards = [
            c
            for c in index.cards
            if (format_id is None or c.legalities.get(format_id) in ("Legal", "Restricted"))
            and (allowed is None or set(c.color_identity) <= allowed)
        ]
        ranked = rank_cards(cards, tags, themes)
        print(f"{len(ranked)} matching cards for {', '.join(f'{t.kind}:{t.value}' for t in tags)}")
        for scored in ranked[:top]:
            why = "; ".join(f"{m.tag.value}={'/'.join(m.roles)}" for m in scored.matches)
            print(f"{scored.score:6.2f}  {scored.card.name}  [{why}]")
    finally:
        await get_engine().dispose()


async def _commander_tips(name: str, top: int) -> None:
    import time

    from app.builder.commander_api import TipsRequest, gather_tips

    try:
        async with get_sessionmaker()() as session:
            await get_card_index(session)
            started = time.perf_counter()
            data = await gather_tips(session, TipsRequest(commanders=[name], limit=top))
        print(f"{name} ({''.join(data.tips.colors)}), {time.perf_counter() - started:.2f} s")
        for tag in data.derived:
            print(f"  {tag.tag.kind}:{tag.tag.value} {'/'.join(tag.roles)} {tag.strength}")
        for group in data.tips.groups:
            label = f"{group.id}:{group.tag.value}" if group.tag else group.id
            print(f"  [{label}] " + ", ".join(t.card.name for t in group.tips))
    finally:
        await get_engine().dispose()


async def _build_deck(
    tags: list[Tag], format_id: str, colors: str | None, commander: str | None = None
) -> None:
    themes = {t.id: t for t in load_themes().themes}
    rules = get_rules(format_id)
    if rules is None:
        raise SystemExit(f"Unknown format {format_id!r}")
    try:
        async with get_sessionmaker()() as session:
            index = await get_card_index(session)
        wanted = list(colors.upper()) if colors else None
        if rules.commander:
            if commander and not tags:
                derived = commander_tags(index.by_name[commander], themes, index.subtype_counts)
                tags = [t.tag for t in derived]
            chosen, decks, leaders = build_commander_decks(
                tags, themes, index.cards, format_id, rules, wanted, commander_name=commander
            )
            print("Commanders:", ", ".join(c.name for c in leaders))
        else:
            chosen, decks = build_decks(tags, themes, index.cards, format_id, rules, wanted)
        print(f"Tags {', '.join(f'{t.kind}:{t.value}' for t in tags)} -> colors {''.join(chosen)}")
        for deck in decks:
            print(f"\n== {deck.archetype} ({deck.card_count} cards) ==")
            if deck.commander:
                print(f"Commander: {deck.commander.card.name}")
            for pick in sorted(deck.picks, key=lambda p: (p.card.mana_value, p.card.name)):
                fit = "theme" if pick.theme else ""
                roles = ",".join(sorted(pick.functions))
                print(f"{pick.quantity} {pick.card.name}  [{pick.card.mana_value:g}] {roles} {fit}")
            for name, quantity in deck.basics.items():
                print(f"{quantity} {name}")
    finally:
        await get_engine().dispose()


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    import_cards = commands.add_parser("import-cards", help="Import card data from MTGJSON")
    import_cards.add_argument("--force", action="store_true", help="Import even if up to date")
    import_cards.add_argument(
        "--file", type=Path, help="Import a local AtomicCards(.json|.json.gz)"
    )
    scryfall = commands.add_parser("import-scryfall", help="Import images and prices")
    scryfall.add_argument("--force", action="store_true", help="Import even if up to date")
    scryfall.add_argument("--file", type=Path, help="Import a local oracle-cards JSON file")
    jumpstart = commands.add_parser("import-jumpstart", help="Import Jumpstart pack lists")
    jumpstart.add_argument("--force", action="store_true", help="Reload all packs")
    show = commands.add_parser("jumpstart", help="Show imported Jumpstart packs")
    show.add_argument("--product", help="Only packs of this product code, e.g. JMP")
    show.add_argument("--top", type=int, default=20)
    commands.add_parser("import-sets", help="Import the list of draftable sets")
    sim = commands.add_parser("draft-sim", help="Open boosters of a set and let bots draft")
    sim.add_argument("set_code")
    sim.add_argument("--seats", type=int, default=8)
    match_themes = commands.add_parser("match-themes", help="Show the best cards for tags")
    match_themes.add_argument(
        "tags", nargs="+", type=_parse_tag, help="theme:ID, type:X, keyword:X"
    )
    match_themes.add_argument("--format", dest="format_id", help="Only cards legal in this format")
    match_themes.add_argument("--colors", help="Allowed colors, e.g. RG")
    match_themes.add_argument("--top", type=int, default=15)
    build_deck = commands.add_parser("build-deck", help="Build aggro, midrange, control decks")
    build_deck.add_argument("tags", nargs="*", type=_parse_tag, help="theme:ID, type:X, keyword:X")
    build_deck.add_argument("--format", dest="format_id", required=True)
    build_deck.add_argument("--colors", help="Colors, e.g. RG (default: chosen from the tags)")
    build_deck.add_argument("--commander", help="Commander format: build around this card")
    tips = commands.add_parser("commander-tips", help="Show cards that fit a commander")
    tips.add_argument("name")
    tips.add_argument("--top", type=int, default=8)
    args = parser.parse_args(argv)
    if args.command == "build-deck" and not args.tags and not args.commander:
        parser.error("build-deck needs tags or --commander")
    if args.command == "import-cards":
        asyncio.run(_import_cards(args.force, args.file))
    elif args.command == "import-scryfall":
        asyncio.run(_import_scryfall(args.force, args.file))
    elif args.command == "import-jumpstart":
        asyncio.run(_import_jumpstart(args.force))
    elif args.command == "jumpstart":
        asyncio.run(_show_jumpstart(args.product, args.top))
    elif args.command == "import-sets":
        asyncio.run(_import_sets())
    elif args.command == "draft-sim":
        asyncio.run(_draft_sim(args.set_code, args.seats))
    elif args.command == "match-themes":
        asyncio.run(_match_themes(args.tags, args.format_id, args.colors, args.top))
    elif args.command == "build-deck":
        asyncio.run(_build_deck(args.tags, args.format_id, args.colors, args.commander))
    elif args.command == "commander-tips":
        asyncio.run(_commander_tips(args.name, args.top))


if __name__ == "__main__":
    main()
