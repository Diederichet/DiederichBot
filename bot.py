import argparse
import asyncio
import logging
import sys
from datetime import UTC, datetime
from pathlib import Path

import aiohttp
import discord

from deploy.runtime import (
    AlreadyRunning,
    instance_lock,
    keep_windows_awake,
    shutdown_signals,
)
from diederich.client import Bot
from diederich.config import RUNTIME, ConfigurationError, Settings
from diederich.logging_setup import configure_logging
from diederich.store import Store

LOG = logging.getLogger("diederich")
EXIT_CONFIG = 78
EXIT_ALREADY_RUNNING = 73


async def run_until_stopped(client, token: str, stop: asyncio.Event) -> None:
    connection = asyncio.create_task(client.start(token, reconnect=True))
    shutdown = asyncio.create_task(stop.wait())
    try:
        done, _ = await asyncio.wait(
            (connection, shutdown), return_when=asyncio.FIRST_COMPLETED
        )
        if connection in done:
            await connection
            raise RuntimeError("Discord connection exited unexpectedly.")
    finally:
        for task in (connection, shutdown):
            if not task.done():
                task.cancel()
        await asyncio.gather(connection, shutdown, return_exceptions=True)


async def run_bot(settings: Settings, store: Store, supervised: bool) -> None:
    stop = asyncio.Event()
    with shutdown_signals(stop, supervisor_pipe=sys.stdin if supervised else None):
        await store.initialize()
        if settings.analytics:
            await store.record_start(datetime.now(UTC).date())
        if stop.is_set():
            return
        timeout = aiohttp.ClientTimeout(total=7)
        async with (
            aiohttp.ClientSession(timeout=timeout) as web,
            Bot(settings, store, web) as bot,
        ):
            await run_until_stopped(bot, settings.token, stop)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run or back up DiederichBot.")
    parser.add_argument("--backup", type=Path, metavar="DESTINATION")
    parser.add_argument("--supervised", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    store = Store(RUNTIME / "bot.sqlite3")
    if args.backup:
        if not store.path.is_file():
            parser.error("No bot database exists yet.")
        store.backup(args.backup)
        print(f"Backup written to {args.backup}")
        return 0

    RUNTIME.mkdir(parents=True, exist_ok=True)
    try:
        with instance_lock(RUNTIME / "bot.lock"):
            try:
                settings = Settings.load()
            except ConfigurationError as error:
                configure_logging(
                    RUNTIME / "logs" / "bot.log", console=not args.supervised
                )
                LOG.error("%s", error)
                return EXIT_CONFIG
            configure_logging(
                RUNTIME / "logs" / "bot.log",
                settings.token,
                console=not args.supervised,
            )
            try:
                with keep_windows_awake():
                    LOG.info("Starting DiederichBot")
                    asyncio.run(run_bot(settings, store, args.supervised))
            except (discord.LoginFailure, discord.PrivilegedIntentsRequired):
                LOG.error(
                    "Discord rejected the login or Message Content Intent. Check bot settings."
                )
                return EXIT_CONFIG
            except Exception:
                LOG.exception("Bot stopped unexpectedly")
                return 1
            LOG.info("Bot stopped gracefully")
            return 0
    except AlreadyRunning:
        print("DiederichBot is already running in this installation.", file=sys.stderr)
        return EXIT_ALREADY_RUNNING


if __name__ == "__main__":
    raise SystemExit(main())
