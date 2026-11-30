"""Tests for `lib.aiogram_keyboard.handlers` (`cmd_start`, `handle_kb`).

These tests use lightweight test doubles instead of the real `AppRegistry`
and real aiogram `Message`/`CallbackQuery`/`FSMContext` objects:

- `FakeAppRegistry` implements the same public surface (`root_screen`,
  `render`, `dispatch`) as `AppRegistry`, letting these tests focus purely
  on request *orchestration* (which message is edited, sent or deleted,
  what is persisted, how the query is answered) rather than the
  Jinja2/YAML rendering pipeline, which has its own coverage in
  `test_registry.py`.
- `FakeState` implements the `StateProtocol` used by `KeyboardSession`
  with a plain dict, so its real load/save round-trip is exercised.
- aiogram's `Message`/`CallbackQuery`/`Bot` are stood in for with
  `unittest.mock` doubles exposing only what the handlers touch.
"""

from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import Chat, InaccessibleMessage, InlineKeyboardMarkup

from lib.aiogram_keyboard.handlers import ALERT_TEXT_LIMIT, _digest, cmd_start, handle_kb
from lib.aiogram_keyboard.models import KeyboardCD, KeyboardContext, KeyboardFrame
from lib.aiogram_keyboard.registry import StaleCallbackError

CB = KeyboardCD(widget_id=0, button_id=0)


class FakeState:
    """Minimal `StateProtocol` implementation backed by a plain dict."""

    def __init__(self, initial: dict | None = None):
        self._data = dict(initial or {})

    async def get_data(self) -> dict:
        return dict(self._data)

    async def update_data(self, **kwargs) -> dict:
        self._data.update(kwargs)
        return dict(self._data)

    def dialog(self) -> dict:
        return self._data['kb_ctx']['dialog']['data']


class FakeAppRegistry:
    """Test double for `AppRegistry` -- see module docstring."""

    root_screen = 'main'

    def __init__(self, frame: KeyboardFrame, dispatch_result=None, dispatch_side_effect=None):
        self.frame = frame
        self.dispatch_result = dispatch_result
        self.dispatch_side_effect = dispatch_side_effect
        self.dispatch_calls: list = []
        self.render_calls: list = []

    async def dispatch(self, cb_data, ctx, **deps):
        self.dispatch_calls.append((cb_data, ctx, deps))
        if isinstance(self.dispatch_side_effect, Exception):
            raise self.dispatch_side_effect
        if self.dispatch_side_effect:
            self.dispatch_side_effect(ctx)
        return self.dispatch_result

    async def render(self, ctx, **deps):
        self.render_calls.append((ctx, deps))
        return self.frame


def make_frame(text='header', markup=None) -> KeyboardFrame:
    return KeyboardFrame(
        text=text,
        markup=markup or InlineKeyboardMarkup(inline_keyboard=[]),
        context=KeyboardContext(),
    )


def make_message():
    message = MagicMock()
    message.bot = AsyncMock()
    message.chat.id = 42
    message.answer = AsyncMock(return_value=MagicMock(message_id=777))
    return message


def make_query(message_id=100):
    query = MagicMock()
    query.bot = AsyncMock()
    query.bot.send_message.return_value = MagicMock(message_id=888)
    query.message.chat.id = 42
    query.message.message_id = message_id
    query.answer = AsyncMock()
    return query


def active_state(message_id=100, **extra) -> FakeState:
    data = {'breadcrumbs': ['main'], 'message_id': message_id, **extra}
    return FakeState({'kb_ctx': {'dialog': {'data': data}, 'widgets': {}}})


def bad_request(text: str) -> TelegramBadRequest:
    return TelegramBadRequest(method=MagicMock(), message=text)


class TestCmdStart:
    async def test_sends_the_root_screen(self):
        message = make_message()
        app = FakeAppRegistry(frame=make_frame(text='Main screen'))

        await cmd_start(message, FakeState(), app)

        assert message.answer.call_args.args[0] == 'Main screen'

    async def test_does_not_attempt_to_delete_a_message_that_never_existed(self):
        message = make_message()

        await cmd_start(message, FakeState(), FakeAppRegistry(frame=make_frame()))

        message.bot.delete_message.assert_not_called()

    async def test_persists_the_sent_message_id_and_what_it_shows(self):
        message = make_message()  # answer() returns message_id=777
        state = FakeState()
        frame = make_frame()

        await cmd_start(message, state, FakeAppRegistry(frame=frame))

        assert state.dialog()['message_id'] == 777
        assert state.dialog()['frame_digest'] == _digest(frame)

    async def test_deletes_the_previous_menu_after_sending_the_new_one(self):
        message = make_message()

        await cmd_start(message, active_state(555), FakeAppRegistry(frame=make_frame()))

        message.answer.assert_awaited_once()
        message.bot.delete_message.assert_awaited_once_with(chat_id=42, message_id=555)

    async def test_a_failed_delete_does_not_matter(self):
        message = make_message()
        message.bot.delete_message.side_effect = bad_request('gone')
        state = active_state(555)

        await cmd_start(message, state, FakeAppRegistry(frame=make_frame(text='fresh')))

        assert message.answer.call_args.args[0] == 'fresh'
        assert state.dialog()['message_id'] == 777

    async def test_keeps_only_the_language_of_the_previous_dialog(self):
        message = make_message()
        state = active_state(555, lang='en', show_alert=True, breadcrumbs=['main', 'x'])

        await cmd_start(message, state, FakeAppRegistry(frame=make_frame()))

        dialog = state.dialog()
        assert dialog['lang'] == 'en' and dialog['breadcrumbs'] == ['main']
        assert 'show_alert' not in dialog

    async def test_deps_reach_render(self):
        app = FakeAppRegistry(frame=make_frame())

        await cmd_start(make_message(), FakeState(), app, system='sys')

        assert app.render_calls[0][1] == {'system': 'sys'}


class TestHandleKbStalePress:
    """A press on anything but the active menu message (no context after a
    restart, an older menu, an empty breadcrumb stack) turns the pressed
    message into the root screen instead of dispatching."""

    @pytest.mark.parametrize(
        'state',
        [
            FakeState(),
            FakeState({'kb_ctx': {'dialog': {'data': {}}, 'widgets': {}}}),
            FakeState({'kb_ctx': {'dialog': {'data': {'breadcrumbs': []}}, 'widgets': {}}}),
        ],
        ids=['no-context', 'no-breadcrumbs', 'empty-breadcrumbs'],
    )
    async def test_lost_context_turns_the_pressed_message_into_the_menu(self, state):
        query = make_query(message_id=100)
        app = FakeAppRegistry(frame=make_frame(text='root'))

        await handle_kb(query, CB, state, app)

        assert app.dispatch_calls == []
        _, kwargs = query.bot.edit_message_text.call_args
        assert kwargs['message_id'] == 100 and kwargs['text'] == 'root'
        assert state.dialog()['message_id'] == 100
        assert state.dialog()['breadcrumbs'] == ['main']
        query.answer.assert_awaited_once()

    async def test_press_on_an_older_menu_adopts_it_and_deletes_the_newer_one(self):
        query = make_query(message_id=100)
        state = active_state(message_id=200)

        await handle_kb(query, CB, state, FakeAppRegistry(frame=make_frame()))

        assert query.bot.edit_message_text.call_args.kwargs['message_id'] == 100
        query.bot.delete_message.assert_awaited_once_with(chat_id=42, message_id=200)
        assert state.dialog()['message_id'] == 100

    async def test_an_inaccessible_message_gets_a_fresh_menu(self):
        query = make_query()
        query.message = InaccessibleMessage(chat=Chat(id=42, type='group'), message_id=100)
        state = FakeState()

        await handle_kb(query, CB, state, FakeAppRegistry(frame=make_frame()))

        query.bot.edit_message_text.assert_not_awaited()
        query.bot.send_message.assert_awaited_once()
        query.bot.delete_message.assert_awaited_once_with(chat_id=42, message_id=100)
        assert state.dialog()['message_id'] == 888

    async def test_a_refused_edit_falls_back_to_a_new_message(self):
        query = make_query(message_id=100)
        query.bot.edit_message_text.side_effect = bad_request("message can't be edited")
        state = FakeState()

        await handle_kb(query, CB, state, FakeAppRegistry(frame=make_frame()))

        query.bot.send_message.assert_awaited_once()
        query.bot.delete_message.assert_awaited_once_with(chat_id=42, message_id=100)
        assert state.dialog()['message_id'] == 888


class TestHandleKbNormalFlow:
    async def test_dispatches_with_deps_before_rendering(self):
        query = make_query()
        app = FakeAppRegistry(frame=make_frame())
        cb_data = KeyboardCD(widget_id=0, button_id=1)

        await handle_kb(query, cb_data, active_state(), app, system='the-system-manager')

        (called_cb, _, deps) = app.dispatch_calls[0]
        assert called_cb == cb_data and deps == {'system': 'the-system-manager'}
        assert app.render_calls[0][1] == {'system': 'the-system-manager'}

    async def test_always_answers_the_query(self):
        query = make_query()

        await handle_kb(query, CB, active_state(), FakeAppRegistry(frame=make_frame()))

        query.answer.assert_awaited_once_with(None, show_alert=False)

    async def test_answers_even_when_the_action_fails(self):
        query = make_query()
        app = FakeAppRegistry(frame=make_frame(), dispatch_side_effect=RuntimeError('boom'))

        with pytest.raises(RuntimeError):
            await handle_kb(query, CB, active_state(), app)

        query.answer.assert_awaited_once()

    async def test_a_stale_button_re_renders_instead_of_failing(self):
        query = make_query()
        app = FakeAppRegistry(
            frame=make_frame(text='new'), dispatch_side_effect=StaleCallbackError()
        )

        await handle_kb(query, CB, active_state(), app)

        assert query.bot.edit_message_text.call_args.kwargs['text'] == 'new'
        query.answer.assert_awaited_once()

    async def test_shows_an_alert_with_the_dispatch_result_when_show_alert_is_set(self):
        query = make_query()
        app = FakeAppRegistry(
            frame=make_frame(text='old text'),
            dispatch_result='Uptime: 1 day',
            dispatch_side_effect=lambda ctx: ctx.dialog.data.update(show_alert=True),
        )

        await handle_kb(query, CB, active_state(), app)

        query.answer.assert_awaited_once_with('Uptime: 1 day', show_alert=True)

    async def test_alert_falls_back_to_frame_text_when_dispatch_result_is_none(self):
        query = make_query()
        app = FakeAppRegistry(
            frame=make_frame(text='rendered header'),
            dispatch_side_effect=lambda ctx: ctx.dialog.data.update(show_alert=True),
        )

        await handle_kb(query, CB, active_state(), app)

        query.answer.assert_awaited_once_with('rendered header', show_alert=True)

    async def test_alert_text_is_cut_to_the_telegram_limit(self):
        query = make_query()
        app = FakeAppRegistry(
            frame=make_frame(),
            dispatch_result='x' * 500,
            dispatch_side_effect=lambda ctx: ctx.dialog.data.update(show_alert=True),
        )

        await handle_kb(query, CB, active_state(), app)

        assert len(query.answer.call_args.args[0]) == ALERT_TEXT_LIMIT

    async def test_edits_the_menu_when_what_it_shows_changed(self):
        query = make_query()
        state = active_state(frame_digest=_digest(make_frame(text='old text')))

        await handle_kb(query, CB, state, FakeAppRegistry(frame=make_frame(text='new text')))

        kwargs = query.bot.edit_message_text.call_args.kwargs
        assert (kwargs['text'], kwargs['chat_id'], kwargs['message_id']) == ('new text', 42, 100)

    async def test_edits_the_menu_when_only_the_markup_changed(self):
        query = make_query()
        state = active_state(frame_digest=_digest(make_frame(text='same')))
        new_markup = InlineKeyboardMarkup(inline_keyboard=[[]])

        await handle_kb(query, CB, state, FakeAppRegistry(frame=make_frame('same', new_markup)))

        query.bot.edit_message_text.assert_awaited_once()

    async def test_does_not_edit_the_menu_when_nothing_changed(self):
        query = make_query()
        frame = make_frame(text='same text')

        await handle_kb(
            query, CB, active_state(frame_digest=_digest(frame)), FakeAppRegistry(frame)
        )

        query.bot.edit_message_text.assert_not_awaited()

    async def test_not_modified_from_telegram_is_not_an_error(self):
        query = make_query()
        query.bot.edit_message_text.side_effect = bad_request('message is not modified')
        state = active_state()

        await handle_kb(query, CB, state, FakeAppRegistry(frame=make_frame(text='x')))

        query.bot.send_message.assert_not_awaited()
        assert state.dialog()['message_id'] == 100

    async def test_persists_the_context_after_handling(self):
        state = active_state()
        frame = make_frame(text='new text')

        await handle_kb(make_query(), CB, state, FakeAppRegistry(frame=frame))

        assert state.dialog()['breadcrumbs'] == ['main']
        assert state.dialog()['frame_digest'] == _digest(frame)

    async def test_inline_mode_callback_without_a_message_is_only_answered(self):
        query = make_query()
        query.message = None
        app = FakeAppRegistry(frame=make_frame())

        await handle_kb(query, CB, active_state(), app)

        assert app.dispatch_calls == [] and app.render_calls == []
        query.answer.assert_awaited_once()
