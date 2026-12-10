import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path


class TokenFormatter(logging.Formatter):
    def __init__(self, token: str):
        super().__init__("%(asctime)s %(levelname)s %(name)s: %(message)s")
        self.token = token

    def format(self, record: logging.LogRecord) -> str:
        message = super().format(record)
        return message.replace(self.token, "[redacted]") if self.token else message


def configure_logging(path: Path, token: str = "", *, console: bool = True) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    file = RotatingFileHandler(
        path, maxBytes=2_000_000, backupCount=5, encoding="utf-8"
    )
    handlers = [file, logging.StreamHandler()] if console else [file]
    for handler in handlers:
        handler.setFormatter(TokenFormatter(token))
    logging.basicConfig(level=logging.INFO, handlers=handlers, force=True)
