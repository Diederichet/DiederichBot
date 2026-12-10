import asyncio
import sqlite3
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path

from diederich.store import ProgressionDisabled, Store


class StoreTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store = Store(Path(directory.name) / "test.sqlite3")
        await self.store.initialize()

    async def test_reopen_current_schema_and_reject_future_schema(self):
        await self.store.add_quote(1, 10, "Ada", "Test quote")
        reopened = Store(self.store.path)
        await reopened.initialize()
        self.assertEqual((await reopened.random_quote(1))["body"], "Test quote")
        await reopened.run(lambda db: db.execute("PRAGMA user_version=99"))
        with self.assertRaisesRegex(RuntimeError, "newer"):
            await reopened.initialize()
        self.assertEqual((await reopened.random_quote(1))["speaker"], "Ada")

    async def test_migration_rolls_back_if_existing_schema_conflicts(self):
        store = Store(self.store.path.with_name("unversioned.sqlite3"))
        await store.run(lambda db: db.execute("CREATE TABLE quotes (original TEXT)"))
        with self.assertRaises(sqlite3.OperationalError):
            await store.initialize()
        version, tables = await store.run(
            lambda db: (
                db.execute("PRAGMA user_version").fetchone()[0],
                db.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall(),
            )
        )
        self.assertEqual(version, 0)
        self.assertEqual([row[0] for row in tables], ["quotes"])

    async def test_quotes_are_scoped_and_search_is_literal(self):
        first = await self.store.add_quote(1, 10, "Ada", "50% done")
        await self.store.add_quote(1, 10, "Bob", "500 done")
        await self.store.add_quote(2, 10, "Ada", "50% sure")
        self.assertEqual(
            [row["id"] for row in await self.store.find_quotes(1, "%")], [first]
        )
        self.assertFalse(await self.store.remove_quote(2, first, 10, True))
        self.assertFalse(await self.store.remove_quote(1, first, 11, False))
        self.assertTrue(await self.store.remove_quote(1, first, 11, True))
        self.assertEqual(await self.store.find_quotes(1, "Ada"), [])

    async def test_progression_requires_two_opt_ins_and_xp_updates_atomically(self):
        with self.assertRaises(ProgressionDisabled):
            await self.store.set_profile(1, 10, True)
        await self.store.set_progression(1, True)
        self.assertEqual(await self.store.score(1, 10, True, 1000), 0)
        await self.store.set_profile(1, 10, True)
        totals = await asyncio.gather(
            *(self.store.score(1, 10, True, 1000) for _ in range(8))
        )
        self.assertEqual(sum(totals), 10)
        self.assertEqual(await self.store.score(1, 10, False, 1060), 0)
        self.assertEqual(await self.store.score(1, 10, True, 1060), 10)
        row = (await self.store.standings(1, 10))[0]
        self.assertEqual((row["played"], row["correct"], row["xp"]), (10, 9, 20))
        await self.store.set_progression(1, False)
        self.assertEqual(await self.store.score(1, 10, True, 1120), 0)
        await self.store.set_profile(1, 10, False)
        await self.store.set_progression(1, True)
        self.assertEqual(await self.store.standings(1, 10), [])

    async def test_backup_and_aggregate_metrics(self):
        today = datetime.now(UTC).date()
        await self.store.record_start(today)
        await self.store.record_start(today)
        await self.store.metric("trivia", elapsed_ms=120)
        await self.store.metric("trivia", error=True, elapsed_ms=80)
        await self.store.metric("trivia", game=True)
        destination = self.store.path.with_name("backup.sqlite3")
        await asyncio.to_thread(self.store.backup, destination)
        with self.assertRaises(FileExistsError):
            self.store.backup(destination)
        rows, starts = await Store(destination).statistics(today)
        self.assertEqual(starts, 2)
        self.assertEqual(tuple(rows[0]), ("trivia", 2, 1, 200, 1))
