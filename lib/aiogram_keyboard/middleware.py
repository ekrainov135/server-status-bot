from collections.abc import Awaitable, Callable, Iterable
from typing import Any

from aiogram.dispatcher.middlewares.base import BaseMiddleware
from aiogram.types import TelegramObject, Update


def update_chat_id(update: Update) -> int | None:
    """The chat a message or a button press comes from (None for anything else)."""
    if update.message is not None:
        return update.message.chat.id
    if update.callback_query is not None and update.callback_query.message is not None:
        return update.callback_query.message.chat.id
    return None


class ChatAccessMiddleware(BaseMiddleware):
    """Lets through only messages and button presses from the allowed chats.

    Everything else -- other chats, other update types -- is dropped
    silently. In a private chat the chat id is the user's id; in a group
    every member of an allowed group may use the bot. Register it as an
    outer middleware on `dp.update`, so rejected updates reach no handler.
    """

    def __init__(self, allowed_chats: Iterable[int]) -> None:
        super().__init__()
        self.allowed_chats = frozenset(allowed_chats)

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        if not isinstance(event, Update):
            return None
        chat_id = update_chat_id(event)
        if chat_id is None or chat_id not in self.allowed_chats:
            return None
        return await handler(event, data)
