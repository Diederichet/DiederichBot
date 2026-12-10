import asyncio
import unittest
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
import discord
from discord.ext.commands.view import StringView

from bot import run_until_stopped
from diederich.client import Bot, Context
from diederich.config import Settings
from diederich.games import QUESTIONS
from functions.fun import LOCAL_FACTS
from functions.trivia import TriviaView


class BotTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        web = await self.enterAsyncContext(aiohttp.ClientSession())
        self.store = MagicMock()
        self.bot = await self.enterAsyncContext(
            Bot(Settings("test", None, False, False), self.store, web)
        )
        await self.bot.setup_hook()
        self.bot._connection.user = SimpleNamespace(id=999)

    async def prefix(self, content, *, guild=None):
        message = MagicMock(spec=discord.Message)
        message._state = self.bot._connection
        message.author = SimpleNamespace(id=10)
        message.guild = guild
        message.content = content
        message.created_at = datetime.now(UTC)
        message.edited_at = None
        message.attachments = []
        ctx = await self.bot.get_context(message)
        ctx.send = AsyncMock()
        await self.bot.invoke(ctx)
        await asyncio.sleep(0)
        return ctx

    async def test_old_commands_and_slash_registration(self):
        legacy = {
            "ping",
            "join",
            "balls",
            "eightball",
            "fact",
            "age",
            "bbquote",
            "tarot",
            "tarot random",
            "tarot question",
        }
        self.assertTrue(
            legacy <= {command.qualified_name for command in self.bot.walk_commands()}
        )
        payload = {
            command.name: command.to_dict(self.bot.tree)
            for command in self.bot.tree.get_commands()
        }
        self.assertEqual(
            {option["name"] for option in payload["quote"]["options"]},
            {"add", "random", "search", "remove"},
        )
        self.assertEqual(
            {option["name"] for option in payload["trivia"]["options"]},
            {"category", "difficulty"},
        )
        self.assertNotIn("botstats", payload)
        self.assertEqual(payload["progression"]["default_member_permissions"], 32)

    async def test_legacy_commands_run_through_prefix_dispatch(self):
        ping = await self.prefix(">ping")
        self.assertTrue(ping.send.await_args.args[0].startswith("pong"))
        quote = await self.prefix(">bbquote")
        self.assertIn("—", quote.send.await_args.args[0])
        draw = await self.prefix(">tarot random")
        self.assertIsInstance(draw.send.await_args.kwargs["embed"], discord.Embed)
        eightball = await self.prefix(">eightball Is this a test?")
        self.assertTrue(eightball.send.await_args.args[0])

    async def test_slash_dice_runs_through_command_tree(self):
        interaction = discord.Interaction(
            state=self.bot._connection,
            data={
                "id": str(discord.utils.time_snowflake(datetime.now(UTC))),
                "application_id": "999",
                "type": 2,
                "version": 1,
                "token": "test-interaction",
                "attachment_size_limit": 10_000_000,
                "channel": {"type": 1, "id": "11"},
                "user": {
                    "id": "10",
                    "username": "Tester",
                    "discriminator": "0",
                    "avatar": None,
                },
                "data": {
                    "id": "12",
                    "type": 1,
                    "name": "dice",
                    "options": [{"name": "notation", "type": 3, "value": "d20+4"}],
                },
            },
        )
        with patch.object(Context, "send", new_callable=AsyncMock) as send:
            await self.bot.tree._call(interaction)
        self.assertFalse(interaction.command_failed)
        self.assertIn("(+4)", send.await_args.args[0])

    async def test_fact_falls_back_when_provider_is_unreachable(self):
        with patch.object(
            self.bot.web, "get", side_effect=aiohttp.ClientConnectionError
        ):
            ctx = await self.prefix(">fact")
        self.assertIn(ctx.send.await_args.args[0], LOCAL_FACTS)

    async def test_bad_dice_and_missing_argument_are_explained(self):
        dice = await self.prefix(">dice 999d2")
        self.assertIn("dice notation", dice.send.await_args.args[0])
        age = await self.prefix(">age")
        self.assertIn(">age", age.send.await_args.args[0])

    async def test_prefix_quote_remove_converts_id_and_checks_permission(self):
        self.store.remove_quote = AsyncMock(return_value=True)
        quote = self.bot.get_command("quote remove")
        view = StringView("123")
        context = MagicMock(spec=Context)
        context.view = view
        context.current_argument = "123"
        result = await quote.transform(context, quote.params["quote_id"], ())
        self.assertEqual(result, 123)
        guild = SimpleNamespace(id=1)
        author = SimpleNamespace(
            id=2, guild_permissions=SimpleNamespace(manage_guild=False)
        )
        ctx = SimpleNamespace(
            guild=guild, author=author, defer=AsyncMock(), send=AsyncMock()
        )
        await quote.callback(quote.cog, ctx, result)
        self.store.remove_quote.assert_awaited_once_with(1, 123, 2, False)

    async def test_help_select_is_private_to_requester_and_disables(self):
        ctx = await self.prefix(">help")
        view = ctx.send.await_args.kwargs["view"]
        view.message = SimpleNamespace(edit=AsyncMock())
        stranger = SimpleNamespace(
            user=SimpleNamespace(id=11),
            response=SimpleNamespace(send_message=AsyncMock()),
        )
        self.assertFalse(await view.interaction_check(stranger))
        await view.on_timeout()
        self.assertTrue(view.menu.disabled)
        view.message.edit.assert_awaited_once()
        view.stop()

    async def test_help_keeps_per_command_lookup(self):
        ctx = await self.prefix(">help tarot question")
        embed = ctx.send.await_args.kwargs["embed"]
        self.assertIn(">tarot question", embed.title)

    async def test_trivia_clicks_only_score_once(self):
        view = TriviaView(10, QUESTIONS[0])
        response = SimpleNamespace(defer=AsyncMock(), send_message=AsyncMock())
        player = SimpleNamespace(user=SimpleNamespace(id=10), response=response)
        stranger = SimpleNamespace(user=SimpleNamespace(id=11), response=response)
        self.assertFalse(await view.interaction_check(stranger))
        self.assertTrue(await view.interaction_check(player))
        await view.children[0].callback(player)
        await view.children[1].callback(player)
        self.assertEqual(view.answer, view.children[0].label)
        response.defer.assert_awaited_once()
        self.assertFalse(await view.wait())

    async def test_gateway_task_is_cancelled_when_signalled(self):
        stop = asyncio.Event()
        entered = asyncio.Event()
        stopped = asyncio.Event()

        async def start(token, *, reconnect):
            self.assertTrue(reconnect)
            entered.set()
            try:
                await asyncio.Future()
            finally:
                stopped.set()

        task = asyncio.create_task(
            run_until_stopped(SimpleNamespace(start=start), "", stop)
        )
        await asyncio.wait_for(entered.wait(), 2)
        stop.set()
        await asyncio.wait_for(task, 2)
        self.assertTrue(stopped.is_set())

    async def test_gateway_failures_propagate(self):
        failure = AsyncMock(side_effect=OSError("network failure"))
        with self.assertRaises(OSError):
            await run_until_stopped(SimpleNamespace(start=failure), "", asyncio.Event())

    async def test_config_error_messages_omit_secrets(self):
        with patch.dict(
            "os.environ", {"DISCORD_TOKEN": "secret", "DISCORD_GUILD_ID": "bad"}
        ):
            with self.assertRaisesRegex(ValueError, "DISCORD_GUILD_ID") as error:
                Settings.load()
        self.assertNotIn("secret", str(error.exception))
