from datetime import datetime, timedelta

import pytest

from interactions import BaseTrigger, CronTrigger, IntervalTrigger, OrTrigger, Task

__all__ = ()

LAST_CALL = datetime(2026, 1, 1, 12, 3, 20)


@pytest.mark.parametrize(
    ("interval", "expected"),
    [
        (IntervalTrigger(seconds=10), datetime(2026, 1, 1, 12, 3, 30)),
        (IntervalTrigger(minutes=5), datetime(2026, 1, 1, 12, 4)),
    ],
)
@pytest.mark.parametrize("cron_first", [True, False])
def test_or_trigger_with_cron_trigger(interval: IntervalTrigger, expected: datetime, cron_first: bool) -> None:
    cron = CronTrigger("* * * * *")
    trigger = OrTrigger(cron, interval) if cron_first else OrTrigger(interval, cron)
    for t in (cron, interval, trigger):
        t.last_call_time = LAST_CALL

    assert trigger.next_fire().astimezone() == expected.astimezone()


def test_or_trigger_reschedule_updates_sub_triggers() -> None:
    triggers = [IntervalTrigger(minutes=1), CronTrigger("* * * * *")]
    trigger = OrTrigger(*triggers)
    for t in (*triggers, trigger):
        t.last_call_time = LAST_CALL

    before = datetime.now()
    trigger.reschedule()

    assert all(t.last_call_time >= before for t in (*triggers, trigger))


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "trigger",
    [
        IntervalTrigger(minutes=1),
        CronTrigger("* * * * *"),
        OrTrigger(CronTrigger("* * * * *"), IntervalTrigger(minutes=5)),
    ],
)
async def test_delta_until_run(trigger: BaseTrigger) -> None:
    task = Task(lambda: None, trigger)
    task.start()
    try:
        assert timedelta(0) < task.delta_until_run <= timedelta(minutes=1)
    finally:
        task.stop()
