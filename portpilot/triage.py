"""Test triage: tests that build but fail on the QNX target get an AI patch that is judged on the target itself.

For one library, take the failing tests from a target run, show the model their output and the project code that
printed it, rebuild with the flags from the baseline run, and rerun the library's tests on the QNX VM. A patch can
be kept only when the same tests report results, previous passes hold, and the PASS count rises. Changes to tests,
expectations or test infrastructure require manual review.
usage: python -m portpilot triage <name> --run <target report tag> [--rounds 2]
"""
import argparse
import json
import re
from pathlib import PurePosixPath
from uuid import uuid4

from . import agent, remote, target

PROMPT = """You are porting the open-source project {name} ({ref}) to QNX 8.0. It now builds, but some of its own tests
fail when run on a QNX 8.0 x86_64 target. The project was configured and built on a Windows host with the QNX
toolchain (qcc, GCC 12.2, libc++), so build-time scripts and code generators ran on Windows; the tests run on QNX.

{facts}

Failing tests and the end of their output:

{failures}

Project code that prints or handles these messages:

{context}

String literals in files generated into the build tree that hold build-host paths (absolute Windows paths, or
relative paths with backslashes); on the target these paths do not exist:

{host_paths}

Reply with one unified diff in git format (a/ and b/ prefixes, paths relative to the project root) and nothing else.
Fix the cause in the project's code, build files or test infrastructure. Do not weaken, skip or delete test assertions,
and do not change expected values. If you cannot propose a source fix for these test failures, reply with the single
word UNFIXABLE."""

MESSAGE = re.compile(r"[A-Za-z][A-Za-z ,'_-]{14,}")


HEXDUMP = re.compile(r"^[0-9a-f]{4}((?: [0-9a-f]{2}){1,16})\s")


def readable_log(lines):
    """Test log lines with hex dumps (how some harnesses print an unexpected stderr file) decoded back into text."""
    out, buf = [], b""
    for line in lines:
        m = HEXDUMP.match(line)
        if m:
            buf += bytes.fromhex(m.group(1).replace(" ", ""))
            continue
        if buf:
            out += ["  [dump] " + t for t in buf.decode("utf-8", "replace").splitlines()]
            buf = b""
        out.append(line)
    if buf:
        out += ["  [dump] " + t for t in buf.decode("utf-8", "replace").splitlines()]
    return out


def failures_text(results, limit=6):
    out = []
    for r in results[:limit]:
        log = readable_log(r["log"])
        shown = log if len(log) <= 18 else log[:14] + ["..."] + log[-3:]
        out.append(f"--- {r['test']} ({r['verdict']}, exit {r['rc']})\n" + "\n".join(shown))
    if len(results) > limit:
        out.append(f"... and {len(results) - limit} more failing tests with similar output")
    return "\n\n".join(out)


def message_context(name, results, limit=3):
    """Lines in the project's sources that contain the longest phrases from the failure output."""
    phrases = []
    for r in results:
        for line in readable_log(r["log"]):
            for m in MESSAGE.findall(line):
                p = m.strip()
                if p not in phrases and not p.startswith(("Expected", "Which is", "FAILED")):
                    phrases.append(p)
    phrases = sorted(phrases, key=len, reverse=True)[:limit]
    if not phrases:
        return ""
    root = f"{remote.HOST.work}\\{name}"
    pats = ",".join("'" + p.replace("'", "''") + "'" for p in phrases)
    ps = (f"$r = '{root}'; Get-ChildItem -LiteralPath $r -Recurse -File -Include *.c,*.h,*.cc,*.cpp,*.py,*.function,*.txt,"
          f"*.cmake | Select-String -SimpleMatch -Pattern @({pats}) -Context 4,4 | Select-Object -First 4 | ForEach-Object {{ "
          f"'FILE ' + $_.Path.Substring($r.Length + 1) + ':' + $_.LineNumber; $_.Context.PreContext; '> ' + $_.Line; "
          f"$_.Context.PostContext }}")
    return remote.HOST.ps(ps).replace("\r", "").strip()[:6000]


def host_path_literals(name, cpu, limit=10):
    """Lines of generated sources and headers in the build tree whose string literals point at the build host."""
    build = f"{remote.HOST.work}\\build_{name}_{cpu}"
    work_fwd = remote.HOST.work.replace("\\", "/")
    ps = (f"$b = '{build}'; Get-ChildItem -LiteralPath $b -Recurse -File | Where-Object {{ $_.Extension -in "
          f"'.h','.c','.cc','.cpp','.hpp','.inc','.inl' -and $_.FullName -notmatch '\\\\CMakeFiles\\\\' }} | "
          f"Select-String -Pattern '\"[A-Za-z]:[/\\\\]', '\"\\.{{1,2}}\\\\\\\\' | Where-Object {{ $_.Line -notmatch '^\\s*#line' }} | Select-Object -First {limit} | "
          f"ForEach-Object {{ $_.Path.Substring($b.Length + 1) + ':' + $_.LineNumber + ': ' + $_.Line.Trim() }}")
    out = remote.HOST.ps(ps).replace("\r", "").strip()
    # the template each generated file came from (foo.h <- foo.h.in at the same relative path), so a fix can go there
    generated = sorted({line.split(":", 1)[0] for line in out.splitlines() if ":" in line})[:3]
    for g in generated:
        tpl = remote.HOST.ps(f"$t = Join-Path '{remote.HOST.work}\\{name}' '{g}.in'; if (Test-Path -LiteralPath $t) "
                             f"{{ Get-Content -LiteralPath $t | Select-Object -First 80 }}").replace("\r", "").strip()
        if tpl:
            out += f"\n\n{g} is generated from {g.replace(chr(92), '/')}.in in the source tree:\n{tpl}"
    # compile definitions that carry host paths (osqp: -DCODEGEN_DIR="<build dir>/tests/testcodes/"), and the CMake
    # lines in the source tree that set them
    defs = remote.HOST.ps(f"Select-String -LiteralPath '{build}\\build.ninja' -Pattern '-D(\\w+)=\\\\?\"[A-Za-z]:[/\\\\]' "
                          f"-AllMatches | ForEach-Object {{ $_.Matches }} | ForEach-Object {{ $_.Groups[1].Value }} | "
                          f"Sort-Object -Unique | Select-Object -First 5").replace("\r", "").split()
    for d in defs:
        where = remote.HOST.ps(f"$r = '{remote.HOST.work}\\{name}'; Get-ChildItem -LiteralPath $r -Recurse -File -Include "
                               f"CMakeLists.txt,*.cmake | Select-String -SimpleMatch -Pattern '{d}' -Context 2,2 | "
                               f"Select-Object -First 3 | ForEach-Object {{ $_.Path.Substring($r.Length + 1) + ':' + "
                               f"$_.LineNumber; $_.Context.PreContext; '> ' + $_.Line; $_.Context.PostContext }}")
        out += (f"\n\nCompile definition {d} is set to an absolute build-host path (build.ninja). "
                f"CMake lines that mention it:\n" + where.replace("\r", "").strip())
    # keep the shape of an absolute Windows path (that is the finding) but not the host's user name
    return out.replace(work_fwd, "C:/build-host/work").replace(remote.HOST.work, "C:\\build-host\\work")[:7000]


TEST_PATH = re.compile(r"(?:^|[/_.-])(?:tests?|testsuite|testdata|testing|unittests?|ctest|specs?|fixtures?|golden|expected)(?:$|[/_.-])", re.I)
TEST_CONTROL = re.compile(
    r"\b(?:\w*assert\w*|ASSERT\w*|EXPECT\w*|CHECK(?:_\w+)?|REQUIRE(?:_\w+)?|NDEBUG|"
    r"\w*TEST\w*_SKIP\w*|\w*_(?:TESTING|TESTS|UNITTESTS)|DISABLED|WILL_FAIL|"
    r"SKIP_RETURN_CODE|(?:FAIL|PASS|SKIP)_REGULAR_EXPRESSION|add_test|remove_test|set_tests_properties)\b", re.I)
SOURCE_SUFFIXES = {".c", ".h", ".cc", ".hh", ".cpp", ".hpp", ".cxx", ".hxx", ".inl"}


def patch_review(diff):
    """Only ordinary source edits can be auto-accepted; send test and build edits to manual review."""
    paths, in_hunk, touches_controls, structural_edit = set(), False, False, False
    for line in diff.splitlines():
        if line.startswith(("diff --git ", "index ")):
            in_hunk = False
        elif line.startswith(("--- ", "+++ ")):
            path = line[4:].split("\t", 1)[0].strip('"')
            if path != "/dev/null":
                paths.add(path[2:] if path.startswith(("a/", "b/")) else path)
        elif line.startswith("@@ "):
            in_hunk = True
        elif line.startswith(("GIT binary patch", "Binary files ", "rename from ", "copy from ", "old mode ", "new mode ")):
            structural_edit = True
        elif in_hunk and TEST_CONTROL.search(line):
            # Include hunk context, so editing a continuation of an assertion also goes to review.
            touches_controls = True
    reasons = [f"test or build infrastructure: {path}" for path in sorted(paths)
               if TEST_PATH.search(path) or PurePosixPath(path).suffix.lower() not in SOURCE_SUFFIXES]
    if not paths:
        reasons.append("no reviewable source paths in patch")
    if touches_controls:
        reasons.append("assertion or test control in edited hunk")
    if structural_edit:
        reasons.append("binary, rename, copy or mode change")
    return reasons


def test_outcomes(run, name):
    return {r["test"]: r["verdict"] for r in run.get("results", []) if r["library"] == name}


def acceptance(name, before, after, review=()):
    """Compare two runs as whole test sets, independently of how many PASS markers they contain."""
    old, new = test_outcomes(before, name), test_outcomes(after, name)
    old_pass = {test for test, verdict in old.items() if verdict == "PASS"}
    new_pass = {test for test, verdict in new.items() if verdict == "PASS"}
    regressions = sorted(old_pass - new_pass)
    baseline, candidate = (target.library_coverage(run, name) for run in (before, after))
    reasons = list(review)
    if not (baseline["complete"] and candidate["complete"]):
        reasons.append("baseline or candidate run did not report every staged test exactly once")
    if old.keys() != new.keys() or baseline["host_only"] != candidate["host_only"]:
        reasons.append("test set changed")
    if set(candidate["disabled"]) - set(baseline["disabled"]) or any(
            verdict == "SKIP" and old.get(test) != "SKIP" for test, verdict in new.items()):
        reasons.append("newly disabled or skipped tests")
    if (any(before.get(k) != after.get(k) for k in ("cpu", "config"))
            or before.get("builds", {}).get(name) != after.get("builds", {}).get(name)):
        reasons.append("build or runner configuration changed")
    if regressions:
        reasons.append("previous PASS regressed")
    if len(new_pass) <= len(old_pass):
        reasons.append("PASS count did not rise")
    return {"accepted": not reasons, "reasons": reasons, "passed_before": len(old_pass),
            "passed_after": len(new_pass), "regressions": regressions}


def triage(name, run_tag, rounds=2, cpu="x86_64"):
    report = json.loads((remote.LOCAL / name / f"report_{cpu}.json").read_text())
    good = report["rounds"][-1]
    if report["result"] != "built":
        raise SystemExit(f"{name} does not build yet; run the port first")
    before = json.loads((remote.LOCAL / f"target_{cpu}_{run_tag}.json").read_text())
    cfg = before.get("config")
    if (not before.get("run_id") or not cfg or cfg.get("only") or cfg.get("pre") or before.get("rejected")
            or before.get("pending_review") or not target.library_coverage(before, name)["complete"]):
        raise SystemExit(f"{name}: triage needs a complete, unfiltered baseline from the current target runner")
    config = target.build_config(name, cpu)
    if not config or before.get("builds", {}).get(name) != config:
        raise SystemExit(f"{name}: the build configuration differs from the baseline; record a new baseline")
    tmp = remote.LOCAL / name
    history, notes = [], []
    for k in range(1, rounds + 1):
        # SKIP means the test reported a feature that was not built in; only failures and hangs go to the model
        failing = [r for r in before["results"] if r["library"] == name and r["verdict"] in ("FAIL", "TIMEOUT")]
        if not failing:
            break
        prompt = PROMPT.format(name=name, ref=report["ref"], facts=agent.QNX_FACTS, failures=failures_text(failing),
                               context=message_context(name, failing) or "(no matching source lines found)",
                               host_paths=host_path_literals(name, cpu) or "(none found)")
        if notes:
            prompt += "\n\nEarlier patches that did not help and were reverted:\n\n" + "\n\n".join(notes)
        patch = tmp / f"ai_roundt{k}.patch"
        for attempt_no in (1, 2):   # a diff that does not apply goes back once with the current file text
            answer, model = agent.ask(prompt)
            diff = agent.extract_diff(answer)
            agent.save_round(tmp, f"t{k}" if attempt_no == 1 else f"t{k}b", prompt, answer, diff)
            step = {"round": k, "model": model, "files": agent.patch_files(diff),
                    "unfixable": answer.strip() == "UNFIXABLE", "applied": False}
            if not diff:
                break
            step["review"] = patch_review(diff)
            if step["review"]:
                break
            patch.write_text(diff)
            step["applied"], step["apply_output"] = remote.apply_patch(name, patch, f"triage_{name}_{k}")
            if step["applied"]:
                break
            items, snippets = remote.file_context(name, diff)
            prompt += ("\n\nYour previous diff did not apply: " + step["apply_output"][-300:]
                       + "\nHere is the current text of the lines it tried to change. Reply with a corrected diff.\n\n"
                       + "\n\n".join(f"--- {f}\n{snip}" for (f, _, _), snip in zip(items, snippets)))
        history.append(step)
        step["baseline"] = before["run_id"]
        step["accepted"] = False
        if not diff:
            print(f"[{name}] triage {k}: no patch ({'UNFIXABLE' if step['unfixable'] else 'no diff'})", flush=True)
            break
        if step["review"]:
            print(f"[{name}] triage {k}: manual review required ({'; '.join(step['review'])})", flush=True)
            break
        if not step["applied"]:
            print(f"[{name}] triage {k}: patch did not apply", flush=True)
            break
        build_args = (name, report["url"], report["ref"], report.get("subdir", "."), cpu, good["cflags"],
                      good["ldflags"], good["cmake_args"], tmp)
        tag = f"triage_{name}_{k}_{uuid4().hex[:12]}"
        after = None
        try:
            rec, _ = remote.attempt(*build_args, prepared=True)
            built = rec["build_exit"] == rec["configure_exit"] == "0"
            if built:
                after = target.run([name], cpu, tag=tag, for_review=True, **cfg)
                step.update(run=tag, run_id=after["run_id"])
            step.update(acceptance(name, before, after or {}), built=built)
        finally:
            if not step["accepted"]:
                ok, out = remote.apply_patch(name, patch, f"triage_{name}_{k}", reverse=True)
                if not ok:
                    raise RuntimeError(f"{name}: could not revert the triage patch\n{out}")
                restored, _ = remote.attempt(*build_args, prepared=True)
                if restored["configure_exit"] != "0" or restored["build_exit"] != "0":
                    raise RuntimeError(f"{name}: could not rebuild the baseline after reverting the triage patch")
        if after:
            after.update(pending_review=False, rejected=not step["accepted"], baseline_run_id=step["baseline"])
            target.write_report(after)
        p0, p1 = step["passed_before"], step["passed_after"]
        print(f"[{name}] triage {k}: {step['files']} built={built} passed {p0} -> {p1} "
              f"regressions={len(step['regressions'])} accepted={step['accepted']}", flush=True)
        if step["accepted"]:
            before = after
            continue
        # the start of the output after the patch: a fix that is right but incomplete shows the next error here
        still = [r for r in (after or {}).get("results", []) if r["verdict"] in ("FAIL", "TIMEOUT")][:3]
        notes.append(f"Round {k} changed {', '.join(step['files'])}: "
                     + ("the build failed." if not built else
                        f"{p1} tests passed afterwards (before: {p0})"
                        + (f"; newly failing: {', '.join(step['regressions'][:5])}" if step["regressions"] else "")
                        + ". Still failing, e.g.:\n"
                        + "\n".join(f"  {r['test']}:\n    " + "\n    ".join(readable_log(r["log"])[:8]) for r in still))
                     + "\nIts diff (reverted; a new diff applies to the original files):\n"
                     + "\n".join(patch.read_text().splitlines()[:60]))
    report["triage"] = history
    remote.save_patch(name, tmp)
    (tmp / f"report_{cpu}.json").write_text(json.dumps(report, indent=1))
    return history


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--run", required=True, help="tag of the target run whose failures to triage")
    ap.add_argument("--rounds", type=int, default=2)
    a = ap.parse_args()
    for needed in (remote.LOCAL / a.name / "report_x86_64.json", remote.LOCAL / f"target_x86_64_{a.run}.json"):
        if not needed.is_file():
            ap.error(f"{needed} not found: build {a.name} with `replay` or `port` and run its tests with "
                     f"`test {a.name} --tag {a.run}` first")
    print(json.dumps(triage(a.name, a.run, a.rounds), indent=1)[:3000])


if __name__ == "__main__":
    main()
