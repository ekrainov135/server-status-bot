"""Tests for `lib.aiogram_keyboard.middleware.ChatAccessMiddleware`.

The middleware is registered as an *outer* middleware on `dp.update`, so
the `event` aiogram passes at runtime is an `aiogram.types.Update`, never a
bare `Message` or `CallbackQuery` (`Dispatcher.feed_update` calls
`self.update.wrap_outer_middleware(self.update.trigger, update, ...)`).
The fakes below model `event` accordingly.
"""

from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.types import Update

from lib.aiogram_keyboard.middleware import ChatAccessMiddleware

ALLOWED_CHAT = -100111
OTHER_CHAT = -100999


def make_update(*, message=None, callback_query=None):
    update = MagicMock(spec=Update)
    update.message = message
    update.callback_query = callback_query
    return update


def make_message(chat_id: int):
    message = MagicMock()
    message.chat.id = chat_id
    return message


def make_callback_query(chat_id: int | None):
    callback_query = MagicMock()
    callback_query.message = None if chat_id is None else make_message(chat_id)
    return callback_query


@pytest.fixture
def middleware():
    return ChatAccessMiddleware(allowed_chats=[ALLOWED_CHAT])


class TestAllowedChat:
    async def test_message_reaches_the_handler(self, middleware):
        handler = AsyncMock(return_value='handled')
        update = make_update(message=make_message(ALLOWED_CHAT))

        assert await middleware(handler, update, {}) == 'handled'

    async def test_button_press_reaches_the_handler(self, middleware):
        handler = AsyncMock()
        update = make_update(callback_query=make_callback_query(ALLOWED_CHAT))

        await middleware(handler, update, {})

        handler.assert_awaited_once()


class TestEverythingElseIsDropped:
    async def test_message_from_another_chat(self, middleware):
        handler = AsyncMock()

        await middleware(handler, make_update(message=make_message(OTHER_CHAT)), {})

        handler.assert_not_awaited()

    async def test_button_press_from_another_chat(self, middleware):
        handler = AsyncMock()

        await middleware(handler, make_update(callback_query=make_callback_query(OTHER_CHAT)), {})

        handler.assert_not_awaited()

    async def test_inline_mode_press_without_a_chat(self, middleware):
        handler = AsyncMock()

        await middleware(handler, make_update(callback_query=make_callback_query(None)), {})

        handler.assert_not_awaited()

    async def test_other_update_types(self, middleware):
        handler = AsyncMock()

        assert await middleware(handler, make_update(), {}) is None
        handler.assert_not_awaited()

    async def test_non_update_events(self, middleware):
        handler = AsyncMock()

        assert await middleware(handler, make_message(ALLOWED_CHAT), {}) is None
        handler.assert_not_awaited()
