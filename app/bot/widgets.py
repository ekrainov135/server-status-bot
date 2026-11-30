"""This bot's own widgets. Generic ones (navigation, locale switch) live in
`lib.aiogram_keyboard.widgets`."""

from typing import Any, cast

from app.system import SystemManager, is_active
from lib.aiogram_keyboard.components.widget import Button, ButtonSpec, Widget
from lib.aiogram_keyboard.models import Dialog, WidgetCtx
from lib.aiogram_keyboard.widgets import navigate


class CommandExecWidget(Button):
    """Button that runs a registered system command on push.

    `navigate_to`: a screen to go to once the command has run (e.g. back
    from a confirmation screen); nothing changes when the command raises.

    Note: any constructor kwargs not consumed here (including
    `label_key`/`value`) are stored and forwarded as-is to the target
    handler's call, so handlers must accept `**kwargs`.
    """

    def __init__(
        self,
        *args: Any,
        show_alert: bool = False,
        navigate_to: str | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        self._kwargs = kwargs
        self.show_alert = show_alert
        self.navigate_to = navigate_to

    async def on_push(
        self,
        button_id: int,
        widget_ctx: WidgetCtx,
        dialog_ctx: Dialog,
        **kwargs: Any,
    ) -> str | None:
        system_manager = cast(SystemManager, kwargs['system'])
        result = await system_manager.get_exec_result(self._value, **self._kwargs)
        if self.show_alert:
            dialog_ctx.data['show_alert'] = True
        if self.navigate_to is not None:
            navigate(dialog_ctx, self.navigate_to)
        return result


class ServiceManager(Widget):
    """One row per system service: its name, start/restart, stop."""

    def __init__(self, name: str) -> None:
        self._name = name

    async def _build_specs(
        self,
        strings: dict[str, str],
        widget_ctx: WidgetCtx,
        dialog_ctx: Dialog,
        **deps: Any,
    ) -> list[list[ButtonSpec]]:
        start_or_restart = 'restart' if await is_active(self._name) else 'start'

        return [
            [
                ButtonSpec(
                    label=strings.get(self._name, self._name),
                    button_id=0,
                    action='info',
                    value=self._name,
                ),
                ButtonSpec(
                    label=strings[start_or_restart],
                    button_id=1,
                    action=start_or_restart,
                    value=self._name,
                ),
                ButtonSpec(
                    label=strings['stop'],
                    button_id=2,
                    action='stop',
                    value=self._name,
                ),
            ]
        ]

    async def on_info(
        self,
        button_id: int,
        widget_ctx: WidgetCtx,
        dialog_ctx: Dialog,
        **kwargs: Any,
    ) -> None:
        pass

    async def on_start(
        self,
        button_id: int,
        widget_ctx: WidgetCtx,
        dialog_ctx: Dialog,
        **kwargs: Any,
    ) -> None:
        system_manager = cast(SystemManager, kwargs['system'])
        await system_manager.service(self._name).start()

    async def on_restart(
        self,
        button_id: int,
        widget_ctx: WidgetCtx,
        dialog_ctx: Dialog,
        **kwargs: Any,
    ) -> None:
        system_manager = cast(SystemManager, kwargs['system'])
        await system_manager.service(self._name).restart()

    async def on_stop(
        self,
        button_id: int,
        widget_ctx: WidgetCtx,
        dialog_ctx: Dialog,
        **kwargs: Any,
    ) -> None:
        system_manager = cast(SystemManager, kwargs['system'])
        await system_manager.service(self._name).stop()
