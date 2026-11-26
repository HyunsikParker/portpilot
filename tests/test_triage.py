import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from portpilot import agent, remote, target, triage

RESULTS = Path(__file__).resolve().parents[1] / "results"


def test_hex_dumps_are_decoded_back_into_text():
    log = ["test_basic.c:87: File should be empty: pack.err",
           "0000 62 73 64 74 61 72 3a 20 66 69 6c 65 3a 20 43 61 bsdtar: file: Ca",
           "0010 6e 6e 6f 74 20 73 74 61 74 0a                   nnot stat.",
           "test_basic.c:43: File should exist: file"]
    assert triage.readable_log(log) == [log[0], "  [dump] bsdtar: file: Cannot stat", log[3]]


def test_failures_text_keeps_the_start_of_long_logs():
    r = {"test": "t", "verdict": "FAIL", "rc": 1, "log": [f"line {k}" for k in range(40)]}
    text = triage.failures_text([r])
    assert "line 0" in text and "line 13" in text and "line 14" not in text and "line 39" in text


@pytest.fixture
def osqp_runs():
    return [json.loads((RESULTS / f"target_x86_64_{tag}.json").read_text()) for tag in ("final1", "triage_osqp_1")]


def test_target_acceptance_requires_an_improvement_with_all_prior_passes(osqp_runs):
    before, after = osqp_runs
    decision = triage.acceptance("osqp", before, after)
    assert decision == {"accepted": True, "reasons": [], "passed_before": 1, "passed_after": 3, "regressions": []}
    previously_passing, = [r["test"] for r in before["results"] if r["library"] == "osqp" and r["verdict"] == "PASS"]
    next(r for r in after["results"] if r["test"] == previously_passing)["verdict"] = "FAIL"
    decision = triage.acceptance("osqp", before, after)
    assert not decision["accepted"] and decision["passed_after"] == 2 and decision["regressions"] == [previously_passing]


def test_target_acceptance_rejects_no_pass_gain(osqp_runs):
    _, completed = osqp_runs
    assert triage.acceptance("osqp", completed, completed)["reasons"] == ["PASS count did not rise"]


@pytest.mark.parametrize("issue", ["missing", "duplicate", "no-end"])
def test_target_acceptance_rejects_incomplete_results(osqp_runs, issue):
    before, after = osqp_runs
    if issue == "missing":
        after["results"].pop()
    elif issue == "duplicate":
        after["results"].append(after["results"][0])
    else:
        after["finished"] = False
    assert any("exactly once" in reason for reason in triage.acceptance("osqp", before, after)["reasons"])


def test_target_acceptance_rejects_a_different_test_set_at_the_same_size(osqp_runs):
    before, after = osqp_runs
    after["results"][-1]["test"] = "replacement"
    assert "test set changed" in triage.acceptance("osqp", before, after)["reasons"]


@pytest.mark.parametrize("config", ["disabled", "skipped", "runner", "build"])
def test_target_acceptance_rejects_a_disguised_gain(osqp_runs, config):
    before, after = osqp_runs
    if config == "disabled":
        after["staged"][0]["disabled"].append("one-disabled-test")
    elif config == "skipped":
        failing, *_ = [r["test"] for r in before["results"] if r["library"] == "osqp" and r["verdict"] == "FAIL"]
        next(r for r in after["results"] if r["test"] == failing)["verdict"] = "SKIP"
    elif config == "runner":
        before["config"], after["config"] = {"cap": 300}, {"cap": 60}
    else:
        before["builds"], after["builds"] = {"osqp": {"ref": "old"}}, {"osqp": {"ref": "new"}}
    decision = triage.acceptance("osqp", before, after)
    assert decision["passed_after"] > decision["passed_before"] and not decision["accepted"]


@pytest.mark.parametrize(("path", "hunk"), [
    ("src/solver.c", "-assert(status == 1);\n+assert(status == 0);"),
    ("src/solver.c", " ASSERT_EQ(status,\n-          1);\n+          0);"),
    ("src/solver.c", "-#undef NDEBUG\n+#define NDEBUG"),
    ("tests/expectations.c", "-    123,\n+    456,"),
    ("CMakeLists.txt", "-add_test(NAME solver COMMAND unit)\n+set_tests_properties(solver PROPERTIES DISABLED TRUE)"),
    ("framework/scripts/generate_test_code.py", "-use_absolute_inputs()\n+use_relative_inputs()"),
])
def test_test_or_infrastructure_edits_never_get_automatic_acceptance(osqp_runs, path, hunk):
    before, after = osqp_runs
    review = triage.patch_review(f"--- a/{path}\n+++ b/{path}\n@@ -1,2 +1,2 @@\n{hunk}\n")
    assert review and not triage.acceptance("osqp", before, after, review)["accepted"]


def test_ordinary_implementation_fix_can_be_considered():
    assert triage.patch_review("--- a/src/solver.c\n+++ b/src/solver.c\n@@ -1 +1 @@\n-return -1;\n+return rc;\n") == []


def test_build_progress_records_candidate_without_target_acceptance(tmp_path, monkeypatch):
    def attempt(build_exit, log):
        return {"configure_exit": "0", "build_exit": build_exit, "seconds": 0}, {"configure": "", "build": log}

    monkeypatch.setattr(remote, "LOCAL", tmp_path)
    monkeypatch.setattr(remote, "HOST", Mock(work=r"C:\build-host\work"))
    monkeypatch.setattr(remote, "save_patch", Mock())
    monkeypatch.setattr(remote, "attempt", Mock(side_effect=[attempt("1", "cc: error: fixture"), attempt("0", "")]))
    monkeypatch.setattr(remote, "catalogue_step", Mock(return_value=(["-D_QNX_SOURCE"], [], [], False)))
    monkeypatch.setattr(remote, "ai_step", Mock(return_value={"round": 1, "applied": True, "accepted": False,
                                                            "files": ["src/solver.c"]}))
    build = remote.port("osqp", "url", "v1.0.0", ai_rounds=1)
    step, = build["rounds"][-1]["ai"]
    assert build["result"] == "built" and step["candidate"] and not step["accepted"]
    assert agent.build_candidate(step) and agent.build_candidate({"accepted": True})
