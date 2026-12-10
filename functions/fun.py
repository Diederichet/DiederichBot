import asyncio
import json
import logging
import random
from importlib.util import find_spec

import aiohttp
import discord
from discord.ext import commands

from diederich.config import ROOT
from diederich.games import matches_author

LOG = logging.getLogger(__name__)
DENIED_LINKS = (
    "https://tenor.com/view/stop-sign-red-gif-25972505",
    "https://tenor.com/view/no-babyjake-nope-not-allowed-cant-do-that-gif-21337058",
    "https://tenor.com/view/you-can-not-say-that-youre-cancelled-you-are-cancelled-censored-not-allowed-gif-27665358",
    "https://tenor.com/view/woah-bro-you-cant-say-that-skeleton-pepsi-gif-23570205",
    "https://tenor.com/view/1984-george-orwell-george-orwell-1984-1984-chips-1984-ruffles-gif-7144052804264359069",
    "https://tenor.com/view/youre-fired-donald-trump-apprentice-point-gif-8557097",
    "https://tenor.com/view/disgust-disgusting-puke-vomit-eww-gif-19262390",
    "https://tenor.com/view/lmfao-dead-stan-twitter-emoji-gif-23492742",
)
LOCAL_FACTS = (
    "Octopuses have three hearts.",
    "Sound needs a medium to travel and cannot travel through a vacuum.",
    "Every planet in our solar system orbits the Sun in the same direction.",
    "A leap year normally has 366 days.",
)
EIGHTBALL = (
    "It is certain",
    "Reply hazy, try again",
    "Don’t count on it",
    "It is decidedly so",
    "Ask again later",
    "My reply is no",
    "Without a doubt",
    "Better not tell you now",
    "My sources say no",
    "Yes definitely",
    "Cannot predict now",
    "Outlook not so good",
    "You may rely on it",
    "Concentrate and ask again",
    "Very doubtful",
    "As I see it, yes",
    "Most likely",
    "Outlook good",
    "Yes",
    "Signs point to yes",
)


class Fun(commands.Cog):
    """Original entertainment commands."""

    def __init__(self, bot):
        self.bot = bot
        self.quotes = json.loads(
            (ROOT / "data" / "bbquotes.json").read_text(encoding="utf-8")
        )

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or "GOON" not in message.content.upper():
            return
        try:
            await message.delete()
        except discord.HTTPException:
            LOG.warning(
                "Could not delete a message matched by the existing server rule"
            )
        try:
            await message.channel.send("Rule 5: Absolutely no G**NING Allowed!1!")
            await message.channel.send(random.choice(DENIED_LINKS))
        except discord.HTTPException:
            LOG.warning("Could not send the existing server rule response")

    @commands.command(help="Send the classic GIF or include a server member.")
    async def balls(self, ctx: commands.Context, member: discord.Member | None = None):
        gif = "https://tenor.com/view/casino-royale-bond-james-bond-ouch-hurt-gif-18410770"
        if member is None:
            await ctx.send(gif)
            return
        verb = random.choice(("whacks", "smacks", "clobbers", "obliterates"))
        target = random.choice(("nuts", "balls", "family jewels"))
        await ctx.send(
            f"💥 {ctx.author.display_name} {verb} {member.display_name}'s {target} 💥\n{gif}"
        )

    @commands.command(help="Visit your current voice channel for five seconds.")
    @commands.guild_only()
    @commands.max_concurrency(1, commands.BucketType.guild)
    async def join(self, ctx: commands.Context):
        if not find_spec("nacl") or not find_spec("davey"):
            await ctx.send(
                "Voice support is unavailable. Ask the host to install requirements.txt."
            )
            return
        voice = ctx.author.voice
        if not voice or not voice.channel:
            await ctx.send("Join a voice channel first.")
            return
        client = ctx.voice_client
        try:
            if client is None:
                client = await voice.channel.connect(timeout=15)
            else:
                await client.move_to(voice.channel, timeout=15)
            await asyncio.sleep(5)
        finally:
            if client is not None:
                await client.disconnect(force=True)
        await ctx.send("bye lmao")

    @commands.hybrid_command(help="Ask the eight ball a yes-or-no question.")
    async def eightball(self, ctx: commands.Context, *, question: str):
        await ctx.send(
            random.choice(EIGHTBALL) if question.strip() else "Please ask a question!"
        )

    @commands.hybrid_command(help="Read a random fact.")
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def fact(self, ctx: commands.Context):
        await ctx.defer()
        fact = None
        try:
            async with self.bot.web.get("https://api.popcat.xyz/v2/fact") as response:
                response.raise_for_status()
                payload = await response.json()
                if isinstance(payload, dict):
                    message = payload.get("message")
                    fact = (
                        message.get("fact")
                        if isinstance(message, dict)
                        else payload.get("fact")
                    )
        except (aiohttp.ClientError, ValueError, TimeoutError):
            pass
        await ctx.send(
            fact
            if isinstance(fact, str) and 0 < len(fact) <= 2000
            else random.choice(LOCAL_FACTS)
        )

    @commands.command(help="Estimate an age from a first name using Agify.")
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def age(self, ctx: commands.Context, *, name: str):
        name = name.strip()
        if not 1 <= len(name) <= 80:
            await ctx.send("Enter a name between 1 and 80 characters.")
            return
        try:
            async with self.bot.web.get(
                "https://api.agify.io", params={"name": name}
            ) as response:
                response.raise_for_status()
                payload = await response.json()
        except (aiohttp.ClientError, ValueError, TimeoutError):
            await ctx.send("The age estimate service is unavailable. Try again later.")
            return
        guess = payload.get("age") if isinstance(payload, dict) else None
        await ctx.send(
            f"The estimated age of {name} is: {guess}"
            if isinstance(guess, int)
            else "The service has no estimate for that name."
        )

    @commands.command(
        help="Read a curated quote or use `>bbquote quiz` to guess its author."
    )
    @commands.max_concurrency(1, commands.BucketType.member)
    async def bbquote(self, ctx: commands.Context, mode: str = ""):
        if not self.quotes:
            await ctx.send("No curated quotes are loaded.")
            return
        selected = random.choice(self.quotes)
        quote, author = selected["quote"], selected["author"]
        if mode.casefold() != "quiz":
            await ctx.send(f"“{quote}”\n— {author}")
            return
        await ctx.send(f"**Who said this?**\n> {quote}\nReply within 2 minutes.")

        def is_guess(message: discord.Message) -> bool:
            return (
                message.author == ctx.author
                and message.channel == ctx.channel
                and bool(message.content.strip())
                and not message.content.startswith(">")
            )

        try:
            guess = await self.bot.wait_for("message", timeout=120, check=is_guess)
        except TimeoutError:
            await ctx.send(f"Time’s up! It was **{author}**.")
            return
        verdict = "Correct!" if matches_author(guess.content, author) else "Incorrect."
        await ctx.send(f"{verdict} It was **{author}**.")
        await self.bot.metric("bbquote", game=True)


async def setup(bot):
    await bot.add_cog(Fun(bot))
