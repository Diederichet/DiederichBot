import json
import random

import discord
from discord.ext import commands

from diederich.config import ROOT


class Tarot(commands.Cog):
    def __init__(self):
        self.deck = json.loads(
            (ROOT / "data" / "tarot.json").read_text(encoding="utf-8")
        )

    async def draw(self, ctx: commands.Context, question: str | None = None):
        card = random.choice(self.deck)
        embed = discord.Embed(
            title=card["name"],
            description=card["upright"],
            color=discord.Color.dark_purple(),
        )
        if question:
            embed.add_field(name="Your question", value=question[:1024], inline=False)
        await ctx.send(embed=embed)

    @commands.group(invoke_without_command=True, help="Draw a tarot card.")
    async def tarot(self, ctx: commands.Context):
        await ctx.send("Use `>tarot random` or `>tarot question <your question>`.")

    @tarot.command(help="Draw a random card.")
    async def random(self, ctx: commands.Context):
        await self.draw(ctx)

    @tarot.command(help="Draw a card for your question.")
    async def question(self, ctx: commands.Context, *, question: str):
        await self.draw(ctx, question)


async def setup(bot):
    await bot.add_cog(Tarot())
