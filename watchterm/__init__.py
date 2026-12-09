"""watchterm — real-time, zero-config performance monitoring in the terminal.

Quickstart::

    from watchterm import watch

    @watch                      # opens a live dashboard while my_pipeline runs
    def my_pipeline():
        ...

Or run a whole script from the command line::

    watchterm run my_script.py --export report.json
"""
from ._version import __version__
from .context import WatchSession
from .watch import watch

__all__ = ["watch", "WatchSession", "__version__"]
