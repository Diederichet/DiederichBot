from datetime import UTC, datetime, timedelta
from time import monotonic
from typing import Literal

import discord
from discord.ext import commands

from diederich.client import uptime


class Admin(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(
        help="Enable or disable opt-in trivia progression for this server."
    )
    @discord.app_commands.default_permissions(manage_guild=True)
    @commands.guild_only()
    @commands.has_guild_permissions(manage_guild=True)
    async def progression(self, ctx: commands.Context, mode: Literal["on", "off"]):
        await ctx.defer(ephemeral=True)
        await self.bot.store.set_progression(ctx.guild.id, mode == "on")
        await ctx.send(
            "Progression enabled. Players can opt in with `>profile on`."
            if mode == "on"
            else "Progression paused. Players can still delete their profiles with `>profile off`.",
            ephemeral=True,
        )

    @commands.command(hidden=True)
    @commands.is_owner()
    @commands.dm_only()
    async def botstats(self, ctx: commands.Context):
        embed = discord.Embed(title="Bot health", color=discord.Color.blurple())
        embed.add_field(name="Uptime", value=uptime(monotonic() - self.bot.started))
        embed.add_field(name="Gateway", value=self.bot.gateway_latency)
        database = await self.bot.store.run(
            lambda db: db.execute("PRAGMA quick_check").fetchone()[0]
        )
        embed.add_field(
            name="Database", value="Healthy" if database == "ok" else "Check host logs"
        )
        embed.add_field(
            name="Extensions", value=", ".join(self.bot.extensions), inline=False
        )
        if self.bot.settings.analytics:
            since = datetime.now(UTC).date() - timedelta(days=29)
            rows, starts = await self.bot.store.statistics(since)
            uses = sum(row["uses"] for row in rows)
            errors = sum(row["errors"] for row in rows)
            games = sum(row["games"] for row in rows)
            latency = (
                round(sum(row["elapsed_ms"] for row in rows) / uses) if uses else 0
            )
            embed.add_field(
                name="Past 30 UTC days",
                value=(
                    f"{starts} process starts · {uses} commands · {errors} command errors\n"
                    f"{games} answered game rounds · {latency} ms average response"
                ),
                inline=False,
            )
            if rows:
                popular = "\n".join(
                    f"`{row['command']}` · {row['uses']}" for row in rows[:8]
                )
                embed.add_field(name="Most used", value=popular, inline=False)
        else:
            embed.add_field(name="Analytics", value="Disabled")
        await ctx.send(embed=embed)


async def setup(bot):
    await bot.add_cog(Admin(bot))
