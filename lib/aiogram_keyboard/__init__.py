"""A config-driven single-message menu engine for aiogram 3.

Screens, buttons and headers come from Jinja2/YAML config (`AppRegistry`);
widgets react to presses through `on_<action>` methods; application
objects reach headers and widgets as `**deps`. Nothing here depends on
the application using it.
"""

from .components.header import EMPTY_TEXT, Header, HeaderFn
from .components.widget import Button, ButtonSpec, Widget
from .locales import load_locales, merge_with_concat
from .middleware import ChatAccessMiddleware
from .models import Dialog, KeyboardCD, KeyboardContext, KeyboardFrame, WidgetCtx
from .registry import AppRegistry, StaleCallbackError
from .routers import make_router
from .runner import LongPollingController
from .widgets import SwitchLocale, Transition

__all__ = [
    'EMPTY_TEXT',
    'AppRegistry',
    'Button',
    'ButtonSpec',
    'ChatAccessMiddleware',
    'Dialog',
    'Header',
    'HeaderFn',
    'KeyboardCD',
    'KeyboardContext',
    'KeyboardFrame',
    'LongPollingController',
    'StaleCallbackError',
    'SwitchLocale',
    'Transition',
    'Widget',
    'WidgetCtx',
    'load_locales',
    'make_router',
    'merge_with_concat',
]
