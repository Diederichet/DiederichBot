import random
from time import monotonic

import discord
from discord.ext import commands

from diederich.client import uptime
from diederich.games import roll_dice

CATEGORIES = {
    "Entertainment": ("Fun", "Tarot"),
    "Trivia and progression": ("Trivia",),
    "Server quotes": ("Quotes",),
    "Utilities": ("Utility",),
    "Server settings": ("Admin",),
}


class HelpView(discord.ui.View):
    def __init__(self, user: int, pages: dict[str, discord.Embed]):
        super().__init__(timeout=90)
        self.user = user
        self.pages = pages
        self.message: discord.Message | None = None
        self.menu = discord.ui.Select(
            placeholder="Choose a command category",
            options=[discord.SelectOption(label=name) for name in pages],
        )
        self.menu.callback = self.select
        self.add_item(self.menu)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.user:
            return True
        await interaction.response.send_message(
            "Open your own help menu with `/help` or `>help`.", ephemeral=True
        )
        return False

    async def select(self, interaction: discord.Interaction) -> None:
        await interaction.response.edit_message(
            embed=self.pages[self.menu.values[0]], view=self
        )

    async def on_timeout(self) -> None:
        if self.message:
            self.menu.disabled = True
            self.menu.placeholder = "Run help to open a new menu"
            try:
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass


class Utility(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(help="Browse commands and usage by category.")
    async def help(self, ctx: commands.Context, *, topic: str = ""):
        topic = " ".join(topic.strip().lstrip(">/").casefold().split())
        pages = {}
        for category, cogs in CATEGORIES.items():
            if category == "Server settings" and (
                ctx.guild is None or not ctx.author.guild_permissions.manage_guild
            ):
                continue
            embed = discord.Embed(title=category, color=discord.Color.blurple())
            commands_in_category = (
                command
                for command in self.bot.walk_commands()
                if command.cog_name in cogs and not command.hidden
            )
            for command in sorted(
                commands_in_category, key=lambda item: item.qualified_name
            ):
                usage = f">{command.qualified_name} {command.signature}".rstrip()
                if command.qualified_name == "quote":
                    usage += " · /quote random"
                elif getattr(command, "app_command", None) is not None:
                    usage += f" · /{command.qualified_name}"
                if topic == command.qualified_name:
                    await ctx.send(
                        embed=discord.Embed(
                            title=usage,
                            description=command.help,
                            color=discord.Color.blurple(),
                        )
                    )
                    return
                embed.add_field(name=usage, value=command.help or " ", inline=False)
            if topic in {category.casefold(), *(cog.casefold() for cog in cogs)}:
                await ctx.send(embed=embed)
                return
            pages[category] = embed
        if topic:
            await ctx.send(
                "No matching command or category. Run `>help` to browse.",
                ephemeral=True,
            )
            return
        home = discord.Embed(
            title="DiederichBot help",
            color=discord.Color.blurple(),
            description="Choose a category to see commands and their arguments.\n"
            "Try `>dice 2d6+3`, `/trivia`, or `>bbquote quiz`.",
        )
        view = HelpView(ctx.author.id, pages)
        view.message = await ctx.send(embed=home, view=view)

    @commands.hybrid_command(help="Check gateway latency and bot uptime.")
    async def ping(self, ctx: commands.Context):
        await ctx.send(
            f"pong · {self.bot.gateway_latency} · up {uptime(monotonic() - self.bot.started)}"
        )

    @commands.hybrid_command(help="Roll dice, for example 2d6+3 or d20.")
    async def dice(self, ctx: commands.Context, notation: str = "d20"):
        try:
            rolls, modifier = roll_dice(notation)
        except ValueError as error:
            await ctx.send(str(error), ephemeral=True)
            return
        detail = ", ".join(map(str, rolls))
        if modifier:
            detail += f" ({modifier:+d})"
        await ctx.send(f"**{sum(rolls) + modifier}** · {detail}")

    @commands.hybrid_command(
        help="Pick from choices separated by |, like pizza | burgers."
    )
    async def choose(self, ctx: commands.Context, *, options: str):
        choices = [option.strip() for option in options.split("|")]
        if not 2 <= len(choices) <= 20 or any(
            not 1 <= len(item) <= 150 for item in choices
        ):
            await ctx.send(
                "Enter 2–20 choices separated by |, with 1–150 characters per choice.",
                ephemeral=True,
            )
            return
        await ctx.send(
            f"I pick **{discord.utils.escape_markdown(random.choice(choices))}**."
        )


async def setup(bot):
    await bot.add_cog(Utility(bot))
