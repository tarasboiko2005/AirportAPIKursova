import argparse
import asyncio

from airport.infrastructure.api_keys import SqlApiClientRepository
from airport.infrastructure.db.base import engine, session_factory
from airport.seed import seed


async def create_key(name: str, rate_limit_per_minute: int | None = None) -> None:
    async with session_factory() as session:
        client, key = await SqlApiClientRepository(session).create(name, rate_limit_per_minute)
    await engine.dispose()

    print(f"API key created for '{client.name}' (id={client.id}).")
    if client.rate_limit_per_minute is None:
        print("Rate limit: the global default (RATE_LIMIT_PER_MINUTE).")
    else:
        print(f"Rate limit: {client.rate_limit_per_minute} requests per minute.")
    print(f"Key: {key}")
    # The database keeps only the hash, so a lost key cannot be recovered, only replaced.
    print("Save it now: it is shown only once.")


async def seed_database() -> None:
    async with session_factory() as session:
        report = await seed(session)
    await engine.dispose()

    for name, result in report.items():
        print(f"{name:10} created {result.created:4}, already present {result.skipped:4}")


def positive_int(text: str) -> int:
    """argparse type: a whole number of at least 1, so 0 and negative limits are refused."""
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a whole number") from None
    if value < 1:
        raise argparse.ArgumentTypeError("must be at least 1 request per minute")
    return value


def main() -> None:
    parser = argparse.ArgumentParser(prog="airport.cli", description="Airport API admin commands")
    subparsers = parser.add_subparsers(dest="command", required=True)

    create_parser = subparsers.add_parser("create-key", help="Create a new API key")
    create_parser.add_argument("name", help="Client name, e.g. 'web-frontend'")
    create_parser.add_argument(
        "--rate-limit",
        type=positive_int,
        default=None,
        metavar="N",
        help="Requests per minute for this key (default: the global RATE_LIMIT_PER_MINUTE)",
    )

    subparsers.add_parser("seed", help="Fill the database with sample data (safe to repeat)")

    args = parser.parse_args()
    if args.command == "create-key":
        asyncio.run(create_key(args.name, args.rate_limit))
    elif args.command == "seed":
        asyncio.run(seed_database())


if __name__ == "__main__":
    main()
