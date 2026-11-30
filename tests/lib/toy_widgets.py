"""Widgets for the engine's own tests: no dependency on `app/*`."""

from typing import Any

from lib.aiogram_keyboard.components.widget import Button, ButtonSpec, Widget
from lib.aiogram_keyboard.models import Dialog, WidgetCtx


class EchoWidget(Button):
    """`on_push` returns `<value>:<deps['system']>`."""

    async def on_push(
        self, button_id: int, widget_ctx: WidgetCtx, dialog_ctx: Dialog, **deps: Any
    ) -> str:
        return f'{self._value}:{deps.get("system")}'


class CounterWidget(Widget):
    """Keeps a press counter in its widget state; the label shows it."""

    async def _build_specs(
        self, strings: dict[str, str], widget_ctx: WidgetCtx, dialog_ctx: Dialog, **deps: Any
    ) -> list[list[ButtonSpec]]:
        return [[ButtonSpec(f'n={widget_ctx.data.get("n", 0)}', 0, 'inc')]]

    async def on_inc(
        self, button_id: int, widget_ctx: WidgetCtx, dialog_ctx: Dialog, **deps: Any
    ) -> None:
        widget_ctx.data['n'] = widget_ctx.data.get('n', 0) + 1


class DepsLabelWidget(Widget):
    """Its label comes from `deps['label']`: checks deps reach `_build_specs`."""

    async def _build_specs(
        self, strings: dict[str, str], widget_ctx: WidgetCtx, dialog_ctx: Dialog, **deps: Any
    ) -> list[list[ButtonSpec]]:
        return [[ButtonSpec(str(deps.get('label')), 0, 'noop')]]
