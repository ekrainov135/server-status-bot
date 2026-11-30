"""Paths, constants and environment settings.

Nothing is read at import time: `load_settings()` reads the environment
(and `.env`), `load_app_locales()` the string tables.
"""

import logging
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from lib.aiogram_keyboard.locales import load_locales

logger = logging.getLogger(__name__)

ROOT_DIR = Path(__file__).resolve().parent.parent
CONF_DIR = ROOT_DIR / 'data' / 'bot' / 'configs'
STRINGS_DIR = ROOT_DIR / 'data' / 'bot' / 'strings'

LOG_FORMAT = '%(asctime)s %(levelname)s %(name)s: %(message)s'

LANGS = ('ru', 'en')
DEFAULT_LANG = 'ru'

SERVICE_LIST = ['ufw', 'fail2ban', 'ssh', 'sftp']


@dataclass(frozen=True)
class Settings:
    token: str
    allowed_chats: frozenset[int]


def parse_ids(raw: str, name: str) -> frozenset[int]:
    """Comma-separated Telegram ids; blanks are ignored."""
    try:
        return frozenset(int(part) for part in raw.split(',') if part.strip())
    except ValueError as exc:
        raise RuntimeError(f'{name} must be comma-separated integers, got {raw!r}') from exc


def load_settings(env_file: Path | None = ROOT_DIR / '.env') -> Settings:
    """Read `BOT_TOKEN` and `ALLOWED_CHATS` (chat ids the bot serves; in a
    private chat that is the user's id). `ADMINS` is still read as a
    fallback for `ALLOWED_CHATS`."""
    if env_file is not None:
        load_dotenv(env_file)

    token = os.getenv('BOT_TOKEN', '').strip()
    if not token:
        raise RuntimeError('BOT_TOKEN is not set')

    raw_chats = os.getenv('ALLOWED_CHATS', '')
    name = 'ALLOWED_CHATS'
    if not raw_chats.strip() and os.getenv('ADMINS', '').strip():
        logger.warning('ADMINS is deprecated, use ALLOWED_CHATS')
        raw_chats, name = os.environ['ADMINS'], 'ADMINS'
    chats = parse_ids(raw_chats, name)
    if not chats:
        raise RuntimeError('ALLOWED_CHATS is empty: the bot would answer nobody')

    return Settings(token=token, allowed_chats=chats)


def load_app_locales() -> dict[str, dict[str, str]]:
    return load_locales(STRINGS_DIR, LANGS)
