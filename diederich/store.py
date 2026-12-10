import asyncio
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from pathlib import Path
from typing import TypeVar

T = TypeVar("T")

SCHEMA = (
    """CREATE TABLE guild_settings (
        guild_id INTEGER PRIMARY KEY, progression INTEGER NOT NULL DEFAULT 0
    )""",
    """CREATE TABLE players (
        guild_id INTEGER NOT NULL, user_id INTEGER NOT NULL, xp INTEGER NOT NULL DEFAULT 0,
        played INTEGER NOT NULL DEFAULT 0, correct INTEGER NOT NULL DEFAULT 0,
        last_xp INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (guild_id, user_id)
    )""",
    """CREATE TABLE quotes (
        id INTEGER PRIMARY KEY AUTOINCREMENT, guild_id INTEGER NOT NULL,
        submitter INTEGER NOT NULL, speaker TEXT NOT NULL, body TEXT NOT NULL
    )""",
    "CREATE INDEX quotes_guild ON quotes (guild_id, id)",
    """CREATE TABLE command_totals (
        day TEXT NOT NULL, command TEXT NOT NULL, uses INTEGER NOT NULL DEFAULT 0,
        errors INTEGER NOT NULL DEFAULT 0, elapsed_ms INTEGER NOT NULL DEFAULT 0,
        games INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (day, command)
    )""",
    "CREATE TABLE starts (day TEXT PRIMARY KEY, total INTEGER NOT NULL)",
)


class ProgressionDisabled(ValueError):
    pass


class Store:
    def __init__(self, path: Path):
        self.path = path
        self.slots = asyncio.Semaphore(4)

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=5)
        connection.row_factory = sqlite3.Row
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def _run(self, operation: Callable[[sqlite3.Connection], T]) -> T:
        with self.connection() as connection:
            return operation(connection)

    async def run(self, operation: Callable[[sqlite3.Connection], T]) -> T:
        async with self.slots:
            return await asyncio.to_thread(self._run, operation)

    async def initialize(self) -> None:
        def migrate(db: sqlite3.Connection) -> None:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("BEGIN IMMEDIATE")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > 1:
                raise RuntimeError("Database schema requires a newer bot version.")
            if version == 0:
                for statement in SCHEMA:
                    db.execute(statement)
                db.execute("PRAGMA user_version=1")

        await self.run(migrate)

    def backup(self, destination: Path) -> None:
        with destination.open("xb"):
            pass
        try:
            with self.connection() as source:
                target = sqlite3.connect(destination)
                try:
                    source.backup(target)
                finally:
                    target.close()
        except BaseException:
            destination.unlink(missing_ok=True)
            raise

    async def add_quote(self, guild: int, user: int, speaker: str, body: str) -> int:
        return await self.run(
            lambda db: (
                db.execute(
                    "INSERT INTO quotes (guild_id, submitter, speaker, body) VALUES (?, ?, ?, ?)",
                    (guild, user, speaker, body),
                ).lastrowid
            )
        )

    async def find_quotes(self, guild: int, query: str) -> list[sqlite3.Row]:
        pattern = (
            "%" + query.replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"
        )
        return await self.run(
            lambda db: db.execute(
                """SELECT id, speaker, body FROM quotes
            WHERE guild_id=? AND (speaker LIKE ? ESCAPE '!' OR body LIKE ? ESCAPE '!')
            ORDER BY id DESC LIMIT 5""",
                (guild, pattern, pattern),
            ).fetchall()
        )

    async def random_quote(self, guild: int) -> sqlite3.Row | None:
        return await self.run(
            lambda db: db.execute(
                "SELECT id, speaker, body FROM quotes WHERE guild_id=? ORDER BY RANDOM() LIMIT 1",
                (guild,),
            ).fetchone()
        )

    async def remove_quote(
        self, guild: int, quote: int, user: int, manage: bool
    ) -> bool:
        return await self.run(
            lambda db: (
                db.execute(
                    "DELETE FROM quotes WHERE guild_id=? AND id=? AND (submitter=? OR ?)",
                    (guild, quote, user, manage),
                ).rowcount
                == 1
            )
        )

    async def set_progression(self, guild: int, enabled: bool) -> None:
        await self.run(
            lambda db: db.execute(
                """INSERT INTO guild_settings VALUES (?, ?) ON CONFLICT (guild_id)
            DO UPDATE SET progression=excluded.progression""",
                (guild, enabled),
            )
        )

    async def set_profile(self, guild: int, user: int, enabled: bool) -> None:
        def update(db: sqlite3.Connection) -> None:
            if enabled:
                db.execute("BEGIN IMMEDIATE")
                if not self._progression(db, guild):
                    raise ProgressionDisabled
                db.execute(
                    "INSERT OR IGNORE INTO players (guild_id, user_id) VALUES (?, ?)",
                    (guild, user),
                )
            else:
                db.execute(
                    "DELETE FROM players WHERE guild_id=? AND user_id=?", (guild, user)
                )

        await self.run(update)

    @staticmethod
    def _progression(db: sqlite3.Connection, guild: int) -> bool:
        row = db.execute(
            "SELECT progression FROM guild_settings WHERE guild_id=?", (guild,)
        ).fetchone()
        return bool(row and row[0])

    async def score(self, guild: int, user: int, correct: bool, now: int) -> int:
        def update(db: sqlite3.Connection) -> int:
            db.execute("BEGIN IMMEDIATE")
            if not self._progression(db, guild):
                return 0
            row = db.execute(
                "SELECT last_xp FROM players WHERE guild_id=? AND user_id=?",
                (guild, user),
            ).fetchone()
            if row is None:
                return 0
            xp = 10 if correct and now >= row["last_xp"] + 60 else 0
            db.execute(
                """UPDATE players SET played=played+1, correct=correct+?, xp=xp+?,
                last_xp=? WHERE guild_id=? AND user_id=?""",
                (correct, xp, now if xp else row["last_xp"], guild, user),
            )
            return xp

        return await self.run(update)

    async def standings(self, guild: int, user: int | None = None) -> list[sqlite3.Row]:
        def read(db: sqlite3.Connection) -> list[sqlite3.Row]:
            db.execute("BEGIN")
            if not self._progression(db, guild):
                raise ProgressionDisabled
            if user is not None:
                return db.execute(
                    "SELECT * FROM players WHERE guild_id=? AND user_id=?",
                    (guild, user),
                ).fetchall()
            return db.execute(
                """SELECT * FROM players WHERE guild_id=? AND xp>0
                ORDER BY xp DESC, correct DESC, user_id LIMIT 10""",
                (guild,),
            ).fetchall()

        return await self.run(read)

    async def record_start(self, day: date) -> None:
        await self.run(
            lambda db: db.execute(
                "INSERT INTO starts VALUES (?, 1) ON CONFLICT (day) DO UPDATE SET total=total+1",
                (day.isoformat(),),
            )
        )

    async def metric(
        self,
        command: str,
        *,
        error: bool = False,
        elapsed_ms: int = 0,
        game: bool = False,
    ) -> None:
        day = datetime.now(UTC).date().isoformat()
        await self.run(
            lambda db: db.execute(
                """INSERT INTO command_totals VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT (day, command) DO UPDATE SET uses=uses+excluded.uses,
            errors=errors+excluded.errors, elapsed_ms=elapsed_ms+excluded.elapsed_ms,
            games=games+excluded.games""",
                (day, command, not game, error, elapsed_ms, game),
            )
        )

    async def statistics(self, since: date) -> tuple[list[sqlite3.Row], int]:
        def read(db: sqlite3.Connection) -> tuple[list[sqlite3.Row], int]:
            db.execute("BEGIN")
            rows = db.execute(
                """SELECT command, SUM(uses) AS uses, SUM(errors) AS errors,
                SUM(elapsed_ms) AS elapsed_ms, SUM(games) AS games FROM command_totals
                WHERE day>=? GROUP BY command ORDER BY uses DESC, command""",
                (since.isoformat(),),
            ).fetchall()
            starts = db.execute(
                "SELECT COALESCE(SUM(total), 0) FROM starts WHERE day>=?",
                (since.isoformat(),),
            ).fetchone()[0]
            return rows, starts

        return await self.run(read)
