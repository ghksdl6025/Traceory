import asyncio
from collections.abc import Coroutine
from typing import Any


# The desktop server is a single process. If execution moves to distributed workers,
# replace this registry with that worker system's native cancellation control.
_active_tasks: dict[str, asyncio.Task[object]] = {}


def register_run_task(run_id: str) -> None:
    task = asyncio.current_task()
    if task is not None:
        _active_tasks[run_id] = task


def schedule_run_task(run_id: str, coroutine: Coroutine[Any, Any, None]) -> None:
    task = asyncio.create_task(coroutine)
    _active_tasks[run_id] = task


def unregister_run_task(run_id: str) -> None:
    _active_tasks.pop(run_id, None)


def cancel_run_task(run_id: str) -> bool:
    task = _active_tasks.get(run_id)
    if task is None or task.done():
        return False
    task.cancel()
    return True
