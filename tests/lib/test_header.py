"""Tests for `lib.aiogram_keyboard.components.header.Header`."""

import pytest

from lib.aiogram_keyboard.components.header import EMPTY_TEXT, Header
from lib.aiogram_keyboard.models import Dialog


async def test_text_is_looked_up_in_strings():
    assert await Header(text='hello').render({'hello': 'Привет'}, Dialog()) == 'Привет'


async def test_unknown_text_key_is_shown_as_is():
    assert await Header(text='raw text').render({}, Dialog()) == 'raw text'


async def test_async_fn_is_awaited_and_gets_deps():
    async def fn(strings, dialog, **deps):
        return f'{strings["x"]}-{dialog.data["n"]}-{deps["dep"]}'

    text = await Header(fn=fn).render({'x': 'X'}, Dialog(data={'n': 1}), dep='D')

    assert text == 'X-1-D'


async def test_sync_fn_is_called():
    assert await Header(fn=lambda strings, dialog, **deps: 'sync').render({}, Dialog()) == 'sync'


async def test_empty_result_falls_back_to_the_invisible_placeholder():
    assert await Header(fn=lambda *a, **k: '').render({}, Dialog()) == EMPTY_TEXT


def test_exactly_one_of_text_or_fn():
    with pytest.raises(ValueError):
        Header()
    with pytest.raises(ValueError):
        Header(text='a', fn=lambda *a, **k: 'b')
