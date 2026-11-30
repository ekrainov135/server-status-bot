import asyncio
import logging
from functools import partial

from aiogram import Bot

from app.settings import (
    CONF_DIR,
    DEFAULT_LANG,
    LOG_FORMAT,
    SERVICE_LIST,
    load_app_locales,
    load_settings,
)
from app.system import SystemManager, is_exists
from app.system.handlers import SYSTEM_HANDLERS
from lib.aiogram_keyboard import (
    AppRegistry,
    ChatAccessMiddleware,
    KeyboardContext,
    LongPollingController,
    make_router,
)


def nav_vars(ctx: KeyboardContext, services: list[str]) -> dict:
    return {
        'lang': ctx.dialog.data.get('lang', DEFAULT_LANG),
        'services': services,
    }


logger = logging.getLogger(__name__)


async def main() -> None:
    settings = load_settings()

    services = [service for service in SERVICE_LIST if await is_exists(service)]
    logger.info('Detected services: %s', services)

    vars_hook = partial(nav_vars, services=services)
    app_registry = AppRegistry(
        nav_config=CONF_DIR / 'nav.yaml.j2',
        header_config=CONF_DIR / 'header.yaml.j2',
        widgets_config=CONF_DIR / 'widgets.yaml.j2',
        locales=load_app_locales(),
        vars_hook=vars_hook,
        header_handlers=SYSTEM_HANDLERS,
    )
    app_registry.validate(vars_hook(KeyboardContext()))

    system_manager = SystemManager(services)

    controller = LongPollingController(
        bot=Bot(token=settings.token),
        routers=[make_router(app_registry, deps={'system': system_manager})],
        outer_middlewares=[ChatAccessMiddleware(settings.allowed_chats)],
    )

    await controller.run()


if __name__ == '__main__':
    logging.basicConfig(
        level=logging.INFO,
        format=LOG_FORMAT,
    )
    asyncio.run(main())
