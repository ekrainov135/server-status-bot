"""Generic widgets every config-driven bot needs: navigation and locale switching."""

from typing import Any

from .components.widget import Button
from .models import Dialog, WidgetCtx


def navigate(dialog_ctx: Dialog, screen: str) -> None:
    """Go to `screen` the way a browser goes back: if it is already in the
    breadcrumb trail, drop everything after it; otherwise push it."""
    breadcrumbs: list[str] = dialog_ctx.data.setdefault('breadcrumbs', [])
    if screen in breadcrumbs:
        dialog_ctx.data['breadcrumbs'] = breadcrumbs[: breadcrumbs.index(screen) + 1]
    else:
        breadcrumbs.append(screen)


class Transition(Button):
    """Navigates to another screen, mimicking browser-style back
    navigation.

    If the target screen is already in the breadcrumb trail, navigates
    back to it (truncating everything after); otherwise pushes it as a
    new screen.
    """

    async def on_push(
        self,
        button_id: int,
        widget_ctx: WidgetCtx,
        dialog_ctx: Dialog,
        **kwargs: Any,
    ) -> None:
        navigate(dialog_ctx, self._value)


class SwitchLocale(Button):
    """Cycles the dialog language through `langs`; the button shows the
    language a push switches to."""

    def __init__(
        self,
        value: str,
        label_key: str | None = None,
        langs: list[str] | None = None,
        *args: Any,
        **kwargs: Any,
    ) -> None:
        self._langs = langs or []
        super().__init__(self._next_lang(value), label_key, *args, **kwargs)

    def _next_lang(self, lang: str) -> str:
        idx = self._langs.index(lang)
        return self._langs[idx + 1] if idx < len(self._langs) - 1 else self._langs[0]

    async def on_push(
        self,
        button_id: int,
        widget_ctx: WidgetCtx,
        dialog_ctx: Dialog,
        **kwargs: Any,
    ) -> None:
        dialog_ctx.data['lang'] = self._value
        widget_ctx.button_cb[button_id].value = self._value = self._next_lang(self._value)
