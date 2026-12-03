import os
import sys

import pytest

from portpilot import __main__, host, remote


@pytest.fixture
def not_windows(monkeypatch, tmp_path):
    """A clean checkout on macOS or Linux: no worker, no .portpilot.env, an empty current directory."""
    for key in [k for k in os.environ if k.startswith("PORTPILOT_")]:
        monkeypatch.delenv(key)
    monkeypatch.setattr(host, "_windows", lambda: False)
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    return cwd


def test_local_host_refuses_before_writing_anything(not_windows, tmp_path):
    h = host.from_env()
    assert isinstance(h, host.LocalHost)
    src = tmp_path / "hook.custom"
    src.write_text("echo\n")
    for step in (lambda: h.put(src, rf"{h.work}\vm\hook.custom"), lambda: h.get(rf"{h.work}\x.log", tmp_path / "x"),
                 lambda: h.ps("Get-Date"), lambda: h.run_bat("@echo off", rf"{h.work}\x.bat")):
        with pytest.raises(host.HostUnavailable, match="Windows build host"):
            step()
    assert list(not_windows.iterdir()) == []


@pytest.mark.parametrize("argv", [["vm", "build"], ["test", "osqp", "--tag", "demo"]])
def test_cli_explains_a_missing_build_host(not_windows, monkeypatch, tmp_path, argv):
    monkeypatch.setattr(remote, "LOCAL", tmp_path / "runs")
    monkeypatch.setattr("portpilot.target.LOCAL", tmp_path / "runs")
    monkeypatch.setattr(sys, "argv", ["portpilot", *argv])
    with pytest.raises(SystemExit) as exc:
        __main__.main()
    assert str(exc.value.code).startswith(f"portpilot {argv[0]}: this step runs on the Windows build host")
    assert list(not_windows.iterdir()) == []


def test_replay_without_a_build_host_names_the_offline_commands(not_windows, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(remote, "LOCAL", tmp_path / "runs")
    monkeypatch.setattr(remote, "HOST", host.from_env())
    monkeypatch.setattr(sys, "argv", ["portpilot", "replay", "osqp"])
    with pytest.raises(SystemExit) as exc:
        __main__.main()
    assert exc.value.code == 1
    assert "`replay <port> --plan` and `report --recorded` still work" in capsys.readouterr().err
    assert list(not_windows.iterdir()) == []


def test_report_and_triage_name_a_missing_run(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(remote, "LOCAL", tmp_path)
    for argv, expected in ((["report", "--runs", str(tmp_path), "--run", "demo"], "no target run tagged 'demo'"),
                           (["triage", "osqp", "--run", "demo"], "report_x86_64.json not found")):
        monkeypatch.setattr(sys, "argv", ["portpilot", *argv])
        with pytest.raises(SystemExit) as exc:
            __main__.main()
        assert exc.value.code == 2
        assert expected in capsys.readouterr().err
