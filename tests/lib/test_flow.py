"""End to end through the real `AppRegistry` and handlers (Telegram mocked):
the menu survives navigation, stale presses and a lost context."""

import textwrap
from unittest.mock import AsyncMock, MagicMock

import pytest

from lib.aiogram_keyboard.handlers import cmd_start, handle_kb
from lib.aiogram_keyboard.models import KeyboardCD
from lib.aiogram_keyboard.registry import AppRegistry

NAV = """\
    main:
      - [widget__counter]
      - [second]
    second:
      - [main]
"""
WIDGETS = """\
    widget__counter:
      class: tests.lib.toy_widgets.CounterWidget
"""
HEADERS = """\
    main:
      callable: live
    second:
      text: second
"""
LOCALES = {'ru': {'second': 'Второй', 'main': 'Назад'}}


class State:
    def __init__(self):
        self.data: dict = {}

    async def get_data(self):
        return dict(self.data)

    async def update_data(self, **kwargs):
        self.data.update(kwargs)
        return dict(self.data)


class Chat:
    """The chat as Telegram would hold it: message id -> (text, button labels)."""

    def __init__(self):
        self.messages: dict[int, tuple[str, list[str]]] = {}
        self.next_id = 100
        self.bot = AsyncMock()
        self.bot.edit_message_text.side_effect = self._edit
        self.bot.send_message.side_effect = self._send
        self.bot.delete_message.side_effect = self._delete

    @staticmethod
    def _labels(markup) -> list[str]:
        return [button.text for row in markup.inline_keyboard for button in row]

    async def _send(self, chat_id, text, reply_markup):
        self.next_id += 1
        self.messages[self.next_id] = (text, self._labels(reply_markup))
        return MagicMock(message_id=self.next_id)

    async def _edit(self, text, reply_markup, chat_id, message_id):
        self.messages[message_id] = (text, self._labels(reply_markup))

    async def _delete(self, chat_id, message_id):
        self.messages.pop(message_id, None)

    def start_message(self):
        message = MagicMock()
        message.bot = self.bot
        message.chat.id = 1
        message.answer.side_effect = lambda text, reply_markup: self._send(1, text, reply_markup)
        return message

    def press(self, message_id: int):
        query = MagicMock()
        query.bot = self.bot
        query.message.chat.id = 1
        query.message.message_id = message_id
        query.answer = AsyncMock()
        return query


def _write(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(textwrap.dedent(text))
    return path


@pytest.fixture
def app(tmp_path):
    async def live(strings, dialog, **deps):
        return f'Главная: {deps["source"]()}'

    return AppRegistry(
        nav_config=_write(tmp_path, 'nav.yaml.j2', NAV),
        header_config=_write(tmp_path, 'header.yaml.j2', HEADERS),
        widgets_config=_write(tmp_path, 'widgets.yaml.j2', WIDGETS),
        locales=LOCALES,
        vars_hook=lambda ctx: {'lang': 'ru'},
        header_handlers={'live': live},
    )


async def test_menu_lifecycle(app):
    chat, state = Chat(), State()
    reading = iter(range(1, 100))

    def source():
        return next(reading)

    deps = {'source': source}

    await cmd_start(chat.start_message(), state, app, **deps)
    (menu,) = chat.messages
    assert chat.messages[menu] == ('Главная: 1', ['n=0', 'Второй'])

    await handle_kb(chat.press(menu), KeyboardCD(widget_id=0, button_id=0), state, app, **deps)
    assert chat.messages[menu] == ('Главная: 2', ['n=1', 'Второй'])

    await handle_kb(chat.press(menu), KeyboardCD(widget_id=1, button_id=0), state, app, **deps)
    assert chat.messages[menu] == ('Второй', ['Назад'])

    await handle_kb(chat.press(menu), KeyboardCD(widget_id=0, button_id=0), state, app, **deps)
    assert chat.messages[menu] == (
        'Главная: 3',
        ['n=0', 'Второй'],
    )  # state of another visit dropped

    # A restart loses the in-memory context: the old menu still works.
    state = State()
    await handle_kb(chat.press(menu), KeyboardCD(widget_id=1, button_id=0), state, app, **deps)
    assert chat.messages[menu] == ('Главная: 4', ['n=0', 'Второй'])
    await handle_kb(chat.press(menu), KeyboardCD(widget_id=1, button_id=0), state, app, **deps)
    assert chat.messages[menu] == ('Второй', ['Назад'])

    # A second /start leaves exactly one menu in the chat.
    await cmd_start(chat.start_message(), state, app, **deps)
    assert len(chat.messages) == 1 and menu not in chat.messages
