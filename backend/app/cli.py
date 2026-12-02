"""Command line entry points: ``python -m app.cli import-cards [--force|--file PATH]``."""

import argparse
import asyncio
import logging
from pathlib import Path

from app.cards.importer import load_file, run_import
from app.config import get_settings
from app.db import get_engine, get_sessionmaker


async def _import_cards(force: bool, file: Path | None) -> None:
    try:
        if file is not None:
            await load_file(get_sessionmaker(), file)
        else:
            await run_import(get_sessionmaker(), get_settings(), force=force)
    finally:
        await get_engine().dispose()


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    import_cards = commands.add_parser("import-cards", help="Import card data from MTGJSON")
    import_cards.add_argument("--force", action="store_true", help="Import even if up to date")
    import_cards.add_argument(
        "--file", type=Path, help="Import a local AtomicCards(.json|.json.gz)"
    )
    args = parser.parse_args(argv)
    if args.command == "import-cards":
        asyncio.run(_import_cards(args.force, args.file))


if __name__ == "__main__":
    main()
