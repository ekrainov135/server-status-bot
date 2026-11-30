from typing import Any

from aiogram.types import InlineKeyboardMarkup

from ..models import KeyboardContext, KeyboardFrame, WidgetCtx
from .base import BaseKeyboard


class InlineKeyboard(BaseKeyboard):
    async def render(
        self,
        context: KeyboardContext,
        strings: dict[str, str],
        **deps: Any,
    ) -> KeyboardFrame:
        """Build the keyboard markup and header text for the current screen.

        Widgets sharing a row only contribute their first button row to
        the merged row; producing multiple rows is only possible when a
        widget is alone in its `row_group`. `deps` are handed to every
        widget and to the header.
        """

        all_rows = []
        widget_id = 0

        for row_group in self._widgets:
            if len(row_group) == 1:
                # Single widget — may produce multiple button rows
                widget = row_group[0]
                widget_ctx = context.widgets.setdefault(widget_id, WidgetCtx())
                button_rows = await widget.render(
                    widget_id, strings, widget_ctx, context.dialog, **deps
                )
                all_rows.extend(button_rows)
                widget_id += 1
            else:
                # Multiple widgets — merge their first rows into one keyboard row
                merged = []
                for widget in row_group:
                    widget_ctx = context.widgets.setdefault(widget_id, WidgetCtx())
                    button_rows = await widget.render(
                        widget_id, strings, widget_ctx, context.dialog, **deps
                    )
                    merged.extend(button_rows[0])
                    widget_id += 1
                all_rows.append(merged)

        header = await self._header.render(strings, context.dialog, **deps)

        return KeyboardFrame(
            text=header,
            markup=InlineKeyboardMarkup(inline_keyboard=all_rows),
            context=context,
        )
