import random
from collections import OrderedDict
from time import time
from typing import Literal

import discord
from discord.ext import commands

from diederich.games import Category, Difficulty, Question, select_question
from diederich.store import ProgressionDisabled


class TriviaView(discord.ui.View):
    def __init__(self, user_id: int, question: Question):
        super().__init__(timeout=30)
        self.user_id = user_id
        self.answer: str | None = None
        choices = [question.answer, *question.distractors]
        random.shuffle(choices)
        for choice in choices:
            self.add_item(AnswerButton(choice))

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.user_id:
            return True
        await interaction.response.send_message(
            "Start your own trivia round to play.", ephemeral=True
        )
        return False


class AnswerButton(discord.ui.Button[TriviaView]):
    def __init__(self, choice: str):
        super().__init__(label=choice, style=discord.ButtonStyle.secondary)

    async def callback(self, interaction: discord.Interaction) -> None:
        if self.view.is_finished() or self.view.answer is not None:
            await interaction.response.send_message(
                "This round already ended.", ephemeral=True
            )
            return
        self.view.answer = self.label
        try:
            await interaction.response.defer()
        finally:
            self.view.stop()


class Trivia(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.previous: OrderedDict[int, Question] = OrderedDict()

    @commands.hybrid_command(
        help="Answer a timed question. Categories: science, geography, culture."
    )
    @commands.max_concurrency(1, commands.BucketType.user)
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def trivia(
        self,
        ctx: commands.Context,
        category: Category = "any",
        difficulty: Difficulty = "any",
    ):
        user = ctx.author.id
        question = select_question(category, difficulty, self.previous.get(user))
        self.previous[user] = question
        self.previous.move_to_end(user)
        if len(self.previous) > 512:
            self.previous.popitem(last=False)
        embed = discord.Embed(
            title="Trivia", description=question.prompt, color=discord.Color.blurple()
        )
        embed.set_footer(
            text=f"{question.category.title()} · {question.difficulty.title()} · 30 seconds"
        )
        view = TriviaView(user, question)
        message = await ctx.send(embed=embed, view=view)
        expired = await view.wait()
        correct = not expired and view.answer == question.answer
        if expired:
            result = f"Time’s up. The answer was **{question.answer}**."
        elif correct:
            result = f"Correct! **{question.answer}**"
        else:
            result = f"The answer was **{question.answer}**."
        try:
            if not expired and ctx.guild:
                xp = await self.bot.store.score(
                    ctx.guild.id, user, correct, int(time())
                )
                if xp:
                    result += f" · +{xp} XP"
        finally:
            embed.set_footer(text=None)
            embed.add_field(name="Result", value=result, inline=False)
            try:
                await message.edit(embed=embed, view=None)
            except discord.NotFound:
                pass
        if not expired:
            await self.bot.metric("trivia", game=True)

    @commands.hybrid_command(help="Show the server’s top ten opt-in trivia players.")
    @commands.guild_only()
    async def leaderboard(self, ctx: commands.Context):
        await ctx.defer()
        try:
            rows = await self.bot.store.standings(ctx.guild.id)
        except ProgressionDisabled:
            await ctx.send("This server has progression disabled.")
            return
        lines = [
            f"{rank}. <@{row['user_id']}> · {row['xp']} XP"
            for rank, row in enumerate(rows, 1)
        ]
        await ctx.send(
            embed=discord.Embed(
                title="Trivia leaderboard",
                description=(
                    "\n".join(lines) or "Earn XP after opting in with `>profile on`."
                ),
            )
        )

    @commands.hybrid_command(
        help="Show your trivia stats, opt in, or delete them with off."
    )
    @commands.guild_only()
    async def profile(
        self, ctx: commands.Context, mode: Literal["show", "on", "off"] = "show"
    ):
        await ctx.defer(ephemeral=True)
        guild, user = ctx.guild.id, ctx.author.id
        try:
            if mode != "show":
                await self.bot.store.set_profile(guild, user, mode == "on")
                await ctx.send(
                    "Trivia progression enabled for you."
                    if mode == "on"
                    else "Your server trivia profile has been removed.",
                    ephemeral=True,
                )
                return
            rows = await self.bot.store.standings(guild, user)
        except ProgressionDisabled:
            await ctx.send("This server has progression disabled.", ephemeral=True)
            return
        if not rows:
            await ctx.send(
                "Opt in with `>profile on` to save your results and join the leaderboard.",
                ephemeral=True,
            )
            return
        row = rows[0]
        await ctx.send(
            f"Level **{1 + row['xp'] // 100}** · {row['xp']} XP · "
            f"{row['correct']} correct out of {row['played']}",
            ephemeral=True,
        )


async def setup(bot):
    await bot.add_cog(Trivia(bot))
