"""watchterm command line interface.

Usage::

    watchterm run script.py [script args...] [options]
    watchterm run -m package.module [args...]
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import runpy
import sys
from typing import List, Optional

from ._version import __version__
from .context import WatchSession, set_current_session


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="watchterm",
        description=(
            "Real-time terminal performance monitoring for Python: live CPU/memory "
            "dashboard, bottleneck heatmap and exportable summary reports."
        ),
        epilog=(
            "examples:\n"
            "  watchterm run pipeline.py --export report.json\n"
            "  watchterm run --interval 0.5 -m mypkg.benchmark\n\n"
            "watchterm recognizes its own flags on either side of the script path; "
            "unknown flags are passed to the script. Use ' -- ' to forward "
            "flags that clash with watchterm's."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--version", action="version", version=f"watchterm {__version__}"
    )
    sub = parser.add_subparsers(dest="command", metavar="command")
    run = sub.add_parser(
        "run", help="run a script or module under the watchterm monitor"
    )
    run.add_argument("target", nargs="?", help="path to the .py script to run")
    run.add_argument(
        "-m",
        "--module",
        dest="module",
        help="run an importable module instead of a file (like python -m)",
    )
    run.add_argument(
        "--interval",
        type=float,
        default=0.25,
        help="sampling interval in seconds (default: 0.25)",
    )
    run.add_argument(
        "--no-heatmap", action="store_true", help="disable line-level time tracing"
    )
    run.add_argument(
        "--no-mem", action="store_true", help="disable tracemalloc memory tracking"
    )
    run.add_argument(
        "--no-children",
        action="store_true",
        help="do not sum CPU/memory of child processes",
    )
    run.add_argument(
        "--no-ui",
        action="store_true",
        help="headless mode: no dashboard, summary report only",
    )
    run.add_argument(
        "--export",
        metavar="FILE",
        help="write the summary report to FILE (.json or .csv)",
    )
    run.add_argument(
        "args",
        nargs=argparse.REMAINDER,
        metavar="args",
        help="arguments forwarded to the script",
    )
    return parser


_VALUE_OPTS = {"-m", "--module", "--interval", "--export"}
_FLAG_OPTS = {"--no-heatmap", "--no-mem", "--no-children", "--no-ui", "-h", "--help"}


def _split_run_args(tokens: List[str]) -> tuple:
    """Split ``run`` arguments into watchterm options and script tokens.

    Known watchterm options are recognized on *either* side of the script path;
    unknown options are forwarded to the script. ``--`` forces everything after
    it to be forwarded verbatim.
    """
    pre: List[str] = []
    tail: List[str] = []
    i = 0
    passthrough = False
    while i < len(tokens):
        tok = tokens[i]
        if not passthrough:
            if tok == "--":
                passthrough = True
                i += 1
                continue
            if tok in _FLAG_OPTS:
                pre.append(tok)
                i += 1
                continue
            if tok in _VALUE_OPTS:
                pre.append(tok)
                i += 1
                if i < len(tokens):
                    pre.append(tokens[i])
                    i += 1
                continue
            if tok.startswith("--") and "=" in tok:
                pre.append(tok)
                i += 1
                continue
            # positional target or unknown option: forward from here on
        tail.append(tok)
        i += 1
    return pre, tail


def _run(ns: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    if bool(ns.target) == bool(ns.module):
        parser.error("run needs exactly one of a script path or -m MODULE")

    if ns.module:
        spec = importlib.util.find_spec(ns.module)
        if spec is None or not spec.origin or not spec.origin.endswith(".py"):
            parser.error(f"cannot find a Python source module named {ns.module!r}")
        target_file = os.path.abspath(spec.origin)
        label = f"-m {ns.module}"
        run_module = ns.module
    else:
        target_file = os.path.abspath(ns.target)
        if not os.path.isfile(target_file):
            parser.error(f"script not found: {ns.target}")
        label = os.path.basename(target_file)
        run_module = None

    # Make the script's directory importable and rebuild argv for the script.
    sys.path.insert(0, os.path.dirname(target_file))
    sys.argv = [target_file] + list(ns.args)

    code = 0
    try:
        with WatchSession(
            label=label,
            interval=ns.interval,
            heatmap=not ns.no_heatmap,
            trace_mem=not ns.no_mem,
            ui=False if ns.no_ui else None,
            export=ns.export,
            heatmap_files=[target_file],
            include_children=not ns.no_children,
        ) as session:
            set_current_session(session)
            try:
                if run_module:
                    runpy.run_module(run_module, run_name="__main__", alter_sys=True)
                else:
                    runpy.run_path(target_file, run_name="__main__")
            finally:
                set_current_session(None)
    except KeyboardInterrupt:
        # Session has already printed/exported the report during unwinding.
        code = 130
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
    return code


def main(argv: Optional[List[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = _build_parser()
    if argv and argv[0] == "run":
        pre, tail = _split_run_args(argv[1:])
        module_mode = any(
            tok in ("-m", "--module") or tok.startswith("--module=") for tok in pre
        )
        target_tokens = [] if module_mode else tail[:1]
        ns = parser.parse_args(["run", *pre, *target_tokens])
        ns.args = list(tail) if module_mode else list(tail[1:])
        return _run(ns, parser)
    ns = parser.parse_args(argv)
    if ns.command == "run":
        return _run(ns, parser)
    parser.print_help()
    return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
