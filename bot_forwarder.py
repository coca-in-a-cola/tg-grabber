#!/usr/bin/env python3
# bot_forwarder.py
# Telegram bot that copies messages from source channel(s) to a target channel using aiogram 3.x
# Usage: python3 bot_forwarder.py

import asyncio
import json
import logging
import signal
import sqlite3
import contextlib
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Set

from aiogram import Bot, Dispatcher, F
from aiogram.types import Message
from aiogram.filters import BaseFilter

CONFIG_PATH = Path(__file__).with_name("config.json")
DB_PATH_DEFAULT = Path(__file__).with_name("forwarder.sqlite3")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s | %(message)s"
)
logger = logging.getLogger("forwarder")

@dataclass
class AppConfig:
    bot_token: str
    target_chat_id: int
    source_chat_ids: List[int]
    allowed_types: Optional[List[str]] = None
    dedup_store: Optional[str] = None  # path to sqlite file

    @staticmethod
    def load(path: Path) -> "AppConfig":
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        # basic validation
        required = ["bot_token", "target_chat_id", "source_chat_ids"]
        for k in required:
            if k not in data:
                raise ValueError(f"Missing required config key: {k}")
        return AppConfig(
            bot_token=data["bot_token"],
            target_chat_id=int(data["target_chat_id"]),
            source_chat_ids=[int(x) for x in data["source_chat_ids"]],
            allowed_types=data.get("allowed_types"),
            dedup_store=data.get("dedup_store"),
        )

class FromSourceChannel(BaseFilter):
    def __init__(self, sources: Set[int]) -> None:
        self.sources = sources

    async def __call__(self, message: Message) -> bool:
        # message.chat.id for channel posts; for forwarded posts this still equals the source channel id
        return message.chat and message.chat.id in self.sources

class TypeAllowed(BaseFilter):
    def __init__(self, allowed: Optional[Set[str]]) -> None:
        self.allowed = allowed

    async def __call__(self, message: Message) -> bool:
        if not self.allowed:
            return True  # all types allowed
        # Detect message type key names used by aiogram Message object
        # Common keys: text, photo, video, document, audio, voice, animation, sticker, poll, venue, location
        for t in self.allowed:
            if getattr(message, t, None):
                return True
        return False

class DedupStore:
    def __init__(self, path: Path) -> None:
        self.path = path or DB_PATH_DEFAULT
        self._init_db()

    def _init_db(self) -> None:
        with closing(sqlite3.connect(self.path)) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS processed (
                    chat_id INTEGER NOT NULL,
                    message_id INTEGER NOT NULL,
                    PRIMARY KEY (chat_id, message_id)
                )
            """)
            conn.commit()

    def seen(self, chat_id: int, message_id: int) -> bool:
        with closing(sqlite3.connect(self.path)) as conn:
            cur = conn.execute(
                "SELECT 1 FROM processed WHERE chat_id=? AND message_id=?",
                (chat_id, message_id),
            )
            return cur.fetchone() is not None

    def mark(self, chat_id: int, message_id: int) -> None:
        with closing(sqlite3.connect(self.path)) as conn:
            conn.execute(
                "INSERT OR IGNORE INTO processed(chat_id, message_id) VALUES(?, ?)",
                (chat_id, message_id),
            )
            conn.commit()

async def run() -> None:
    # Load config
    cfg = AppConfig.load(CONFIG_PATH)
    logger.info("Loaded config: %s", CONFIG_PATH)

    # Initialize bot/dispatcher
    bot = Bot(token=cfg.bot_token)
    dp = Dispatcher()

    # Dedup store
    store = DedupStore(Path(cfg.dedup_store) if cfg.dedup_store else DB_PATH_DEFAULT)
    logger.info("Dedup DB: %s", store.path)

    sources = set(cfg.source_chat_ids)
    allowed_types = set(cfg.allowed_types) if cfg.allowed_types else None

    @dp.channel_post(FromSourceChannel(sources), TypeAllowed(allowed_types))
    async def handle_channel_post(message: Message):
        try:
            chat_id = message.chat.id
            msg_id = message.message_id

            if store.seen(chat_id, msg_id):
                logger.debug("Skip duplicate chat=%s msg=%s", chat_id, msg_id)
                return

            # Copy preserves media, caption, and most attributes; it's preferable to forward for cleaner look
            await bot.copy_message(
                chat_id=cfg.target_chat_id,
                from_chat_id=chat_id,
                message_id=msg_id,
            )
            store.mark(chat_id, msg_id)
            logger.info("Copied chat=%s msg=%s -> target=%s", chat_id, msg_id, cfg.target_chat_id)
        except Exception as e:
            logger.exception("Failed to copy message: %s", e)

    # Graceful shutdown signals
    stop_event = asyncio.Event()

    def _signal_handler(*_):
        stop_event.set()

    for s in (signal.SIGINT, signal.SIGTERM):
        try:
            asyncio.get_running_loop().add_signal_handler(s, _signal_handler)
        except NotImplementedError:
            # Windows
            pass

    # Start polling
    logger.info("Starting polling...")
    polling_task = asyncio.create_task(dp.start_polling(bot))

    await stop_event.wait()
    logger.info("Shutting down...")
    polling_task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await polling_task

if __name__ == "__main__":
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        pass
