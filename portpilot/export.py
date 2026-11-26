"""Turn a finished port into a recipe directory, ports/<name>/, that can be reviewed and replayed.

    recipe.json   upstream URL and tag, the CMake arguments given, and per CPU the result and the flags and
                  arguments PortPilot ended with
    <name>.patch  the saved source changes, if there are any
    README.md     what was changed and why, the command that reproduces the port, and the target test results
usage: python -m portpilot export <name> [<name> ...]
"""
import argparse
import json
import shutil
from collections import Counter
from pathlib import Path

from .agent import build_candidate
from .report import VERDICTS, fixes_applied, load, run_links, scrub

ROOT = Path(__file__).resolve().parent.parent


def recipe(name, reps):
    first = next(iter(reps.values()))
    given = first["rounds"][0].get("cmake_args", [])
    cpus = {}
    for cpu, r in reps.items():
        last = r["rounds"][-1]
        cpus[cpu] = {"result": r["result"], "rounds": len(r["rounds"]), "cflags": last.get("cflags", []),
                     "ldflags": last.get("ldflags", []), "cmake_args": last.get("cmake_args", []),
                     "fixes": fixes_applied(r)}
        if r.get("commit"):
            cpus[cpu]["commit"] = r["commit"]
    ai = [a for r in reps.values() for rnd in r["rounds"] for a in rnd.get("ai", [])]
    triage = [t for r in reps.values() for t in r.get("triage", [])]
    needs = sorted({n for r in reps.values() for n in r.get("needs", [])})
    rec = {"name": name, "url": first["url"], "ref": first["ref"], "subdir": first.get("subdir", "."),
           "cmake_args": given, "cpus": cpus, "ai_patches": ai, "triage": triage}
    if needs:
        rec["needs"] = needs
    if any(r.get("installed") for r in reps.values()):
        rec["install"] = True
    return rec


def readme(rec, tests, dest=None):
    dest = dest or ROOT / "ports" / rec["name"]
    cmd = f"python -m portpilot replay {rec['name']}"
    lines = [f"# {rec['name']} {rec['ref']} on QNX 8.0", "", f"Upstream: {rec['url']}", "", "## Result", ""]
    for cpu, c in rec["cpus"].items():
        lines.append(f"- {cpu}: {c['result']} in {c['rounds']} build round(s)")
    if tests:
        res = tests["results"]
        counts = Counter(r["verdict"] for r in res)
        verdicts = ", ".join(f"{counts[v]} {v}" for v in VERDICTS)
        lines.append(f"- QNX 8.0 x86_64 QEMU: {counts['PASS']} of {len(res)} reported CTest entries passed "
                     f"({verdicts}; {tests['coverage']['unreported']} unreported). Run: {run_links(tests, dest)}.")
        failing = [r for r in res if r["verdict"] in ("FAIL", "TIMEOUT")]
        if failing:
            lines += ["", "Failures and timeouts:", ""]
            lines += [f"- `{r['test']}`: {r['verdict'].lower()} (exit {r['rc']})" for r in failing[:30]]
            if len(failing) > 30:
                lines.append(f"- ... {len(failing) - 30} more")
    else:
        lines.append("- Target tests: not run")
    lines += ["", "## Changes", ""]
    fixes = rec["cpus"].get("x86_64", next(iter(rec["cpus"].values())))["fixes"]
    lines += [f"- {f}" for f in fixes]
    if not fixes and not rec["ai_patches"] and not rec["triage"]:
        lines.append("- none: the project built with the QNX toolchain file as it is")
    for a in rec["ai_patches"]:
        state = "build candidate" if build_candidate(a) else ("reverted" if a.get("applied") else "not applied")
        lines.append(f"- AI patch round {a['round']} ({a.get('model', '?')}): {', '.join(a.get('files', []))} - {state}")
    for t in rec["triage"]:
        state = ("kept" if t.get("accepted") else "manual review" if t.get("review") else
                 "UNFIXABLE" if t.get("unfixable") else "reverted" if t.get("applied") else "not applied")
        count = (f", recorded PASS {t['passed_before']} → {t['passed_after']}" if "passed_before" in t else "")
        lines.append(f"- test triage round {t['round']} ({t.get('model', '?')}): {state}{count}")
    lines += ["", "## Reproduce", ""]
    lines += ["Run this from the PortPilot checkout on the Windows build host. Replay uses the saved recipe and patch,",
              "builds any dependencies first, and does not call a model. Add `--plan` to inspect it without the SDP.", ""]
    lines += ["```", cmd, "```", ""]
    return "\n".join(lines)


def export(names, runs=ROOT / "runs", dest=ROOT / "ports"):
    ports, tests = load(runs)
    for n in names:
        if n not in ports:
            print(f"{n}: no port report in {runs}")
            continue
        rec = recipe(n, ports[n])
        out = dest / n
        out.mkdir(parents=True, exist_ok=True)
        patch = runs / n / f"{n}.patch"
        rec["patch"] = patch.name if patch.exists() and patch.stat().st_size else None
        (out / "recipe.json").write_text(scrub(json.dumps(rec, indent=1)) + "\n")
        if rec["patch"]:
            shutil.copyfile(patch, out / f"{n}.patch")
        else:
            (out / patch.name).unlink(missing_ok=True)
        (out / "README.md").write_text(scrub(readme(rec, tests.get(n), out)), encoding="utf-8")
        ai = sorted((runs / n).glob("ai_round*"))
        if ai:   # the model's prompts, answers and patches, so every AI change can be audited
            (out / "ai").mkdir(exist_ok=True)
            for f in ai:
                (out / "ai" / f.name).write_text(scrub(f.read_text(errors="ignore")))
        print(out)


def evidence(tags, runs=ROOT / "runs", dest=ROOT / "results"):
    """Copy the named target runs (report JSON and serial console log) and the HTML report, with host user names
    hidden, so the repository shows the ports running on QNX 8.0."""
    dest.mkdir(parents=True, exist_ok=True)
    for tag in tags:
        for src in (runs / f"target_x86_64_{tag}.json", runs / "target" / f"serial_x86_64_{tag}.log"):
            if src.exists():
                (dest / src.name).write_text(scrub(src.read_text(errors="ignore")))
                print(dest / src.name)
    if (runs / "report.html").exists():
        (dest / "report.html").write_text((runs / "report.html").read_text())
        print(dest / "report.html")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("names", nargs="*")
    ap.add_argument("--evidence", nargs="*", metavar="TAG", help="target run tags to copy into results/")
    a = ap.parse_args()
    if a.names:
        export(a.names)
    if a.evidence:
        evidence(a.evidence)


if __name__ == "__main__":
    main()
