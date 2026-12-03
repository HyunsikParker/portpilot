import json
import sys
from unittest.mock import Mock

import pytest

from portpilot import __main__, agent, remote, replay


@pytest.fixture(autouse=True)
def no_model_or_catalogue(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("replay must not call a model or use the fix catalogue")

    monkeypatch.setattr(agent, "ask", forbidden)
    monkeypatch.setattr(remote, "ai_step", forbidden)
    monkeypatch.setattr(remote, "catalogue_step", forbidden)


def test_cli_prints_the_recorded_osqp_plan_without_a_host(monkeypatch, capsys):
    monkeypatch.setattr(remote, "HOST", None)
    monkeypatch.setattr(sys, "argv", ["portpilot", "replay", "osqp", "--plan"])
    __main__.main()
    spec, = json.loads(capsys.readouterr().out)
    assert spec["recipe"] == "ports/osqp/recipe.json"
    assert spec["patch"] == "ports/osqp/osqp.patch"
    assert spec["ref"] == "v1.0.0"
    assert spec["cmake_args"] == ["-DOSQP_BUILD_UNITTESTS=ON"]


def test_plan_uses_the_cpu_and_builds_dependencies_first():
    dep, port = replay.plan("open62541", "aarch64le")
    assert dep["name"] == "check" and dep["install"] and dep["cpu"] == "aarch64le"
    assert port["ldflags"] == ["-LC:/build-host/work/qnx_stubs/aarch64le", "-lsocket"]
    assert "-DNNG_POLLQ_POLLER=select" in replay.plan("nng", "x86_64")[0]["cmake_args"]
    assert replay.plan("json-c", "x86_64")[0]["patch"] is None


def test_tutorial_recipes_pin_the_commits_their_tags_resolved_to():
    json_c, = replay.plan("json-c", "x86_64")
    check, open62541 = replay.plan("open62541", "x86_64")
    assert json_c["commit"] == "aa716cd8d663c976b99b0f30f102ee1d8ef63146"
    assert open62541["commit"] == "93c3bdfc9ea4718b503c6cbf57876237addd0f2c"
    assert check["commit"] is None


def test_missing_declared_patch_fails_before_checkout(tmp_path):
    path = tmp_path / "osqp"
    path.mkdir()
    (path / "recipe.json").write_bytes((replay.PORTS / "osqp/recipe.json").read_bytes())
    with pytest.raises(ValueError, match="missing published patch"):
        replay.plan("osqp", "x86_64", tmp_path)


@pytest.fixture
def build_host(tmp_path, monkeypatch):
    host = Mock(work=r"D:\build-host\work", python="python")
    host.ps.side_effect = ["PPCHECKOUT " + "a" * 40, "apply_exit=0"]
    monkeypatch.setattr(remote, "HOST", host)
    monkeypatch.setattr(remote, "LOCAL", tmp_path)
    return host


def test_replay_applies_published_patch_before_single_configured_build(build_host, tmp_path, monkeypatch):
    def build_attempt(name, url, ref, subdir, cpu, cflags, ldflags, cmake_args, dest, *, prepared):
        assert (name, ref, subdir, cpu) == ("osqp", "v1.0.0", ".", "x86_64")
        assert (cflags, ldflags, cmake_args) == (["-D_QNX_SOURCE"], [], ["-DOSQP_BUILD_UNITTESTS=ON"])
        assert prepared
        assert build_host.ps.call_count == 2
        return {"configure_exit": "0", "build_exit": "0"}, {"build": ""}

    attempt = Mock(side_effect=build_attempt)
    monkeypatch.setattr(remote, "attempt", attempt)
    # A scratch patch never takes precedence over the published file.
    (tmp_path / "osqp").mkdir()
    (tmp_path / "osqp/osqp.patch").write_text("stale scratch patch")
    result = replay.build(replay.plan("osqp", "x86_64")[0])
    build_host.put.assert_any_call(replay.PORTS / "osqp/osqp.patch", r"D:\build-host\work\replay_osqp.patch")
    checkout, apply = (call.args[0] for call in build_host.ps.call_args_list)
    assert "refs/tags/v1.0.0" in checkout and "submodule update --init --recursive" in checkout
    assert "git -C" in apply and "apply --recount" in apply
    assert result["commit"] == "a" * 40 and result["result"] == "built"
    assert (tmp_path / "osqp/osqp.patch").read_bytes() == (replay.PORTS / "osqp/osqp.patch").read_bytes()
    attempt.assert_called_once()


def test_replay_never_builds_without_the_saved_patch_applied(build_host, monkeypatch):
    build_host.ps.side_effect = ["PPCHECKOUT " + "a" * 40, "apply_exit=1"]
    attempt = Mock()
    monkeypatch.setattr(remote, "attempt", attempt)
    with pytest.raises(RuntimeError, match="could not apply the published patch"):
        replay.build(replay.plan("osqp", "x86_64")[0])
    attempt.assert_not_called()


def test_replay_recreates_host_helpers_from_recorded_recipes(build_host, monkeypatch):
    monkeypatch.setattr(remote, "make_stub_libs", Mock())
    spec, = replay.plan("paho-mqtt-c", "x86_64")
    cflags, ldflags, _ = replay.build_options(spec)
    assert "D:/build-host/work/portpilot_compat/portpilot_endian.h" in cflags
    assert "-LD:/build-host/work/qnx_stubs/x86_64" in ldflags
    remote.make_stub_libs.assert_called_once_with("x86_64", ["pthread"])
    spec, = replay.plan("libarchive", "aarch64le")
    _, _, cmake_args = replay.build_options(spec)
    assert ('"-DCMAKE_CXX_LINKER_LAUNCHER=python;D:/build-host/work/portpilot_compat/portpilot_link_launcher.py"'
            in cmake_args)
    _, spec = replay.plan("open62541", "aarch64le")
    _, _, cmake_args = replay.build_options(spec)
    assert any("D:/build-host/work/stage/aarch64le/usr/lib/pkgconfig" in a for a in cmake_args)


def test_legacy_reuse_patch_cannot_turn_the_model_on():
    with pytest.raises(ValueError, match="cannot be combined"):
        remote.port("osqp", "url", "v1.0.0", reuse_patch=True, ai_rounds=1)
