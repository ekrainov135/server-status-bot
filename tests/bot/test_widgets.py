"""Tests for this bot's own widgets in `app.bot.widgets`.

`is_active` is patched at its usage site (`app.bot.widgets.is_active`,
imported via `from app.system import ... is_active`) rather than at its
definition site, per the standard "patch where it's looked up" rule.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.bot.widgets import CommandExecWidget, ServiceManager
from lib.aiogram_keyboard.models import Dialog, WidgetCtx

STRINGS = {'start': 'Start', 'restart': 'Restart', 'stop': 'Stop'}


class TestCommandExecWidgetOnPush:
    async def test_forwards_the_configured_value_as_the_callable_name(self):
        widget = CommandExecWidget(value='uptime', label_key='check_uptime')
        system_manager = AsyncMock()
        system_manager.get_exec_result.return_value = '1 day, 2:00:00'

        result = await widget.on_push(0, WidgetCtx(), Dialog(data={}), system=system_manager)

        assert result == '1 day, 2:00:00'
        callable_name = system_manager.get_exec_result.call_args.args[0]
        assert callable_name == 'uptime'

    async def test_sets_show_alert_flag_on_the_dialog_when_configured(self):
        widget = CommandExecWidget(value='uptime', show_alert=True)
        system_manager = AsyncMock()
        system_manager.get_exec_result.return_value = '1 day'
        dialog = Dialog(data={})

        await widget.on_push(0, WidgetCtx(), dialog, system=system_manager)

        assert dialog.data['show_alert'] is True

    async def test_does_not_set_show_alert_flag_by_default(self):
        widget = CommandExecWidget(value='uptime')
        system_manager = AsyncMock()
        system_manager.get_exec_result.return_value = '1 day'
        dialog = Dialog(data={})

        await widget.on_push(0, WidgetCtx(), dialog, system=system_manager)

        assert 'show_alert' not in dialog.data

    async def test_extra_constructor_kwargs_leak_through_to_the_target_handler(self):
        widget = CommandExecWidget(
            value='status_summary', label_key='check_network', name='network'
        )
        system_manager = AsyncMock()
        system_manager.get_exec_result.return_value = 'ok'

        await widget.on_push(0, WidgetCtx(), Dialog(data={}), system=system_manager)

        _, forwarded_kwargs = system_manager.get_exec_result.call_args
        assert forwarded_kwargs == {
            'label_key': 'check_network',
            'value': 'status_summary',
            'name': 'network',
        }


class TestServiceManagerBuildSpecs:
    @patch('app.bot.widgets.is_active')
    async def test_offers_restart_when_the_service_is_currently_active(self, mock_is_active):
        mock_is_active.return_value = True
        widget = ServiceManager(name='nginx')

        specs = await widget._build_specs(
            strings=STRINGS, widget_ctx=WidgetCtx(), dialog_ctx=Dialog()
        )

        assert [spec.action for spec in specs[0]] == ['info', 'restart', 'stop']
        mock_is_active.assert_called_once_with('nginx')

    @patch('app.bot.widgets.is_active')
    async def test_offers_start_when_the_service_is_currently_inactive(self, mock_is_active):
        mock_is_active.return_value = False
        widget = ServiceManager(name='nginx')

        specs = await widget._build_specs(
            strings=STRINGS, widget_ctx=WidgetCtx(), dialog_ctx=Dialog()
        )

        assert [spec.action for spec in specs[0]] == ['info', 'start', 'stop']

    @patch('app.bot.widgets.is_active')
    async def test_every_button_carries_the_service_name_as_its_value(self, mock_is_active):
        mock_is_active.return_value = False
        widget = ServiceManager(name='nginx')

        specs = await widget._build_specs(
            strings=STRINGS, widget_ctx=WidgetCtx(), dialog_ctx=Dialog()
        )

        assert all(spec.value == 'nginx' for spec in specs[0])


class TestServiceManagerActions:
    async def test_on_start_delegates_to_system_manager_service(self):
        widget = ServiceManager(name='nginx')
        system_manager = MagicMock()
        system_manager.service.return_value.start = AsyncMock()

        await widget.on_start(1, WidgetCtx(), Dialog(), system=system_manager)

        system_manager.service.assert_called_once_with('nginx')
        system_manager.service.return_value.start.assert_awaited_once()

    async def test_on_restart_delegates_to_system_manager_service(self):
        widget = ServiceManager(name='fail2ban')
        system_manager = MagicMock()
        system_manager.service.return_value.restart = AsyncMock()

        await widget.on_restart(1, WidgetCtx(), Dialog(), system=system_manager)

        system_manager.service.assert_called_once_with('fail2ban')
        system_manager.service.return_value.restart.assert_awaited_once()

    async def test_on_stop_delegates_to_system_manager_service(self):
        widget = ServiceManager(name='ufw')
        system_manager = MagicMock()
        system_manager.service.return_value.stop = AsyncMock()

        await widget.on_stop(1, WidgetCtx(), Dialog(), system=system_manager)

        system_manager.service.assert_called_once_with('ufw')
        system_manager.service.return_value.stop.assert_awaited_once()

    async def test_on_info_is_a_no_op(self):
        widget = ServiceManager(name='nginx')
        system_manager = MagicMock()

        result = await widget.on_info(0, WidgetCtx(), Dialog(), system=system_manager)

        assert result is None
        system_manager.service.assert_not_called()


class TestCommandExecWidgetNavigateTo:
    async def test_goes_to_the_screen_after_the_command(self):
        widget = CommandExecWidget(value='reboot', navigate_to='settings')
        system_manager = AsyncMock()
        dialog = Dialog(data={'breadcrumbs': ['main', 'settings', 'reboot_confirm']})

        await widget.on_push(0, WidgetCtx(), dialog, system=system_manager)

        assert dialog.data['breadcrumbs'] == ['main', 'settings']
        args, kwargs = system_manager.get_exec_result.call_args
        assert args == ('reboot',) and 'navigate_to' not in kwargs

    async def test_stays_when_the_command_fails(self):
        widget = CommandExecWidget(value='reboot', navigate_to='settings')
        system_manager = AsyncMock()
        system_manager.get_exec_result.side_effect = RuntimeError('no permission')
        dialog = Dialog(data={'breadcrumbs': ['main', 'settings', 'reboot_confirm']})

        with pytest.raises(RuntimeError):
            await widget.on_push(0, WidgetCtx(), dialog, system=system_manager)

        assert dialog.data['breadcrumbs'] == ['main', 'settings', 'reboot_confirm']

    async def test_without_navigate_to_the_screen_does_not_change(self):
        widget = CommandExecWidget(value='uptime')
        dialog = Dialog(data={'breadcrumbs': ['main', 'status']})

        await widget.on_push(0, WidgetCtx(), dialog, system=AsyncMock())

        assert dialog.data['breadcrumbs'] == ['main', 'status']
