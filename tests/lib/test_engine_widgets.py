"""Tests for the engine's generic widgets in `lib.aiogram_keyboard.widgets`."""

from lib.aiogram_keyboard.models import ButtonCallback, Dialog, WidgetCtx
from lib.aiogram_keyboard.widgets import SwitchLocale, Transition


class TestTransition:
    async def test_pushes_a_new_screen_onto_breadcrumbs(self):
        transition = Transition(value='services')
        dialog = Dialog(data={'breadcrumbs': ['main']})

        await transition.on_push(0, WidgetCtx(), dialog)

        assert dialog.data['breadcrumbs'] == ['main', 'services']

    async def test_returning_to_an_already_visited_screen_truncates_breadcrumbs(self):
        transition = Transition(value='main')
        dialog = Dialog(data={'breadcrumbs': ['main', 'services', 'settings']})

        await transition.on_push(0, WidgetCtx(), dialog)

        assert dialog.data['breadcrumbs'] == ['main']

    async def test_returning_to_a_middle_screen_drops_everything_after_it(self):
        transition = Transition(value='services')
        dialog = Dialog(data={'breadcrumbs': ['main', 'services', 'settings']})

        await transition.on_push(0, WidgetCtx(), dialog)

        assert dialog.data['breadcrumbs'] == ['main', 'services']

    async def test_navigating_to_the_current_screen_is_a_no_op(self):
        transition = Transition(value='main')
        dialog = Dialog(data={'breadcrumbs': ['main']})

        await transition.on_push(0, WidgetCtx(), dialog)

        assert dialog.data['breadcrumbs'] == ['main']

    async def test_a_dialog_without_breadcrumbs_gets_a_stack(self):
        transition = Transition(value='services')
        dialog = Dialog(data={})

        await transition.on_push(0, WidgetCtx(), dialog)

        assert dialog.data['breadcrumbs'] == ['services']


class TestSwitchLocale:
    def test_constructor_advances_past_the_given_language(self):
        widget = SwitchLocale(value='ru', langs=['ru', 'en'])

        assert widget._value == 'en'

    def test_constructor_wraps_around_after_the_last_language(self):
        widget = SwitchLocale(value='en', langs=['ru', 'en'])

        assert widget._value == 'ru'

    async def test_on_push_sets_dialog_lang_to_the_buttons_current_value(self):
        widget = SwitchLocale(value='ru', langs=['ru', 'en'])  # _value is now 'en'
        dialog = Dialog(data={})
        widget_ctx = WidgetCtx(button_cb={0: ButtonCallback(action='push', value='en')})

        await widget.on_push(0, widget_ctx, dialog)

        assert dialog.data['lang'] == 'en'

    async def test_on_push_advances_the_button_to_the_next_language(self):
        widget = SwitchLocale(value='ru', langs=['ru', 'en'])  # _value is now 'en'
        dialog = Dialog(data={})
        widget_ctx = WidgetCtx(button_cb={0: ButtonCallback(action='push', value='en')})

        await widget.on_push(0, widget_ctx, dialog)

        # Wrapped back around to 'ru' after 'en' (last in the list).
        assert widget._value == 'ru'
        assert widget_ctx.button_cb[0].value == 'ru'

    async def test_two_consecutive_pushes_cycle_through_all_languages(self):
        widget = SwitchLocale(value='ru', langs=['ru', 'en', 'de'])  # _value -> 'en'
        dialog = Dialog(data={})
        widget_ctx = WidgetCtx(button_cb={0: ButtonCallback(action='push', value='en')})

        await widget.on_push(0, widget_ctx, dialog)
        assert dialog.data['lang'] == 'en'
        assert widget._value == 'de'

        widget_ctx.button_cb[0] = ButtonCallback(action='push', value=widget._value)
        await widget.on_push(0, widget_ctx, dialog)
        assert dialog.data['lang'] == 'de'
        assert widget._value == 'ru'
