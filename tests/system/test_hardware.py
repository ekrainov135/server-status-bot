"""`get_cpu_load` samples for half a second; it must not block the event loop."""

import asyncio
import time
from unittest.mock import patch

from app.system.metrics import hardware


async def test_cpu_sampling_does_not_block_the_event_loop():
    def slow_cpu_percent(interval, percpu):
        time.sleep(0.3)
        return [10.0, 30.0]

    ticks = 0

    async def ticker():
        nonlocal ticks
        while True:
            await asyncio.sleep(0.01)
            ticks += 1

    task = asyncio.create_task(ticker())
    with patch.object(hardware.psutil, 'cpu_percent', slow_cpu_percent):
        result = await hardware.get_cpu_load()
    task.cancel()

    assert result == 'avg[20.0%] max[30.0%]'
    assert ticks >= 10  # the loop kept running during the 0.3 s sample
