import json
import subprocess
import sys

import pytest


def _run_pytest(tmp_path, *args):
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", *args],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=60,
    )


@pytest.mark.parametrize(
    "assertion, exit_code",
    [("assert True", 0), ("assert False", 1)],
)
def test_watchterm_profiles_session_and_keeps_pytest_exit_code(
    tmp_path, assertion, exit_code
):
    (tmp_path / "test_example.py").write_text(
        "from watchterm import watch\n"
        "@watch\n"
        "def test_example():\n"
        f"    {assertion}\n",
        encoding="utf-8",
    )
    report = tmp_path / "report.json"

    proc = _run_pytest(tmp_path, "--watchterm", f"--watchterm-export={report}")

    assert proc.returncode == exit_code, proc.stdout + proc.stderr
    assert proc.stdout.count("watchterm summary") == 1
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["meta"]["label"] == "pytest"
    assert any(row["name"] == "test_example" for row in data["functions"])


def test_watchterm_export_enables_profiling_without_dashboard(tmp_path):
    (tmp_path / "test_example.py").write_text(
        "def test_example():\n    pass\n", encoding="utf-8"
    )
    report = tmp_path / "report.json"

    plain = _run_pytest(tmp_path)
    monitored = _run_pytest(tmp_path, "--watchterm")
    exported = _run_pytest(tmp_path, "--watchterm-export", str(report))

    assert plain.returncode == monitored.returncode == exported.returncode == 0
    assert "watchterm summary" not in plain.stdout
    for profiled in (monitored, exported):
        assert "watchterm summary" in profiled.stdout
        assert "watchterm: monitoring" not in profiled.stdout
    assert report.is_file()
