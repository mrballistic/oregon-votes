from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor
from typing import Any

WORKERS = 6


def run_all[T](function: Callable[..., T], calls: Sequence[tuple[Any, ...]]) -> list[T]:
    """Call a function once per set of arguments, in worker processes, and keep the order."""
    if len(calls) < 2:
        return [function(*arguments) for arguments in calls]
    with ProcessPoolExecutor(max_workers=min(WORKERS, len(calls))) as pool:
        jobs = [pool.submit(function, *arguments) for arguments in calls]
        return [job.result() for job in jobs]
