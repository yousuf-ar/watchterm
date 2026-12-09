"""Opt-in watchterm monitoring for a pytest session."""
from __future__ import annotations

import pytest

from .context import WatchSession


def pytest_addoption(parser):
    group = parser.getgroup("watchterm", "Watchterm profiling")
    group.addoption(
        "--watchterm",
        action="store_true",
        help="monitor pytest resource usage and print a summary",
    )
    group.addoption(
        "--watchterm-export",
        metavar="FILE",
        help="monitor pytest and export the summary to FILE (.json or .csv)",
    )


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_cmdline_main(config):
    export = config.getoption("watchterm_export")
    if not config.getoption("watchterm") and export is None:
        yield
        return

    with WatchSession(
        label="pytest",
        heatmap=False,
        ui=None if config.getoption("capture") == "no" else False,
        export=export,
    ):
        yield
