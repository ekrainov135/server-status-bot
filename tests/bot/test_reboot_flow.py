"""The reboot is reachable only through its confirmation screen (real config)."""

from unittest.mock import AsyncMock

import pytest

from app.settings import CONF_DIR, load_app_locales
from app.system.handlers import SYSTEM_HANDLERS
from lib.aiogram_keyboard.models import KeyboardCD, KeyboardContext
from lib.aiogram_keyboard.registry import AppRegistry


def labels(frame) -> list[str]:
    return [button.text for row in frame.markup.inline_keyboard for button in row]


async def press(registry, ctx, label: str, **deps):
    """Press the button with `label` on the screen last rendered into `ctx`."""
    frame = await registry.render(ctx, **deps)
    for widget_id, widget_ctx in ctx.widgets.items():
        for button_id in widget_ctx.button_cb:
            cb = KeyboardCD(widget_id=widget_id, button_id=button_id)
            button = frame.markup.inline_keyboard
            if cb.pack() in {b.callback_data for row in button for b in row if b.text == label}:
                await registry.dispatch(cb, ctx, **deps)
                return await registry.render(ctx, **deps)
    raise AssertionError(f'no button {label!r} in {labels(frame)}')


@pytest.fixture
def registry():
    return AppRegistry(
        nav_config=CONF_DIR / 'nav.yaml.j2',
        header_config=CONF_DIR / 'header.yaml.j2',
        widgets_config=CONF_DIR / 'widgets.yaml.j2',
        locales=load_app_locales(),
        vars_hook=lambda ctx: {'lang': 'en', 'services': []},
        header_handlers=SYSTEM_HANDLERS,
    )


@pytest.fixture
def system():
    system = AsyncMock()
    system.get_exec_result.return_value = None
    return system


async def open_confirmation(registry, system):
    ctx = KeyboardContext()
    ctx.dialog.data['breadcrumbs'] = ['main', 'settings']
    frame = await press(registry, ctx, '❗ Reboot', system=system)
    return ctx, frame


async def test_reboot_button_only_opens_the_confirmation(registry, system):
    ctx, frame = await open_confirmation(registry, system)

    assert ctx.dialog.data['breadcrumbs'] == ['main', 'settings', 'reboot_confirm']
    assert frame.text.startswith('❗ Reboot the server?')
    assert labels(frame) == ['❗ Yes, reboot', '✖️ Cancel']
    system.get_exec_result.assert_not_awaited()


async def test_cancel_goes_back_without_rebooting(registry, system):
    ctx, _ = await open_confirmation(registry, system)

    await press(registry, ctx, '✖️ Cancel', system=system)

    assert ctx.dialog.data['breadcrumbs'] == ['main', 'settings']
    system.get_exec_result.assert_not_awaited()


async def test_confirm_reboots_once_and_goes_back_to_settings(registry, system):
    ctx, _ = await open_confirmation(registry, system)

    frame = await press(registry, ctx, '❗ Yes, reboot', system=system)

    system.get_exec_result.assert_awaited_once()
    assert system.get_exec_result.call_args.args == ('reboot',)
    assert ctx.dialog.data['breadcrumbs'] == ['main', 'settings']
    assert '❗ Reboot' in labels(frame)
