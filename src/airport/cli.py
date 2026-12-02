import argparse
import asyncio

from airport.infrastructure.api_keys import create_api_key
from airport.infrastructure.db.base import engine, session_factory


async def create_key(name: str) -> None:
    async with session_factory() as session:
        record, key = await create_api_key(session, name)
    await engine.dispose()

    print(f"API key created for '{record.name}' (id={record.id}).")
    print(f"Key: {key}")
    # The database keeps only the hash, so a lost key cannot be recovered, only replaced.
    print("Save it now: it is shown only once.")


def main() -> None:
    parser = argparse.ArgumentParser(prog="airport.cli", description="Airport API admin commands")
    subparsers = parser.add_subparsers(dest="command", required=True)

    create_parser = subparsers.add_parser("create-key", help="Create a new API key")
    create_parser.add_argument("name", help="Client name, e.g. 'web-frontend'")

    args = parser.parse_args()
    if args.command == "create-key":
        asyncio.run(create_key(args.name))


if __name__ == "__main__":
    main()
