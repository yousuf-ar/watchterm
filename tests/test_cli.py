import csv
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXAMPLES = os.path.join(ROOT, "examples")


def _env():
    env = dict(os.environ)
    env["PYTHONPATH"] = ROOT + os.pathsep + env.get("PYTHONPATH", "")
    return env


def _cli(*args, timeout=180):
    return subprocess.run(
        [sys.executable, "-m", "watchterm.cli", *args],
        capture_output=True,
        text=True,
        env=_env(),
        cwd=ROOT,
        timeout=timeout,
    )


def test_cli_version():
    from watchterm import __version__

    proc = _cli("--version")
    assert proc.returncode == 0, proc.stderr
    assert __version__ in proc.stdout
    assert "watchterm" in proc.stdout


def test_cli_run_requires_target():
    proc = _cli("run")
    assert proc.returncode == 2
    assert "exactly one" in (proc.stderr + proc.stdout)


def test_cli_run_json_export(tmp_path):
    out = tmp_path / "report.json"
    proc = _cli(
        "run", os.path.join(EXAMPLES, "demo_basic.py"), "--export", str(out)
    )
    assert proc.returncode == 0, proc.stderr
    assert "watchterm summary" in proc.stdout
    assert out.exists()
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["meta"]["label"] == "demo_basic.py"
    assert data["overall"]["peak_rss_mb"] > 0
    assert any(f["name"] == "churn" for f in data["functions"])
    assert len(data["hot_lines_time"]) >= 1


def test_cli_run_csv_export(tmp_path):
    out = tmp_path / "report.csv"
    proc = _cli(
        "run",
        os.path.join(EXAMPLES, "demo_pipeline.py"),
        "--export",
        str(out),
        "--no-heatmap",
        "--no-mem",
    )
    assert proc.returncode == 0, proc.stderr
    assert out.exists()
    rows = list(csv.reader(out.read_text(encoding="utf-8").splitlines()))
    assert rows[0][0] == "section"
    sections = {r[0] for r in rows[1:] if r}
    assert "overall" in sections
    assert "function" in sections  # decorated pipeline stages are tracked


def test_cli_script_args_forwarded(tmp_path):
    script = tmp_path / "args_echo.py"
    script.write_text(
        "import sys\nprint('argv1=' + sys.argv[1])\n",
        encoding="utf-8",
    )
    proc = _cli("run", str(script), "hello")
    assert proc.returncode == 0, proc.stderr
    assert "argv1=hello" in proc.stdout


def test_cli_script_error_still_reports(tmp_path):
    script = tmp_path / "boom.py"
    script.write_text("raise RuntimeError('kaboom')\n", encoding="utf-8")
    proc = _cli("run", str(script), "--no-heatmap", "--no-mem", "--no-ui")
    assert proc.returncode == 1
    assert "watchterm summary" in proc.stdout
    assert "kaboom" in proc.stderr
