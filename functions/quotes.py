import discord
from discord.ext import commands


def format_quote(row) -> str:
    speaker = discord.utils.escape_markdown(row["speaker"])
    body = discord.utils.escape_markdown(row["body"])
    return f"“{body}”\n— {speaker} · #{row['id']}"


class Quotes(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_group(
        fallback="random",
        invoke_without_command=True,
        help="Read a random quote from this server’s archive.",
    )
    @commands.guild_only()
    async def quote(self, ctx: commands.Context):
        await ctx.defer()
        row = await self.bot.store.random_quote(ctx.guild.id)
        await ctx.send(format_quote(row) if row else "There are no saved quotes yet.")

    @quote.command(
        help='Save a quote. Example: >quote add "Display Name" Something they said'
    )
    @commands.guild_only()
    @commands.cooldown(2, 30, commands.BucketType.member)
    async def add(self, ctx: commands.Context, speaker: str, *, text: str):
        speaker, text = speaker.strip(), text.strip()
        if not 1 <= len(speaker) <= 80 or not 1 <= len(text) <= 400:
            await ctx.send(
                "Use 1–80 characters for the speaker and 1–400 for the quote.",
                ephemeral=True,
            )
            return
        await ctx.defer()
        quote_id = await self.bot.store.add_quote(
            ctx.guild.id, ctx.author.id, speaker, text
        )
        await ctx.send(f"Saved quote **#{quote_id}** to this server’s archive.")

    @quote.command(
        help="Search quote text or speaker. Leave blank to show the five latest quotes."
    )
    @commands.guild_only()
    async def search(self, ctx: commands.Context, *, query: str = ""):
        if len(query) > 100:
            await ctx.send(
                "Use a search term of at most 100 characters.", ephemeral=True
            )
            return
        await ctx.defer()
        rows = await self.bot.store.find_quotes(ctx.guild.id, query.strip())
        if not rows:
            await ctx.send("No quotes matched.")
            return
        embed = discord.Embed(
            title="Server quotes",
            color=discord.Color.blurple(),
            description="\n\n".join(format_quote(row) for row in rows),
        )
        await ctx.send(embed=embed)

    @quote.command(help="Remove a quote by ID. You can remove your submissions.")
    @commands.guild_only()
    async def remove(
        self, ctx: commands.Context, quote_id: commands.Range[int, 1, 2**53 - 1]
    ):
        await ctx.defer(ephemeral=True)
        removed = await self.bot.store.remove_quote(
            ctx.guild.id,
            quote_id,
            ctx.author.id,
            ctx.author.guild_permissions.manage_guild,
        )
        await ctx.send(
            f"Removed quote #{quote_id}."
            if removed
            else "That quote is unavailable or you do not have permission to remove it.",
            ephemeral=True,
        )


async def setup(bot):
    await bot.add_cog(Quotes(bot))
