import logging
import math
from datetime import UTC, datetime
from time import monotonic

import aiohttp
import discord
from discord.ext import commands

from .config import Settings
from .store import Store

LOG = logging.getLogger(__name__)
EXTENSIONS = (
    "functions.fun",
    "functions.tarot",
    "functions.utility",
    "functions.trivia",
    "functions.quotes",
    "functions.admin",
)


def uptime(seconds: float) -> str:
    hours, remainder = divmod(int(seconds), 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours}h {minutes}m {seconds}s"


class Context(commands.Context):
    first_response_at: float | None = None

    async def send(self, *args, **kwargs):
        message = await super().send(*args, **kwargs)
        if self.first_response_at is None:
            self.first_response_at = monotonic()
        return message


class Bot(commands.Bot):
    def __init__(self, settings: Settings, store: Store, http: aiohttp.ClientSession):
        intents = discord.Intents.default()
        intents.message_content = True
        super().__init__(
            command_prefix=">",
            intents=intents,
            help_command=None,
            allowed_mentions=discord.AllowedMentions.none(),
        )
        self.settings = settings
        self.store = store
        self.web = http
        self.started = monotonic()
        self.tree.on_error = self.on_app_error

    @property
    def gateway_latency(self) -> str:
        return (
            f"{self.latency * 1000:.0f} ms"
            if math.isfinite(self.latency)
            else "Unavailable"
        )

    async def setup_hook(self) -> None:
        for extension in EXTENSIONS:
            await self.load_extension(extension)
        LOG.info("Loaded %d extensions", len(self.extensions))
        if self.settings.sync_slash:
            guild = None
            if self.settings.guild_id:
                guild = discord.Object(id=self.settings.guild_id)
                self.tree.copy_global_to(guild=guild)
            try:
                synced = await self.tree.sync(guild=guild)
            except (discord.Forbidden, discord.NotFound):
                LOG.warning(
                    "Slash command sync denied. Check the configured server and installation."
                )
            else:
                LOG.info("Synced %d application commands", len(synced))

    async def get_context(self, origin, /, *, cls=Context):
        ctx = await super().get_context(origin, cls=cls)
        ctx.started_at = monotonic()
        return ctx

    async def on_ready(self) -> None:
        LOG.info("Discord gateway ready (%d servers)", len(self.guilds))

    async def on_resumed(self) -> None:
        LOG.info("Discord gateway session resumed")

    async def metric(self, name: str, **values) -> None:
        if self.settings.analytics:
            try:
                await self.store.metric(name, **values)
            except Exception:
                LOG.exception("Could not write command metrics")

    async def on_command_completion(self, ctx: commands.Context) -> None:
        await self.record_command(ctx)

    async def record_command(
        self, ctx: commands.Context, *, error: bool = False
    ) -> None:
        if ctx.command:
            elapsed = round(
                ((ctx.first_response_at or monotonic()) - ctx.started_at) * 1000
            )
            await self.metric(
                ctx.command.qualified_name, error=error, elapsed_ms=elapsed
            )

    async def on_command_error(
        self, ctx: commands.Context, error: commands.CommandError
    ) -> None:
        if isinstance(error, (commands.CommandNotFound, commands.NotOwner)):
            return
        error = getattr(error, "original", error)
        if isinstance(error, commands.CommandOnCooldown):
            message = f"Try again in {math.ceil(error.retry_after)} seconds."
        elif isinstance(error, commands.MaxConcurrencyReached):
            message = "Finish your current round before starting another."
        elif isinstance(error, commands.UserInputError):
            command = ctx.command
            usage = (
                f">{command.qualified_name} {command.signature}".rstrip()
                if command
                else ">help"
            )
            message = f"Check the arguments. Usage: `{usage}`."
        elif isinstance(error, commands.NoPrivateMessage):
            message = "Use this command in a server."
        elif isinstance(error, commands.PrivateMessageOnly):
            message = "Use this command in a direct message to the bot."
        elif isinstance(
            error, (commands.CheckFailure, discord.app_commands.CheckFailure)
        ):
            message = "You need additional permissions to use that command."
        elif isinstance(error, discord.Forbidden):
            message = "I need additional Discord permissions to do that."
        else:
            LOG.error("Command %s failed", ctx.command, exc_info=error)
            message = "That command failed. Try again later."
        try:
            await ctx.send(message, ephemeral=ctx.interaction is not None)
        except discord.HTTPException:
            LOG.warning("Could not send a command error response")
        await self.record_command(ctx, error=True)

    async def on_app_error(self, interaction, error) -> None:
        name = getattr(interaction.command, "qualified_name", "unknown")
        LOG.warning("Application command %s failed (%s)", name, type(error).__name__)
        try:
            target = (
                interaction.followup.send
                if interaction.response.is_done()
                else interaction.response.send_message
            )
            await target(
                "That command could not run. Try again or try its prefix version.",
                ephemeral=True,
            )
        except discord.HTTPException:
            LOG.warning("Could not send an application command error response")
        elapsed = (datetime.now(UTC) - interaction.created_at).total_seconds()
        await self.metric(name, error=True, elapsed_ms=max(0, round(elapsed * 1000)))
