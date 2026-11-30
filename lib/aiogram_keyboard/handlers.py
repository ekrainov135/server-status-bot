"""The two handlers of a single-message menu: `/start` and a button press.

One message per chat carries the menu; every press edits it in place.
Application dependencies (`**deps`) are handed to the registry, which
passes them to headers and widgets -- the engine itself knows nothing
about them. `make_router` (routers.py) wires these into aiogram.
"""

from __future__ import annotations

import contextlib
import hashlib
import logging
from typing import Any

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InaccessibleMessage, Message

from .helpers import KeyboardSession
from .models import KeyboardCD, KeyboardContext, KeyboardFrame
from .registry import BREADCRUMBS, AppRegistry, StaleCallbackError

logger = logging.getLogger(__name__)

CTX_KEY = 'kb_ctx'
MESSAGE_ID = 'message_id'
FRAME_DIGEST = 'frame_digest'
SHOW_ALERT = 'show_alert'
# Telegram's limit for the text of answerCallbackQuery.
ALERT_TEXT_LIMIT = 200


def _digest(frame: KeyboardFrame) -> str:
    """What the chat currently shows, independent of parse mode: compared
    instead of the message's own text, which Telegram returns stripped of
    formatting."""
    payload = frame.text + '\x00' + frame.markup.model_dump_json()
    return hashlib.sha256(payload.encode()).hexdigest()


def _reset(ctx: KeyboardContext, root_screen: str) -> None:
    """Back to the root screen; only the selected language survives."""
    data: dict[str, Any] = {BREADCRUMBS: [root_screen]}
    if 'lang' in ctx.dialog.data:
        data['lang'] = ctx.dialog.data['lang']
    ctx.dialog.data = data
    ctx.widgets.clear()


def _remember(ctx: KeyboardContext, message_id: int, frame: KeyboardFrame) -> None:
    ctx.dialog.data[MESSAGE_ID] = message_id
    ctx.dialog.data[FRAME_DIGEST] = _digest(frame)


async def _delete(bot: Bot, chat_id: int, message_id: int | None) -> None:
    if message_id is None:
        return
    with contextlib.suppress(TelegramBadRequest, ValueError):
        await bot.delete_message(chat_id=chat_id, message_id=message_id)


async def _show(bot: Bot, chat_id: int, frame: KeyboardFrame, message_id: int | None) -> int:
    """Edit `message_id` into `frame`; send a new message when there is
    nothing to edit or the edit is refused. Returns the menu message id."""
    if message_id is not None:
        try:
            await bot.edit_message_text(
                text=frame.text,
                reply_markup=frame.markup,
                chat_id=chat_id,
                message_id=message_id,
            )
            return message_id
        except TelegramBadRequest as exc:
            if 'message is not modified' in str(exc):
                return message_id
            logger.info('Menu message not editable, sending a new one: %s', exc)
    sent = await bot.send_message(chat_id=chat_id, text=frame.text, reply_markup=frame.markup)
    if message_id is not None:
        await _delete(bot, chat_id, message_id)
    return sent.message_id


async def cmd_start(message: Message, state: FSMContext, app: AppRegistry, **deps: Any) -> None:
    """Handle /start: send a fresh menu on the root screen.

    The previous menu message, if any, is deleted after the new one is
    sent (best-effort; Telegram may refuse to delete old messages). The
    selected language is kept.
    """

    async with KeyboardSession(state, key=CTX_KEY) as ctx:
        previous = ctx.dialog.data.get(MESSAGE_ID)
        _reset(ctx, app.root_screen)

        frame = await app.render(ctx, **deps)
        sent = await message.answer(frame.text, reply_markup=frame.markup)
        _remember(ctx, sent.message_id, frame)

        if previous is not None and previous != sent.message_id:
            await _delete(message.bot, message.chat.id, previous)  # type: ignore[arg-type]


async def handle_kb(
    query: CallbackQuery,
    callback_data: KeyboardCD,
    state: FSMContext,
    app: AppRegistry,
    **deps: Any,
) -> None:
    """Handle an inline keyboard button press.

    A press on the active menu message dispatches the action, re-renders
    the screen and edits the message when what it shows changed. A press
    on any other message (an old menu, or any menu after a restart lost
    the context) turns that message into the root screen and makes it the
    active menu. The callback query is always answered, so the client
    never keeps spinning.
    """

    answered = False

    async def answer(text: str | None = None, show_alert: bool = False) -> None:
        nonlocal answered
        if answered:
            return
        answered = True
        with contextlib.suppress(TelegramBadRequest):
            await query.answer(text[:ALERT_TEXT_LIMIT] if text else None, show_alert=show_alert)

    message = query.message
    bot = query.bot
    try:
        if message is None or bot is None:  # inline-mode callbacks: no menu to drive
            return
        chat_id = message.chat.id
        pressed_id = message.message_id
        # Older than 48 h: Telegram no longer lets the bot edit it.
        editable = not isinstance(message, InaccessibleMessage)

        async with KeyboardSession(state, key=CTX_KEY) as ctx:
            active_id = ctx.dialog.data.get(MESSAGE_ID)
            is_active = bool(ctx.dialog.data.get(BREADCRUMBS)) and pressed_id == active_id

            if not is_active:
                _reset(ctx, app.root_screen)
                frame = await app.render(ctx, **deps)
                shown = await _show(bot, chat_id, frame, pressed_id if editable else None)
                _remember(ctx, shown, frame)
                if active_id is not None and active_id != shown:
                    await _delete(bot, chat_id, active_id)
                if not editable:
                    await _delete(bot, chat_id, pressed_id)
                return

            try:
                result = await app.dispatch(callback_data, ctx, **deps)
            except StaleCallbackError as exc:
                logger.info('Stale button press, re-rendering: %s', exc)
                result = None

            frame = await app.render(ctx, **deps)
            if ctx.dialog.data.pop(SHOW_ALERT, False):
                await answer(str(result) if result else frame.text, show_alert=True)
            else:
                await answer()

            if ctx.dialog.data.get(FRAME_DIGEST) != _digest(frame):
                shown = await _show(bot, chat_id, frame, active_id)
                _remember(ctx, shown, frame)
    finally:
        await answer()
