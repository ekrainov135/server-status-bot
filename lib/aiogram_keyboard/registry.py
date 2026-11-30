"""Screens built from Jinja2-templated YAML config: the core of a config-driven bot."""

from __future__ import annotations

import importlib
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, cast

import jinja2
import yaml

from .components.header import EMPTY_TEXT, Header, HeaderFn
from .components.widget import Widget
from .keyboards.inline import InlineKeyboard
from .models import KeyboardCD, KeyboardContext, KeyboardFrame
from .widgets import Transition

# Dialog keys the engine itself manages.
BREADCRUMBS = 'breadcrumbs'
SCREEN = 'screen'


class StaleCallbackError(LookupError):
    """A button press that does not match the screen currently rendered
    (an old message, a changed config, a context lost on restart)."""


def _load_attr(class_path: str) -> Any:
    module_path, class_name = class_path.rsplit('.', 1)
    module = importlib.import_module(module_path)
    return getattr(module, class_name)


class AppRegistry:
    """Builds bot screens from Jinja2-templated YAML config.

    Screens and navigation are declared in `nav_config`, headers in
    `header_config`, and widget instances (by dotted class path) in
    `widgets_config`. A cell name prefixed with `widget__` is
    instantiated from `widgets_config`; any other name becomes a
    `transition_cls` (by default `Transition`) to that screen. A header
    is either `text: <string key>` or `callable: <name>`, looked up in
    `header_handlers`; header callables may be async and get the
    application dependencies passed to `render`.

    `vars_hook(ctx)` supplies the template variables and must include
    `lang`, the key into `locales`.
    """

    WIDGET_PREFIX = 'widget__'

    def __init__(
        self,
        nav_config: str | Path,
        header_config: str | Path,
        widgets_config: str | Path,
        locales: dict[str, dict[str, str]],
        vars_hook: Callable[[KeyboardContext], dict[str, Any]],
        *,
        header_handlers: Mapping[str, HeaderFn] | None = None,
        transition_cls: type[Widget] = Transition,
        root_screen: str = 'main',
    ) -> None:
        self._nav_template = jinja2.Template(Path(nav_config).read_text(encoding='utf-8'))
        self._header_template = jinja2.Template(Path(header_config).read_text(encoding='utf-8'))
        self._widgets_template = jinja2.Template(Path(widgets_config).read_text(encoding='utf-8'))

        self._locales = locales
        self._vars_hook = vars_hook
        self._header_handlers = dict(header_handlers or {})
        self._transition_cls = transition_cls
        self.root_screen = root_screen

    # ------------------------------------------------------------------
    # Internal builders
    # ------------------------------------------------------------------

    def _instantiate_cell(
        self, cell: str, raw_widgets: dict | None = None, render_vars: dict | None = None
    ) -> Widget:
        """Instantiate the widget (or transition) for a single nav cell.

        Exactly one of `raw_widgets` (already-parsed config) or
        `render_vars` (used to render `widgets_config` on demand) must be
        given, depending on whether the caller already has parsed config.
        """

        if raw_widgets is None and render_vars is None:
            raise AttributeError('either raw_widgets or render_vars is required')

        if cell.startswith(self.WIDGET_PREFIX):
            if render_vars:
                widgets_rendered = self._widgets_template.render(**render_vars)
                raw_widgets = yaml.safe_load(widgets_rendered) or {}

            widget_conf = dict(cast(dict[str, Any], raw_widgets)[cell])
            cls = cast(type[Widget], _load_attr(widget_conf.pop('class')))
            return cls(**widget_conf)
        else:
            return self._transition_cls(value=cell)  # type: ignore[call-arg]

    def _screen_rows(self, render_vars: dict[str, Any], kb_name: str) -> list[list[str]]:
        nav_rendered = self._nav_template.render(**render_vars)
        rows = (yaml.safe_load(nav_rendered) or {}).get(kb_name)
        if rows is None:
            raise KeyError(f'unknown screen {kb_name!r}')
        return cast(list[list[str]], rows)

    def _build_widget(
        self,
        widget_id: int,
        render_vars: dict[str, Any],
        kb_name: str,
    ) -> Widget:
        flat_cells = [cell for row in self._screen_rows(render_vars, kb_name) for cell in row]
        cell = flat_cells[widget_id]

        return self._instantiate_cell(cell, render_vars=render_vars)

    def _build_header(self, render_vars: dict[str, Any], kb_name: str) -> Header:
        header_rendered = self._header_template.render(**render_vars)
        kb_text_data = (yaml.safe_load(header_rendered) or {}).get(kb_name) or {}
        if 'callable' in kb_text_data:
            name = kb_text_data['callable']
            if name not in self._header_handlers:
                raise KeyError(f'unknown header callable {name!r}')
            return Header(fn=self._header_handlers[name])
        if 'text' in kb_text_data:
            return Header(text=kb_text_data['text'])
        return Header(text=EMPTY_TEXT)

    def _build_keyboard(self, render_vars: dict[str, Any], kb_name: str) -> InlineKeyboard:
        kb_rows = self._screen_rows(render_vars, kb_name)
        kb_header = self._build_header(render_vars, kb_name)

        widgets_rendered = self._widgets_template.render(**render_vars)
        raw_widgets: dict[str, Any] = yaml.safe_load(widgets_rendered) or {}

        markup_rows: list[list[Widget]] = []
        for row_cells in kb_rows:
            row: list[Widget] = []
            for cell in row_cells:
                widget = self._instantiate_cell(cell, raw_widgets=raw_widgets)
                row.append(widget)
            markup_rows.append(row)

        return InlineKeyboard(
            header=kb_header,
            widgets=markup_rows,
        )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def validate(self, render_vars: dict[str, Any]) -> None:
        """Instantiate every widget and header on every screen once, eagerly.

        Fails fast at startup with a clear error instead of failing when a
        specific button is pressed. Call once after construction with
        `render_vars` representative of a real session (e.g. default lang
        and the actually detected services).
        """

        nav_rendered = self._nav_template.render(**render_vars)
        screens: dict[str, list[list[str]]] = yaml.safe_load(nav_rendered) or {}
        if self.root_screen not in screens:
            raise RuntimeError(f'Root screen {self.root_screen!r} is not declared')
        if render_vars.get('lang') not in self._locales:
            raise RuntimeError(f'No strings for language {render_vars.get("lang")!r}')

        for kb_name in screens:
            try:
                self._build_keyboard(render_vars, kb_name)
            except Exception as exc:
                raise RuntimeError(f"Invalid config for screen '{kb_name}': {exc}") from exc

    def current_screen(self, ctx: KeyboardContext) -> str:
        breadcrumbs = ctx.dialog.data.get(BREADCRUMBS) or [self.root_screen]
        return cast(str, breadcrumbs[-1])

    async def dispatch(
        self,
        cb_data: KeyboardCD,
        ctx: KeyboardContext,
        **deps: Any,
    ) -> Any:
        """Route a button press to its widget's `on_<action>` handler.

        Raises `StaleCallbackError` when the press does not belong to the
        screen last rendered into `ctx`.
        """
        kb_name = self.current_screen(ctx)
        widget_ctx = ctx.widgets.get(cb_data.widget_id)
        if ctx.dialog.data.get(SCREEN) != kb_name or widget_ctx is None:
            raise StaleCallbackError(f'no widget {cb_data.widget_id} on screen {kb_name!r}')
        button = widget_ctx.button_cb.get(cb_data.button_id)
        if button is None:
            raise StaleCallbackError(f'no button {cb_data.button_id} on widget {cb_data.widget_id}')
        try:
            widget = self._build_widget(cb_data.widget_id, self._vars_hook(ctx), kb_name)
        except (KeyError, IndexError) as exc:
            raise StaleCallbackError(str(exc)) from exc
        return await widget.dispatch(
            button.action,
            cb_data.button_id,
            widget_ctx,
            ctx.dialog,
            **deps,
        )

    async def render(self, ctx: KeyboardContext, **deps: Any) -> KeyboardFrame:
        """Render the current screen. Widget state from another screen is
        dropped first, so widget ids never leak state between screens."""
        vars_hook = self._vars_hook(ctx)
        kb_name = self.current_screen(ctx)
        if ctx.dialog.data.get(SCREEN) != kb_name:
            ctx.widgets.clear()
            ctx.dialog.data[SCREEN] = kb_name
        keyboard = self._build_keyboard(vars_hook, kb_name)
        strings = self._locales[vars_hook['lang']]
        return await keyboard.render(ctx, strings, **deps)
