import json
import os

from portpilot import report


def test_scrub_hides_the_user_name_in_windows_paths():
    assert report.scrub("C:/Users/alice/work/x.c:3") == "C:/Users/<user>/work/x.c:3"
    assert report.scrub("D:\\Users\\bob\\pp") == "D:\\Users/<user>\\pp"
    assert report.scrub("/tests/osqp/build") == "/tests/osqp/build"


def test_diff_lines_are_classed(tmp_path):
    p = tmp_path / "a.patch"
    p.write_text("--- a/x\n+++ b/x\n@@ -1 +1 @@\n-old\n+new\n")
    out = report.diff_html(p)
    assert '<span class="del">-old</span>' in out and '<span class="add">+new</span>' in out
    assert '<span class="hunk">' in out and "+++ b/x" in out and 'class="add">+++' not in out
    assert report.diff_html(tmp_path / "missing.patch") == ""


def test_summary_uses_the_selected_recordings_and_recovered_markers():
    ports, tests, recipes, selection = report.load_recorded()
    both, tested, counts, total = report.statistics(ports, tests)
    assert (both, tested, total, counts) == (23, 17, 1762, {"PASS": 1433, "FAIL": 43, "TIMEOUT": 13, "SKIP": 273})
    assert set(ports) - set(tests) == {"check", "cmocka", "cyclonedds", "googletest", "libcoap", "paho-mqtt-c"}
    assert all(e["coverage"]["complete"] and e["cpu"] == "x86_64" for e in tests.values())
    assert report.verdict_cells(tests["open62541"]) == ["127", "18", "1", "0", "0"]
    assert report.verdict_cells(tests["mbedtls"]) == ["146", "1", "1", "0", "0"]
    assert report.verdict_cells(tests["nng"]) == ["54", "4", "6", "0", "0"]
    assert selection["runs"]["mbedtls"] == "final1"
    markdown = report.markdown(ports, tests, recipes)
    assert "[o2](results/target_x86_64_o2.json)" in markdown
    assert "[patch](ports/open62541/open62541.patch)" in markdown


def test_live_reports_select_a_whole_run_without_using_file_mtime(tmp_path):
    def record(tag, test_names, *, started_at, pending=False):
        path = tmp_path / f"target_x86_64_{tag}.json"
        path.write_text(json.dumps({"cpu": "x86_64", "tag": tag, "started_at": started_at, "pending_review": pending,
                                    "libraries": ["example"], "finished": True,
                                    "staged": [{"name": "example", "tests": len(test_names)}],
                                    "results": [{"library": "example", "test": n, "verdict": "PASS"} for n in test_names]}))
        return path

    old = record("old", ["one", "two"], started_at="2026-11-24T00:00:00+00:00")
    new = record("new", ["three"], started_at="2026-11-25T00:00:00+00:00")
    record("pending", ["four"], started_at="2026-11-26T00:00:00+00:00", pending=True)
    os.utime(old, (100, 100))
    os.utime(new, (1, 1))
    _, tests = report.load(tmp_path)
    assert tests["example"]["tag"] == "new"
    assert [r["test"] for r in tests["example"]["results"]] == ["three"]
    _, chosen = report.load(tmp_path, ["old"])
    assert [r["test"] for r in chosen["example"]["results"]] == ["one", "two"]
