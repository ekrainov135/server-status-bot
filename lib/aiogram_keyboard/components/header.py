import inspect
from collections.abc import Awaitable, Callable
from typing import Any

from ..models import Dialog

EMPTY_TEXT = chr(12644) * 10

# A header callable: `fn(strings, dialog, **deps)`, plain or async.
HeaderFn = Callable[..., str | Awaitable[str]]


class Header:
    """Renders a keyboard screen's header text.

    Configured with either a static string key looked up in `strings`,
    or a callable for dynamic content (e.g. live system info). The
    callable may be a plain function or a coroutine function; it is
    called as `fn(strings, dialog, **deps)`, where `deps` are the
    application dependencies passed to `AppRegistry.render`. Falls back
    to an invisible placeholder (`EMPTY_TEXT`) since Telegram messages
    cannot have empty text.
    """

    def __init__(
        self,
        text: str | None = None,
        fn: HeaderFn | None = None,
    ) -> None:
        if (text is None) == (fn is None):
            raise ValueError('Header needs exactly one of `text` or `fn`')
        self._text = text
        self._fn = fn

    async def render(
        self,
        strings: dict[str, str],
        dialog_ctx: Dialog,
        **deps: Any,
    ) -> str:
        if self._fn is not None:
            result = self._fn(strings, dialog_ctx, **deps)
            if inspect.isawaitable(result):
                result = await result
            return result or EMPTY_TEXT
        text = self._text or ''
        return strings.get(text, text) or EMPTY_TEXT
