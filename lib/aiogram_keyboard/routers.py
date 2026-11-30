from collections.abc import Mapping
from typing import Any

from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from . import handlers
from .models import KeyboardCD
from .registry import AppRegistry


def make_router(app: AppRegistry, deps: Mapping[str, Any] | None = None) -> Router:
    """A router with `/start` and the menu's button handler.

    `deps` are the application's own objects (service clients, managers)
    handed to every header and widget; they are bound here rather than
    taken from aiogram's workflow data, so the handlers see exactly them.
    """

    bound = dict(deps or {})
    router = Router(name='aiogram_keyboard')

    async def on_start(message: Message, state: FSMContext) -> None:
        await handlers.cmd_start(message, state, app, **bound)

    async def on_button(query: CallbackQuery, callback_data: KeyboardCD, state: FSMContext) -> None:
        await handlers.handle_kb(query, callback_data, state, app, **bound)

    router.message.register(on_start, CommandStart())
    router.callback_query.register(on_button, KeyboardCD.filter())
    return router
