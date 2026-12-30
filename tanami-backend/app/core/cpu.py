"""CPU-heavy work off the event loop.

Argon2 and Pillow take tens to hundreds of milliseconds and release the GIL.
Run inline, one sign-in or one photo would stall every other request in the
process. The pool is small on purpose: each Argon2 hash holds 64 MiB, so an
unbounded pool would trade a slow login for an out-of-memory kill.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from functools import partial

_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="cpu")


async def run_cpu[**P, T](func: Callable[P, T], *args: P.args, **kwargs: P.kwargs) -> T:
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(_pool, partial(func, *args, **kwargs))
