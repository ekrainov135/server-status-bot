"""The real `data/bot/configs/*.yaml.j2` of this bot."""

from app.settings import CONF_DIR, LANGS, load_app_locales
from app.system.handlers import SYSTEM_HANDLERS
from lib.aiogram_keyboard.registry import AppRegistry


def test_real_config_is_valid():
    """Regression test for the real project config files.

    Unlike the engine's registry tests, which intentionally use toy configs
    to stay robust against unrelated content changes, this test targets the
    actual config files on purpose: its whole point is to catch typos in
    widget classes, label keys, header callables or screen names before
    they reach production.
    """

    app = AppRegistry(
        nav_config=CONF_DIR / 'nav.yaml.j2',
        header_config=CONF_DIR / 'header.yaml.j2',
        widgets_config=CONF_DIR / 'widgets.yaml.j2',
        locales=load_app_locales(),
        vars_hook=lambda ctx: {},  # not used by validate() directly
        header_handlers=SYSTEM_HANDLERS,
    )

    # Representative vars: every language plus a sample service list,
    # since the real list depends on what's installed on the host.
    for lang in LANGS:
        app.validate({'lang': lang, 'services': ['ufw', 'fail2ban', 'ssh', 'sftp']})
