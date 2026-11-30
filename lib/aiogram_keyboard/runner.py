"""Long polling, standalone (owns the process and its signals) or embedded
in a host application's event loop (stops on the host's event)."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from typing import Any

from aiogram import BaseMiddleware, Bot, Dispatcher, Router
from aiogram.fsm.storage.base import BaseStorage
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.fsm.strategy import FSMStrategy

logger = logging.getLogger(__name__)


class LongPollingController:
    """A dispatcher with the menu's routers and middlewares, run by long polling.

    FSM state is kept per chat (`FSMStrategy.CHAT`): everyone in a chat
    shares one menu message. `storage` defaults to `MemoryStorage`; the
    menu recovers by itself after a restart (see `handlers.handle_kb`).
    """

    def __init__(
        self,
        bot: Bot,
        routers: list[Router],
        storage: BaseStorage | None = None,
        inner_middlewares: list[BaseMiddleware] | None = None,
        outer_middlewares: list[BaseMiddleware] | None = None,
        run_params: dict[str, Any] | None = None,
        **dp_kwargs: Any,
    ) -> None:
        storage = storage or MemoryStorage()

        self.bot = bot
        self.run_params = run_params or {}

        self.dp = Dispatcher(storage=storage, fsm_strategy=FSMStrategy.CHAT, **dp_kwargs)
        if routers:
            self.dp.include_routers(*routers)

        for middleware in outer_middlewares or []:
            self.dp.update.outer_middleware(middleware)
        for middleware in inner_middlewares or []:
            self.dp.update.middleware(middleware)

        self.dp.startup.register(self.on_startup)
        self.dp.shutdown.register(self.on_shutdown)

    @staticmethod
    async def on_startup() -> None:
        logger.info('Bot started, polling for updates')

    @staticmethod
    async def on_shutdown() -> None:
        logger.info('Bot polling stopped')

    async def _poll(self, *, handle_signals: bool) -> None:
        if self.run_params.get('skip_updates'):
            await self.bot.delete_webhook(drop_pending_updates=True)
        await self.dp.start_polling(self.bot, handle_signals=handle_signals, close_bot_session=True)

    async def run(
        self,
        stop_event: asyncio.Event | None = None,
        *,
        retry_delay: float = 30.0,
        stop_timeout: float = 10.0,
    ) -> None:
        """Poll until stopped.

        Without `stop_event`: standalone -- aiogram handles SIGINT/SIGTERM
        and any startup error propagates. With `stop_event`: embedded --
        the host owns the signals; polling stops when the event is set,
        and a failure to start (bad token, Telegram unreachable) is logged
        and retried every `retry_delay` seconds instead of raising, so the
        bot can never take the host down.
        """

        if stop_event is None:
            await self._poll(handle_signals=True)
            return

        while not stop_event.is_set():
            polling = asyncio.create_task(self._poll(handle_signals=False))
            stopped = asyncio.create_task(stop_event.wait())
            await asyncio.wait({polling, stopped}, return_when=asyncio.FIRST_COMPLETED)

            if stopped.done():
                await self._stop(polling, stop_timeout)
                return
            stopped.cancel()

            exc = polling.exception()
            if exc is None:  # polling ended on its own (stopped elsewhere)
                return
            logger.error('Bot polling failed, retrying in %s s', retry_delay, exc_info=exc)
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop_event.wait(), timeout=retry_delay)

    async def _stop(self, polling: asyncio.Task[None], timeout: float) -> None:
        with contextlib.suppress(RuntimeError):  # not started yet: nothing to stop
            await self.dp.stop_polling()
        try:
            await asyncio.wait_for(polling, timeout=timeout)
        except TimeoutError:
            polling.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await polling
        except Exception:  # noqa: BLE001 - it is stopping anyway
            logger.warning('Bot polling ended with an error while stopping', exc_info=True)
        with contextlib.suppress(Exception):
            await self.bot.session.close()
