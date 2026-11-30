"""Tests for `lib.aiogram_keyboard.runner.LongPollingController`.

`Dispatcher.start_polling`/`stop_polling` are replaced with fakes: no
network, no real Telegram. What is checked is the lifecycle -- who owns
the signals, how an embedded bot stops, and that a failing start is
retried instead of raised.
"""

import asyncio

from aiogram import Bot

from lib.aiogram_keyboard.runner import LongPollingController

TOKEN = '123456:' + 'A' * 35


class FakePolling:
    def __init__(self, fail_times: int = 0) -> None:
        self.calls: list[dict] = []
        self.fail_times = fail_times
        self.running = asyncio.Event()
        self._stop = asyncio.Event()

    async def start_polling(self, *bots, **kwargs) -> None:
        self.calls.append(kwargs)
        if self.fail_times > 0:
            self.fail_times -= 1
            raise RuntimeError('Telegram unreachable')
        self.running.set()
        await self._stop.wait()

    async def stop_polling(self) -> None:
        if not self.running.is_set():
            raise RuntimeError('Polling is not started')
        self._stop.set()


def make_controller(fake: FakePolling) -> LongPollingController:
    controller = LongPollingController(bot=Bot(token=TOKEN), routers=[])
    controller.dp.start_polling = fake.start_polling  # type: ignore[method-assign]
    controller.dp.stop_polling = fake.stop_polling  # type: ignore[method-assign]
    return controller


async def test_standalone_run_lets_aiogram_handle_signals():
    fake = FakePolling()
    controller = make_controller(fake)
    task = asyncio.create_task(controller.run())
    await asyncio.wait_for(fake.running.wait(), 1)

    await fake.stop_polling()
    await asyncio.wait_for(task, 1)

    assert fake.calls[0]['handle_signals'] is True


async def test_embedded_run_stops_on_the_host_event_without_owning_signals():
    fake = FakePolling()
    stop = asyncio.Event()
    task = asyncio.create_task(make_controller(fake).run(stop))
    await asyncio.wait_for(fake.running.wait(), 1)

    stop.set()
    await asyncio.wait_for(task, 1)

    assert fake.calls == [fake.calls[0]] and fake.calls[0]['handle_signals'] is False


async def test_embedded_run_retries_a_failed_start_instead_of_raising():
    fake = FakePolling(fail_times=2)
    stop = asyncio.Event()
    task = asyncio.create_task(make_controller(fake).run(stop, retry_delay=0.01))
    await asyncio.wait_for(fake.running.wait(), 1)

    stop.set()
    await asyncio.wait_for(task, 1)

    assert len(fake.calls) == 3


async def test_embedded_run_stops_while_waiting_to_retry():
    fake = FakePolling(fail_times=100)
    stop = asyncio.Event()
    task = asyncio.create_task(make_controller(fake).run(stop, retry_delay=60))
    await asyncio.sleep(0.05)

    stop.set()
    await asyncio.wait_for(task, 1)

    assert len(fake.calls) == 1


async def test_embedded_run_set_before_start_returns_at_once():
    stop = asyncio.Event()
    stop.set()
    fake = FakePolling()

    await asyncio.wait_for(make_controller(fake).run(stop), 1)

    assert fake.calls == []
