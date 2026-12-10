import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "runtime"


class ConfigurationError(ValueError):
    pass


def flag(name: str, default: bool) -> bool:
    value = os.getenv(name, str(default)).strip().lower()
    if value in {"true", "1", "yes"}:
        return True
    if value in {"false", "0", "no"}:
        return False
    raise ConfigurationError(f"{name} must be true or false.")


@dataclass(frozen=True)
class Settings:
    token: str
    guild_id: int | None
    sync_slash: bool
    analytics: bool

    @classmethod
    def load(cls) -> "Settings":
        load_dotenv(ROOT / ".env")
        token = os.getenv("DISCORD_TOKEN", "").strip()
        if not token:
            raise ConfigurationError("Set DISCORD_TOKEN in the environment or .env.")
        raw_guild = os.getenv("DISCORD_GUILD_ID", "").strip()
        if raw_guild and (
            not raw_guild.isascii()
            or not raw_guild.isdecimal()
            or len(raw_guild) > 20
            or not 0 < int(raw_guild) < 2**64
        ):
            raise ConfigurationError("DISCORD_GUILD_ID must be a Discord server ID.")
        return cls(
            token,
            int(raw_guild) if raw_guild else None,
            flag("SYNC_SLASH_COMMANDS", True),
            flag("BOT_ANALYTICS", True),
        )
