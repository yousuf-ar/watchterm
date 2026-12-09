"""The ``@watch`` decorator — one-line integration for any function.

Supported on plain functions, async functions and generators. When no
WatchSession is active on the current thread, the decorated call opens one
(owning the dashboard if possible); when called inside an existing session it
simply records its statistics into that session's report.
"""
from __future__ import annotations

import asyncio
import functools
import inspect
import time
from contextlib import nullcontext
from typing import Callable, Optional, Sequence, TypeVar

from .context import WatchSession, current_session
from .core.tracker import GLOBAL_TRACKER

F = TypeVar("F", bound=Callable)


def watch(
    _func: Optional[F] = None,
    *,
    interval: float = 0.25,
    heatmap: bool = True,
    trace_mem: bool = True,
    ui: Optional[bool] = None,
    export: Optional[str] = None,
    label: Optional[str] = None,
    heatmap_files: Optional[Sequence[str]] = None,
) -> F:
    """Decorate a function to monitor it in real time.

    Usage::

        @watch
        def my_pipeline(): ...

        @watch(interval=0.5, export="report.json", heatmap=False)
        def transform(rows): ...

    Args:
        interval: Sampling interval in seconds for the live dashboard.
        heatmap: Trace per-line wall time in the function's own file.
        trace_mem: Track tracemalloc heap numbers and per-line growth.
        ui: ``True`` forces the dashboard, ``False`` disables it, ``None`` auto.
        export: Optional ``.json``/``.csv`` path written when the call returns.
        label: Override the display name (defaults to the qualified function name).
        heatmap_files: Extra files to trace; defaults to the function's file.
    """

    def decorator(func: F) -> F:
        func_name = getattr(func, "__qualname__", getattr(func, "__name__", str(func)))
        func_module = getattr(func, "__module__", "")
        display_name = label or func_name
        code = getattr(func, "__code__", None)
        if heatmap_files:
            files: Optional[Sequence[str]] = list(heatmap_files)
        elif code is not None:
            files = [code.co_filename]
        else:
            files = None  # let the session infer from the stack
        session_kwargs = dict(
            label=display_name,
            interval=interval,
            heatmap=heatmap,
            trace_mem=trace_mem,
            ui=ui,
            export=export,
            heatmap_files=files,
        )

        def _record(t0: float, error: bool) -> None:
            GLOBAL_TRACKER.record(
                display_name, func_module, time.perf_counter() - t0, error=error
            )

        def _open_scope():
            """Own a session if none is active on this thread, else nest silently."""
            if current_session() is None:
                return WatchSession(**session_kwargs)
            return nullcontext()

        if inspect.isgeneratorfunction(func):

            @functools.wraps(func)
            def gwrapper(*args, **kwargs):
                with _open_scope():
                    t0 = time.perf_counter()
                    error = False
                    try:
                        yield from func(*args, **kwargs)
                    except BaseException:
                        error = True
                        raise
                    finally:
                        _record(t0, error)

            gwrapper.__watchterm__ = True  # type: ignore[attr-defined]
            return gwrapper  # type: ignore[return-value]

        if asyncio.iscoroutinefunction(func):

            @functools.wraps(func)
            async def awrapper(*args, **kwargs):
                with _open_scope():
                    t0 = time.perf_counter()
                    error = False
                    try:
                        return await func(*args, **kwargs)
                    except BaseException:
                        error = True
                        raise
                    finally:
                        _record(t0, error)

            awrapper.__watchterm__ = True  # type: ignore[attr-defined]
            return awrapper  # type: ignore[return-value]

        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            with _open_scope():
                t0 = time.perf_counter()
                error = False
                try:
                    return func(*args, **kwargs)
                except BaseException:
                    error = True
                    raise
                finally:
                    _record(t0, error)

        wrapper.__watchterm__ = True  # type: ignore[attr-defined]
        return wrapper  # type: ignore[return-value]

    if _func is not None:
        return decorator(_func)
    return decorator
